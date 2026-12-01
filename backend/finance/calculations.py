"""Pure metric calculations (FIN-002 to FIN-009)."""

from decimal import Decimal
from typing import Callable, Dict, Iterable, List, Optional, Sequence, Tuple

from finance.formulas import FORMULAS, MONEY, UNITS
from finance.models import CalculationError, Metric, MetricStatus, SalesLine
from finance.money import ZERO, format_decimal, minor_units

Metrics = Dict[str, Metric]
Value = Callable[[SalesLine], Decimal]
PERCENT_PLACES = 4


class Calculator:
    def __init__(self, currency: str, excluded_rows: int = 0):
        self.money_places = minor_units(currency)
        # Excluded rows may belong to any group, so every metric is then incomplete.
        self.excluded_rows = excluded_rows

    def metric(self, formula_id: str, value: Optional[Decimal], used: int, total: int,
               assumed: bool = False, note: Optional[str] = None) -> Metric:
        unit = FORMULAS[formula_id][0]
        if value is None:
            status, text = MetricStatus.UNAVAILABLE, None
        else:
            if used < total or self.excluded_rows:
                status = MetricStatus.PARTIAL
            elif assumed:
                status = MetricStatus.ASSUMED
            else:
                status = MetricStatus.OK
            if unit == MONEY:
                text = format_decimal(value, self.money_places)
            elif unit == UNITS:
                text = format(value, "f")
            else:
                text = format_decimal(value, PERCENT_PLACES)
        return Metric(value=text, unit=unit, status=status, formula_id=formula_id,
                      rows_used=used, rows_total=total, note=note)

    def total(self, formula_id: str, lines: Sequence[SalesLine], required: Tuple[str, ...],
              value: Value, uses_discount: bool = False) -> Metric:
        rows = _having(lines, required)
        if not rows:
            return self.metric(formula_id, None, 0, len(lines),
                               note=f"No rows with {', '.join(required)}.")
        return self.metric(formula_id, sum(map(value, rows), ZERO), len(rows), len(lines),
                           uses_discount and any(r.discount_assumed for r in rows))

    def ratio(self, formula_id: str, lines: Sequence[SalesLine], required: Tuple[str, ...],
              numerator: Value, denominator: Value, uses_discount: bool = True) -> Metric:
        rows = _having(lines, required)
        bottom = sum(map(denominator, rows), ZERO)
        if not rows or bottom <= 0:
            note = f"No rows with {', '.join(required)}." if not rows else "Denominator is zero or negative."
            return self.metric(formula_id, None, len(rows), len(lines), note=note)
        value = 100 * sum(map(numerator, rows), ZERO) / bottom
        return self.metric(formula_id, value, len(rows), len(lines),
                           uses_discount and any(r.discount_assumed for r in rows))

    def summarise(self, lines: Sequence[SalesLine]) -> Metrics:
        costed = ("net_revenue", "cogs")
        contributed = ("net_revenue", "cogs", "variable_cost")
        return {
            "gross_revenue": self.total("gross_revenue", lines, ("gross_revenue",), lambda r: r.gross_revenue),
            "total_discounts": self.total("total_discounts", lines, ("discount",), lambda r: r.discount, True),
            "net_revenue": self.total("net_revenue", lines, ("net_revenue",), lambda r: r.net_revenue, True),
            "units_sold": self.total("units_sold", lines, ("quantity",), lambda r: r.quantity),
            "cogs": self.total("cogs", lines, ("cogs",), lambda r: r.cogs),
            "gross_profit": self.total("gross_profit", lines, costed, _gross_profit, True),
            "gross_margin_pct": self.ratio("gross_margin_pct", lines, costed, _gross_profit, _net),
            "variable_costs": self.total("variable_costs", lines, ("variable_cost",), lambda r: r.variable_cost),
            "contribution_margin": self.total("contribution_margin", lines, contributed, _contribution, True),
            "contribution_margin_pct": self.ratio("contribution_margin_pct", lines, contributed, _contribution, _net),
            "discount_rate_pct": self.ratio("discount_rate_pct", lines, ("gross_revenue", "discount"),
                                            lambda r: r.discount, lambda r: r.gross_revenue),
        }


def _having(lines: Iterable[SalesLine], required: Tuple[str, ...]) -> List[SalesLine]:
    return [r for r in lines if all(getattr(r, name) is not None for name in required)]


def _net(line: SalesLine) -> Decimal:
    return line.net_revenue


def _gross_profit(line: SalesLine) -> Decimal:
    return line.net_revenue - line.cogs


def _contribution(line: SalesLine) -> Decimal:
    return line.net_revenue - line.cogs - line.variable_cost


# --- Periods and growth ---------------------------------------------------------

PERIODS_PER_YEAR = {"month": 12, "quarter": 4, "year": 1}


def _period_index(line: SalesLine, granularity: str) -> int:
    per_year = PERIODS_PER_YEAR[granularity]
    return line.day.year * per_year + (line.day.month - 1) * per_year // 12


def _period_label(index: int, granularity: str) -> str:
    year, part = divmod(index, PERIODS_PER_YEAR[granularity])
    if granularity == "month":
        return f"{year}-{part + 1:02d}"
    if granularity == "quarter":
        return f"{year}-Q{part + 1}"
    return str(year)


