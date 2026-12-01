"""Validated tools. Each returns evidence computed by the deterministic engines.

Agents never calculate: they receive these items and cite their ids.
"""

from typing import Dict, List, Tuple

from finance.calculations import Calculator, by_period, by_product, discount_impact
from intelligence import opportunities, pricing, revenue
from intelligence.linking import Business
from intelligence.models import PriceConstraints

TOP = 8


def _clean(text: object) -> str:
    return " ".join(str(text).split())[:80]


class Collector:
    def __init__(self, prefix: str):
        self.prefix = prefix
        self.items: Dict[str, dict] = {}

    def add(self, kind: str, statement: str, data: dict) -> None:
        key = f"{self.prefix}-{len(self.items) + 1:03d}"
        self.items[key] = {"id": key, "kind": kind, "statement": statement, "data": data}


def _values(metrics: dict, names) -> dict:
    return {n: {"value": metrics[n].value, "status": metrics[n].status.value, "unit": metrics[n].unit}
            for n in names if n in metrics and metrics[n].value is not None}


def _describe(values: dict, currency: str) -> str:
    unit = {"money": f" {currency}", "percent": "%", "points": " points", "units": " units"}
    parts = []
    for name, item in values.items():
        flag = "" if item["status"] == "ok" else f" ({item['status']})"
        parts.append(f"{name.replace('_pct', '').replace('_', ' ')} {item['value']}{unit[item['unit']]}{flag}")
    return "; ".join(parts) or "no values available"


def data_quality(business: Business) -> Dict[str, dict]:
    out = Collector("DATA")
    days = sorted(line.day for line in business.lines if line.day)
    coverage = {
        "valid_sales_rows": len(business.lines),
        "excluded_sales_rows": business.excluded_rows,
        "rows_with_cost": sum(l.cogs is not None for l in business.lines),
        "rows_with_product": sum(l.product is not None for l in business.lines),
        "rows_with_customer": sum(l.customer is not None for l in business.lines),
        "first_date": days[0].isoformat() if days else None,
        "last_date": days[-1].isoformat() if days else None,
        "files": sorted(business.sources),
    }
    out.add("coverage", "Data coverage: " + "; ".join(f"{k.replace('_', ' ')} {v}" for k, v in coverage.items()), coverage)
    for warning in business.warnings:
        out.add("data_warning", f"{warning.code}: {warning.message} Affected rows: {warning.row_count}.",
                {"code": warning.code, "rows": warning.row_count})
    return out.items


def financial(business: Business) -> Dict[str, dict]:
    out = Collector("FIN")
    calc = Calculator(business.currency, business.excluded_rows)
    names = ("net_revenue", "gross_profit", "gross_margin_pct", "contribution_margin", "total_discounts")

    def add(kind, label, metrics, wanted=names, extra=None):
        values = _values(metrics, wanted)
        out.add(kind, f"{label}: {_describe(values, business.currency)}.", {**(extra or {}), "metrics": values})

    add("summary", "All sales", calc.summarise(business.lines))
    for period in by_period(calc, business.lines, "month")[-6:]:
        add("month", f"Month {period['period']}", period["metrics"],
            ("net_revenue", "gross_margin_pct", "net_revenue_growth_pct"), {"period": period["period"]})
    products = by_product(calc, [l for l in business.lines if l.product])
    shown = products[:TOP] + [p for p in products[TOP:][-3:]]
    for item in shown:
        name = _clean(item["product"])
        add("product", f"Product {name}, profit rank {item['rank']}", item["metrics"],
            names + ("revenue_share_pct",), {"product": name})
    add("discount", "Discount effect", discount_impact(calc, business.lines)["metrics"],
        ("total_discounts", "discounted_line_share_pct", "pre_discount_gross_margin_pct",
         "post_discount_gross_margin_pct", "discount_margin_erosion_points"))
    for name, amount in sorted(business.operating_expenses.items()):
        out.add("operating_expense", f"Operating expense {_clean(name)}: {amount} {business.currency}, all dates in the costs file.",
                {"amount": str(amount)})
    return out.items


