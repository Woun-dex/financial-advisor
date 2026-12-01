"""Price distribution, history and elasticity (PRC-002 to PRC-004).

Money is summed in Decimal upstream; statistics here use floats.
"""

import math
from datetime import date
from typing import Dict, List

from finance.models import SalesLine
from intelligence.linking import Business
from intelligence.models import Elasticity, ProductBaseline
from intelligence.series import last_complete_month, median, money, month_index, month_label, percentile

MIN_PERIODS = 6
MIN_DISTINCT_PRICES = 3
MIN_PRICE_RANGE_PCT = 5.0
# Two-sided 95% Student t values for 1..30 degrees of freedom.
_T95 = (12.706, 4.303, 3.182, 2.776, 2.571, 2.447, 2.365, 2.306, 2.262, 2.228, 2.201, 2.179,
        2.160, 2.145, 2.131, 2.120, 2.110, 2.101, 2.093, 2.086, 2.080, 2.074, 2.069, 2.064,
        2.060, 2.056, 2.052, 2.048, 2.045, 2.042)


def priced_lines(business: Business) -> Dict[str, List[SalesLine]]:
    """Positive sales with a product and quantity; returns are not price observations."""
    result: Dict[str, List[SalesLine]] = {}
    for line in business.lines:
        if line.product and line.quantity and line.quantity > 0 and line.net_revenue > 0:
            result.setdefault(line.product, []).append(line)
    return dict(sorted(result.items()))


def _unit_price(lines: List[SalesLine]) -> float:
    return float(sum(l.net_revenue for l in lines) / sum(l.quantity for l in lines))


def _unit_cost(lines: List[SalesLine]):
    costed = [l for l in lines if l.cogs is not None]
    if not costed:
        return None
    total = sum(l.cogs + (l.variable_cost or 0) for l in costed)
    return float(total / sum(l.quantity for l in costed))


def distribution(business: Business) -> List[dict]:
    result = []
    for product, lines in priced_lines(business).items():
        prices = [float(l.net_revenue / l.quantity) for l in lines]
        average = _unit_price(lines)
        rivals = [float(p) for p in business.competitor_prices.get(product, [])]
        rival = median(rivals) if rivals else None
        list_price = business.list_prices.get(product)
        result.append({
            "product": product,
            "category": business.categories.get(product),
            "transactions": len(lines),
            "units": float(sum(l.quantity for l in lines)),
            "min": money(min(prices)),
            "p25": money(percentile(prices, 0.25)),
            "median": money(median(prices)),
            "p75": money(percentile(prices, 0.75)),
            "max": money(max(prices)),
            "average_realised_price": money(average),
            "list_price": money(list_price) if list_price else None,
            "competitor_median_price": money(rival) if rival else None,
            "competitor_observations": len(rivals),
            "premium_vs_competitors_pct": round(100 * (average / rival - 1), 2) if rival else None,
        })
    return result


def monthly(lines: List[SalesLine]) -> List[dict]:
    groups: Dict[int, List[SalesLine]] = {}
    for line in lines:
        if line.day:
            groups.setdefault(month_index(line.day), []).append(line)
    result = []
    for index in sorted(groups):
        rows = groups[index]
        price, cost = _unit_price(rows), _unit_cost(rows)
        result.append({
            "index": index,
            "month": month_label(index),
            "price": price,
            "units": float(sum(l.quantity for l in rows)),
            "revenue": float(sum(l.net_revenue for l in rows)),
            "unit_cost": cost,
            "margin_pct": None if cost is None else 100 * (price - cost) / price,
        })
    return result


def price_changes(business: Business, threshold_pct: float = 1.0) -> List[dict]:
    result = []
    for product, lines in priced_lines(business).items():
        history = monthly(lines)
        changes = []
        for before, after in zip(history, history[1:]):
            change = 100 * (after["price"] / before["price"] - 1)
            if abs(change) < threshold_pct:
                continue
            changes.append({
                "from_month": before["month"],
                "to_month": after["month"],
                "months_apart": after["index"] - before["index"],
                "price_before": money(before["price"]),
                "price_after": money(after["price"]),
                "price_change_pct": round(change, 2),
                "units_change_pct": round(100 * (after["units"] / before["units"] - 1), 2),
                "revenue_change_pct": round(100 * (after["revenue"] / before["revenue"] - 1), 2),
            })
        margins = [m["margin_pct"] for m in history if m["margin_pct"] is not None]
        trend = None
        if len(margins) >= 6:
            trend = round(sum(margins[-3:]) / 3 - sum(margins[-6:-3]) / 3, 2)
        result.append({
            "product": product,
            "changes": changes,
            "margin_change_points_last_3_vs_prior_3_months": trend,
            "declining_margin": None if trend is None else trend < -1,
            "interpretation": "Observed before and after values. Other factors may explain them.",
        })
    return result