def by_period(calc: Calculator, lines: Sequence[SalesLine], granularity: str) -> List[dict]:
    groups: Dict[int, List[SalesLine]] = {}
    for line in lines:
        if line.day is not None:
            groups.setdefault(_period_index(line, granularity), []).append(line)
    if not groups:
        return []

    undated = sum(1 for line in lines if line.day is None)
    revenue = {i: sum(map(_net, rows), ZERO) for i, rows in groups.items()}

    def growth(formula_id: str, index: int, previous: int) -> Metric:
        rows = groups.get(index, [])
        used = len(rows) + len(groups.get(previous, []))
        if index not in groups or previous not in groups:
            note = "No data for this period or the comparison period."
        elif revenue[previous] <= 0:
            note = "Comparison period revenue is zero or negative."
        else:
            value = 100 * (revenue[index] - revenue[previous]) / revenue[previous]
            assumed = any(r.discount_assumed for r in rows + groups[previous])
            return calc.metric(formula_id, value, used, used + undated, assumed)
        return calc.metric(formula_id, None, used, used + undated, note=note)

    if max(groups) - min(groups) >= 100 * PERIODS_PER_YEAR[granularity]:
        raise CalculationError("Dates span more than 100 years; check the file for mistyped years.")

    result = []
    # Gaps are listed explicitly: no rows may mean no sales or missing data.
    for index in range(min(groups), max(groups) + 1):
        rows = groups.get(index, [])
        metrics = calc.summarise(rows)
        if undated:
            for metric in metrics.values():
                if metric.status != MetricStatus.UNAVAILABLE:
                    metric.status = MetricStatus.PARTIAL
        metrics["net_revenue_growth_pct"] = growth("net_revenue_growth_pct", index, index - 1)
        if granularity != "year":
            metrics["net_revenue_yoy_growth_pct"] = growth(
                "net_revenue_yoy_growth_pct", index, index - PERIODS_PER_YEAR[granularity]
            )
        days = [r.day for r in rows]
        result.append({
            "period": _period_label(index, granularity),
            "row_count": len(rows),
            "first_date": min(days).isoformat() if days else None,
            "last_date": max(days).isoformat() if days else None,
            "metrics": metrics,
        })
    return result


# --- Products -------------------------------------------------------------------

def by_product(calc: Calculator, lines: Sequence[SalesLine]) -> List[dict]:
    """Products ranked by gross profit; unknown profit ranks last."""
    groups: Dict[Tuple[bool, str], List[SalesLine]] = {}
    for line in lines:
        groups.setdefault((line.product is None, line.product or ""), []).append(line)
    total = sum(map(_net, lines), ZERO)
    assumed = any(r.discount_assumed for r in lines)

    products = []
    for (unassigned, name), rows in groups.items():
        metrics = calc.summarise(rows)
        share = 100 * sum(map(_net, rows), ZERO) / total if total > 0 else None
        metrics["revenue_share_pct"] = calc.metric(
            "revenue_share_pct", share, len(rows), len(rows),
            assumed,
            None if share is not None else "Total revenue is zero or negative.",
        )
        products.append({
            "product": None if unassigned else name,
            "row_count": len(rows),
            "metrics": metrics,
        })

    def rank(item: dict):
        profit = item["metrics"]["gross_profit"].value
        return (profit is None, -Decimal(profit or 0), item["product"] or "")

    products.sort(key=rank)
    for position, item in enumerate(products, start=1):
        item["rank"] = position
    return products


# --- Discounts ------------------------------------------------------------------

# (label, exclusive lower bound, inclusive upper bound) of the line discount rate in percent.
DISCOUNT_BANDS = (("0-10%", 0, 10), ("10-20%", 10, 20), ("over 20%", 20, None))


def discount_impact(calc: Calculator, lines: Sequence[SalesLine]) -> dict:
    """Describes what discounts did to margin. It does not estimate effects on sales volume."""
    # Assumed-zero discounts say nothing about discounting, so they are left out.
    known = [r for r in lines if r.discount is not None and not r.discount_assumed]
    discounted = [r for r in known if r.discount != 0]
    full_price = [r for r in known if r.discount == 0]

    share = Decimal(100 * len(discounted)) / len(known) if known else None
    comparable = ("gross_revenue", "discount", "cogs")
    pre = calc.ratio("pre_discount_gross_margin_pct", known, comparable,
                     lambda r: r.gross_revenue - r.cogs, lambda r: r.gross_revenue)
    post = calc.ratio("post_discount_gross_margin_pct", known, comparable, _gross_profit, _net)
    erosion = None
    if pre.value is not None and post.value is not None:
        rows = _having(known, comparable)
        gross, net, cost = (sum((getattr(r, n) for r in rows), ZERO)
                            for n in ("gross_revenue", "net_revenue", "cogs"))
        erosion = 100 * (gross - cost) / gross - 100 * (net - cost) / net

    bands: Dict[str, List[SalesLine]] = {"none": full_price}
    for label, low, high in DISCOUNT_BANDS:
        bands[label] = [
            r for r in discounted
            if r.gross_revenue is not None and r.gross_revenue > 0
            and low < 100 * r.discount / r.gross_revenue
            and (high is None or 100 * r.discount / r.gross_revenue <= high)
        ]

    return {
        "rows_with_known_discount": len(known),
        "rows_total": len(lines),
        "metrics": {
            "total_discounts": calc.total("total_discounts", known, ("discount",), lambda r: r.discount),
            "discounted_line_share_pct": calc.metric("discounted_line_share_pct", share, len(known), len(lines)),
            "pre_discount_gross_margin_pct": pre,
            "post_discount_gross_margin_pct": post,
            "discount_margin_erosion_points": calc.metric(
                "discount_margin_erosion_points", erosion, pre.rows_used, pre.rows_total),
        },
        "discounted_lines": {"row_count": len(discounted), "metrics": calc.summarise(discounted)},
        "full_price_lines": {"row_count": len(full_price), "metrics": calc.summarise(full_price)},
        "bands": [
            {"band": label, "row_count": len(rows), "metrics": calc.summarise(rows)}
            for label, rows in bands.items()
        ],
    }