def pricing_evidence(business: Business, constraints: PriceConstraints) -> Dict[str, dict]:
    out = Collector("PRC")
    ranked = sorted(pricing.priced_lines(business).items(),
                    key=lambda i: (-sum(l.net_revenue for l in i[1]), i[0]))[:TOP]
    spread = {d["product"]: d for d in pricing.distribution(business)}
    for product, lines in ranked:
        name, row = _clean(product), spread[product]
        text = (f"Product {name} realised price: average {row['average_realised_price']}, "
                f"min {row['min']}, max {row['max']} {business.currency}")
        if row["competitor_median_price"] is not None:
            text += (f"; competitor median {row['competitor_median_price']}, "
                     f"premium {row['premium_vs_competitors_pct']}%")
        out.add("price_distribution", text + ".", row)
        estimate = pricing.estimate_elasticity(product, lines, business.as_of)
        text = f"Product {name} elasticity {estimate.status}: {estimate.reason}"
        if estimate.elasticity is not None:
            text += (f" Elasticity {estimate.elasticity}, 95% interval {estimate.ci95_low} to "
                     f"{estimate.ci95_high}, {estimate.observations} months, confidence {estimate.confidence}.")
        out.add("elasticity", f"{text} {estimate.interpretation}", estimate.model_dump())
    for item in opportunities.identify(business, constraints):
        if item.type == "price_change":
            _opportunity(out, item, business.currency, _clean(item.subject))
    return out.items


def revenue_evidence(business: Business, constraints: PriceConstraints,
                     months: int) -> Tuple[Dict[str, dict], Dict[str, str]]:
    """Customer identifiers are replaced by aliases before anything reaches the model."""
    out = Collector("REV")
    result = revenue.customers(business)
    rows = result["customers"]
    aliases = {f"customer_{i}": r["customer"] for i, r in enumerate(rows, start=1)}
    by_name = {real: alias for alias, real in aliases.items()}
    for row in rows[:TOP]:
        alias = by_name[row["customer"]]
        out.add("customer", f"{alias}: net revenue {row['net_revenue']} {business.currency}, "
                            f"value tier {row['value_tier']}, {row['activity']}.",
                {**row, "customer": alias})
    groups = revenue.segments(business, rows)
    for group in groups["by_business_segment"][:TOP]:
        name = _clean(group["segment"])
        out.add("segment", f"Segment {name}: {group['customers']} customers, net revenue "
                           f"{group['net_revenue']} {business.currency}, {group['lapsed_customers']} lapsed.", group)
    trend = revenue.trend(business)
    out.add("trend", f"Revenue trend: average monthly change {trend['average_monthly_change']} "
                     f"{business.currency}; last 3 months against prior 3: {trend['last_3_vs_prior_3_pct']}%. "
                     f"Seasonality {trend['seasonality']['status']}.", trend)
    forecast = revenue.forecast(business, months)
    if forecast["status"] == "forecast":
        points = "; ".join(f"{p['month']} {p['forecast']} (range {p['low']} to {p['high']})" for p in forecast["points"])
        out.add("forecast", f"Baseline forecast using {forecast['model']} in {business.currency}: {points}. "
                            f"{forecast['caveat']}", forecast)
    else:
        out.add("forecast", f"No forecast: {forecast['reason']}", forecast)
    found = [o for o in opportunities.identify(business, constraints) if o.type != "price_change"]
    for item in found[:TOP]:
        subject = by_name[item.subject] if item.type == "customer_win_back" else _clean(item.subject)
        _opportunity(out, item, business.currency, subject)
    return out.items, aliases


def _opportunity(out: Collector, item, currency: str, subject: str) -> None:
    action = item.action
    if item.type == "discount_reduction":
        rate, typical = item.evidence["discount_rate"], item.evidence["median_rate"]
        action = f"Review discounting: {100 * rate:.1f}% against a product median of {100 * typical:.1f}%."
    data = {**item.model_dump(), "subject": subject, "action": action}
    out.add(item.type, f"Opportunity ({item.type}) for {subject}: {action} Estimated annual "
                       f"{item.impact_measure} impact {item.annual_impact_mid} {currency} (range "
                       f"{item.annual_impact_low} to {item.annual_impact_high}), confidence {item.confidence}. "
                       f"Assumptions: {' '.join(item.assumptions)}", data)
