"""Opportunity identification and prioritisation (REV-005, REV-006)."""

from typing import List

from intelligence.linking import Business
from intelligence.models import Opportunity, PriceConstraints
from intelligence.pricing import baseline, estimate_elasticity, priced_lines
from intelligence.revenue import customers
from intelligence.scenarios import optimise
from intelligence.series import last_complete_month, median, money, month_index

CONFIDENCE_WEIGHT = {"low": 0.3, "medium": 0.6}
EFFORT_DIVISOR = {"low": 1, "medium": 2, "high": 3}


def identify(business: Business, constraints: PriceConstraints) -> List[Opportunity]:
    if business.as_of is None:
        return []
    found: List[Opportunity] = []
    first = month_index(min(l.day for l in business.lines if l.day))
    end = last_complete_month(business.as_of)
    window = max(0, min(12, end - first + 1))
    start = end - window + 1
    annual = 12 / window if window else 0
    recent = [l for l in business.lines if l.day and start <= month_index(l.day) <= end]
    scaled = f"Last {window} months of data scaled to 12 months; seasonality is ignored."

    by_product = priced_lines(business)
    discounts = {}
    for product in by_product:
        rows = [l for l in recent if l.product == product and l.gross_revenue and l.gross_revenue > 0
                and l.discount is not None and not l.discount_assumed]
        if rows:
            gross = float(sum(l.gross_revenue for l in rows))
            discounts[product] = (float(sum(l.discount for l in rows)) / gross, gross)
    typical = median([rate for rate, _ in discounts.values()]) if discounts else 0

    for product, lines in by_product.items():
        try:
            base = baseline(business, product)
        except ValueError:
            continue
        estimate = estimate_elasticity(product, lines, business.as_of)
        best = optimise(base, estimate, constraints)
        if best["status"] == "recommended":
            scenario = best["recommended"]
            current = scenario["baseline"]["monthly_profit"]
            low, high = (v - current for v in scenario["range"]["monthly_profit"])
            mid = scenario["scenario"]["monthly_profit"] - current
            if mid > 0.005 and abs(scenario["price_change_pct"]) > 0:
                found.append(Opportunity(
                    type="price_change", subject=product,
                    action=f"Test a price of {scenario['new_price']} (now {scenario['current_price']}).",
                    annual_impact_low=money(12 * low), annual_impact_mid=money(12 * mid),
                    annual_impact_high=money(12 * high), impact_measure="gross profit",
                    confidence=estimate.confidence if low >= 0 else "low",
                    confidence_reason="Elasticity comes from historical correlation, not an experiment.",
                    effort="low",
                    assumptions=scenario["assumptions"] + ["Recent 3-month run rate continues for 12 months."],
                    evidence={"elasticity": estimate.elasticity, "ci95": [estimate.ci95_low, estimate.ci95_high],
                              "months": estimate.observations},
                ))

        if product in discounts and discounts[product][0] - typical > 0.02:
            rate, gross = discounts[product]
            gap = (rate - typical) * gross * annual
            found.append(Opportunity(
                type="discount_reduction", subject=product,
                action=f"Review discounting: {rate:.1%} against a product median of {typical:.1%}.",
                annual_impact_low=0.0, annual_impact_mid=money(gap * 0.25),
                annual_impact_high=money(gap * 0.5), impact_measure="gross profit",
                confidence="low",
                confidence_reason="The effect of smaller discounts on volume has not been measured.",
                effort="medium",
                assumptions=[scaled, "25% (mid) to 50% (high) of the excess discount is recovered with no volume loss; none in the low case."],
                evidence={"discount_rate": round(rate, 4), "median_rate": round(typical, 4)},
            ))

        costed = [l for l in recent if l.product == product and l.cogs is not None]
        loss = float(sum(l.cogs + (l.variable_cost or 0) - l.net_revenue for l in costed))
        if loss > 0:
            found.append(Opportunity(
                type="loss_making_product", subject=product,
                action="Fix price or cost, or consider withdrawing the product.",
                annual_impact_low=0.0, annual_impact_mid=money(loss * annual * 0.5),
                annual_impact_high=money(loss * annual), impact_measure="gross profit",
                confidence="medium" if len(costed) >= 10 else "low",
                confidence_reason=f"Loss observed on {len(costed)} costed sales; the remedy is untested.",
                effort="high",
                assumptions=[scaled, "Half (mid) to all (high) of the loss is removed; effects on other products are ignored."],
                evidence={"observed_loss": money(loss), "rows": len(costed)},
            ))

    for row in customers(business)["customers"]:
        if row["activity"] == "lapsed" and row["value_tier"] in ("A", "B"):
            past = [l for l in business.lines if l.customer == row["customer"] and l.day]
            last = max(month_index(l.day) for l in past)
            year = [l for l in past if month_index(l.day) > last - 12]
            value = float(sum(l.net_revenue for l in year))
            if value <= 0:
                continue
            found.append(Opportunity(
                type="customer_win_back", subject=row["customer"],
                action=f"Contact this customer; no purchase for {row['days_since_last_purchase']} days.",
                annual_impact_low=0.0, annual_impact_mid=money(value * 0.1),
                annual_impact_high=money(value * 0.25), impact_measure="net revenue",
                confidence="low",
                confidence_reason="No win-back history is available.",
                effort="low",
                assumptions=["10% (mid) to 25% (high) of the customer's last active 12 months of revenue returns."],
                evidence={"last_active_year_revenue": money(value), "value_tier": row["value_tier"]},
            ))
    return prioritise(found, gross_margin(business))


def prioritise(items: List[Opportunity], gross_margin: float = 1.0) -> List[Opportunity]:
    """score = profit-equivalent mid impact x confidence weight / effort divisor.

    Revenue impacts are multiplied by the gross margin so they compare with profit impacts.
    """
    for item in items:
        factor = gross_margin if item.impact_measure == "net revenue" else 1.0
        item.score = round(item.annual_impact_mid * factor
                           * CONFIDENCE_WEIGHT[item.confidence] / EFFORT_DIVISOR[item.effort], 2)
    items.sort(key=lambda o: (-o.score, o.type, o.subject))
    for position, item in enumerate(items, start=1):
        item.rank = position
    return items


def gross_margin(business: Business) -> float:
    """Overall margin as a 0..1 ratio; 1.0 when costs are unknown."""
    costed = [l for l in business.lines if l.cogs is not None]
    revenue = sum(l.net_revenue for l in costed)
    if revenue <= 0:
        return 1.0
    return max(0.0, float(sum(l.net_revenue - l.cogs for l in costed) / revenue))