def estimate_elasticity(product: str, lines: List[SalesLine], as_of: date) -> Elasticity:
    """Ordinary least squares of ln(monthly units) on ln(monthly average price)."""
    end = last_complete_month(as_of) if as_of else None
    history = [m for m in monthly(lines) if end is None or m["index"] <= end]
    n = len(history)

    def stop(reason: str) -> Elasticity:
        return Elasticity(product=product, status="insufficient_evidence",
                          reason=reason, observations=n)

    if n < MIN_PERIODS:
        return stop(f"Needs at least {MIN_PERIODS} months of sales; found {n}.")
    prices = [m["price"] for m in history]
    if len({round(p, 2) for p in prices}) < MIN_DISTINCT_PRICES:
        return stop(f"Needs at least {MIN_DISTINCT_PRICES} different monthly prices.")
    if 100 * (max(prices) / min(prices) - 1) < MIN_PRICE_RANGE_PCT:
        return stop(f"Prices varied by less than {MIN_PRICE_RANGE_PCT}%.")

    x = [math.log(p) for p in prices]
    y = [math.log(m["units"]) for m in history]
    mean_x, mean_y = sum(x) / n, sum(y) / n
    sxx = sum((v - mean_x) ** 2 for v in x)
    slope = sum((a - mean_x) * (b - mean_y) for a, b in zip(x, y)) / sxx
    residual = sum((b - mean_y - slope * (a - mean_x)) ** 2 for a, b in zip(x, y))
    total = sum((b - mean_y) ** 2 for b in y)
    r_squared = 1 - residual / total if total > 1e-12 else 0.0
    error = math.sqrt(residual / (n - 2) / sxx)
    t = _T95[n - 3] if n - 2 <= len(_T95) else 1.96
    low, high = slope - t * error, slope + t * error

    if high < 0:
        status = "estimated"
        reason = "Higher prices coincided with lower volume (95% interval below zero)."
        confidence = "medium" if n >= 12 and r_squared >= 0.5 else "low"
    else:
        status, confidence = "inconclusive", "none"
        reason = ("The 95% interval includes zero or is positive, so demand response "
                  "cannot be established from this data.")
    return Elasticity(
        product=product, status=status, reason=reason, observations=n,
        elasticity=round(slope, 4), ci95_low=round(low, 4), ci95_high=round(high, 4),
        r_squared=round(r_squared, 4), confidence=confidence,
    )


def elasticities(business: Business) -> List[Elasticity]:
    return [estimate_elasticity(p, rows, business.as_of) for p, rows in priced_lines(business).items()]


def baseline(business: Business, product: str, months: int = 3) -> ProductBaseline:
    lines = priced_lines(business).get(product)
    if not lines:
        raise ValueError(f"No priced sales for product '{product}'.")
    history = monthly(lines)
    if not history:
        raise ValueError(f"Product '{product}' has no dated sales.")
    # Complete calendar months only; months without sales count as zero.
    start = month_index(min(l.day for l in business.lines if l.day))
    end = last_complete_month(business.as_of)
    if end < start:
        raise ValueError("No complete month of sales data is available.")
    first = max(end - months + 1, start)
    window = [l for l in lines if l.day and first <= month_index(l.day) <= end]
    if not window:
        raise ValueError(f"Product '{product}' has no sales in the last {months} months.")
    rivals = [float(p) for p in business.competitor_prices.get(product, [])]
    return ProductBaseline(
        product=product,
        months=[month_label(i) for i in range(first, end + 1)],
        price=_unit_price(window),
        monthly_units=float(sum(l.quantity for l in window)) / (end - first + 1),
        unit_cost=_unit_cost(window),
        observed_min_price=min(m["price"] for m in history),
        observed_max_price=max(m["price"] for m in history),
        competitor_price=median(rivals) if rivals else None,
    )
