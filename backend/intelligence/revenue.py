"""Customer aggregation, segmentation, trend and forecast (REV-001 to REV-004)."""

import calendar
from typing import Dict, List

from intelligence.linking import Business
from intelligence.series import month_index, month_label, money, percentile

LAPSED_DAYS = 90
MIN_HISTORY = 6
MIN_FOLDS = 3


def customers(business: Business) -> dict:
    groups: Dict[str, list] = {}
    unattributed = 0.0
    for line in business.lines:
        if line.customer:
            groups.setdefault(line.customer, []).append(line)
        else:
            unattributed += float(line.net_revenue)
    rows = []
    for name, lines in groups.items():
        costed = [l for l in lines if l.cogs is not None]
        days = [l.day for l in lines if l.day]
        rows.append({
            "customer": name,
            "segment": business.segments.get(name),
            "net_revenue": money(sum(l.net_revenue for l in lines)),
            "gross_profit": money(sum(l.net_revenue - l.cogs for l in costed)) if costed else None,
            "profit_coverage_rows": [len(costed), len(lines)],
            "discounts": money(sum(l.discount or 0 for l in lines)),
            "transactions": len(lines),
            "first_purchase": min(days).isoformat() if days else None,
            "last_purchase": max(days).isoformat() if days else None,
            "days_since_last_purchase": (business.as_of - max(days)).days if days else None,
        })
    rows.sort(key=lambda r: (-r["net_revenue"], r["customer"]))
    total = sum(r["net_revenue"] for r in rows if r["net_revenue"] > 0)
    running = 0.0
    for row in rows:
        # Value tier by cumulative revenue before this customer: A first 80%, B next 15%, C rest.
        share = running / total if total else 1
        positive = row["net_revenue"] > 0
        row["value_tier"] = "C" if not positive or share >= 0.95 else "A" if share < 0.80 else "B"
        running += max(row["net_revenue"], 0)
        gap = row["days_since_last_purchase"]
        row["activity"] = "unknown" if gap is None else "lapsed" if gap > LAPSED_DAYS else "active"
    top = sum(max(r["net_revenue"], 0) for r in rows[:10])
    return {
        "customers": rows,
        "top_10_revenue_share_pct": round(100 * top / total, 2) if total else None,
        "unattributed_net_revenue": money(unattributed),
        "as_of": business.as_of.isoformat() if business.as_of else None,
    }


def segments(business: Business, customer_rows: List[dict]) -> dict:
    def group(key) -> List[dict]:
        groups: Dict[str, list] = {}
        for row in customer_rows:
            groups.setdefault(key(row), []).append(row)
        result = []
        for name, rows in groups.items():
            profits = [r["gross_profit"] for r in rows if r["gross_profit"] is not None]
            revenue = sum(r["net_revenue"] for r in rows)
            result.append({
                "segment": name,
                "customers": len(rows),
                "net_revenue": money(revenue),
                "average_revenue_per_customer": money(revenue / len(rows)),
                "gross_profit": money(sum(profits)) if profits else None,
                "lapsed_customers": sum(r["activity"] == "lapsed" for r in rows),
            })
        return sorted(result, key=lambda r: (-r["net_revenue"], r["segment"]))

    return {
        "by_business_segment": group(lambda r: r["segment"] or "(unassigned)") if business.segments else [],
        "by_value_tier": group(lambda r: r["value_tier"]),
        "rules": f"Tiers: A = top 80% of revenue, B = next 15%, C = rest. Lapsed: no purchase for over {LAPSED_DAYS} days.",
    }


def revenue_series(business: Business):
    """Monthly net revenue; None marks months with no rows. Drops an unfinished last month."""
    totals: Dict[int, float] = {}
    for line in business.lines:
        if line.day:
            index = month_index(line.day)
            totals[index] = totals.get(index, 0.0) + float(line.net_revenue)
    if not totals:
        return [], None
    dropped = None
    end = business.as_of
    if end.day < calendar.monthrange(end.year, end.month)[1]:
        dropped = month_label(max(totals))
        del totals[max(totals)]
    if not totals:
        return [], dropped
    return [(i, totals.get(i)) for i in range(min(totals), max(totals) + 1)], dropped


def trend(business: Business) -> dict:
    series, dropped = revenue_series(business)
    known = [(i, v) for i, v in series if v is not None]
    result = {
        "months": [{"month": month_label(i), "net_revenue": None if v is None else money(v)} for i, v in series],
        "excluded_incomplete_month": dropped,
        "average_monthly_change": None,
        "last_3_vs_prior_3_pct": None,
        "seasonality": {"status": "insufficient_evidence",
                        "reason": "Needs 24 consecutive months."},
    }
    if len(known) >= 3:
        mean_x = sum(i for i, _ in known) / len(known)
        mean_y = sum(v for _, v in known) / len(known)
        slope = sum((i - mean_x) * (v - mean_y) for i, v in known) / sum((i - mean_x) ** 2 for i, _ in known)
        result["average_monthly_change"] = money(slope)
    recent = [v for _, v in series[-6:]]
    if len(recent) == 6 and None not in recent and sum(recent[:3]) > 0:
        result["last_3_vs_prior_3_pct"] = round(100 * (sum(recent[3:]) / sum(recent[:3]) - 1), 2)
    values = [v for _, v in series]
    if len(values) >= 24 and None not in values:
        # Whole years only, so every calendar month has equal weight.
        used = series[-(len(series) // 12 * 12):]
        average = sum(v for _, v in used) / len(used)
        if average > 0:
            result["seasonality"] = {
                "status": "descriptive",
                "index_by_calendar_month": {
                    str(m + 1): round(sum(v for i, v in used if i % 12 == m) / (len(used) // 12) / average, 4)
                    for m in range(12)
                },
                "reason": "1.0 is an average month. Not adjusted for trend.",
            }
    return result


def _naive(history, step):
    return history[-1]


def _moving_average(history, step):
    return sum(history[-3:]) / 3


def _linear(history, step):
    n = len(history)
    mean_x, mean_y = (n - 1) / 2, sum(history) / n
    slope = sum((i - mean_x) * (v - mean_y) for i, v in enumerate(history)) / sum((i - mean_x) ** 2 for i in range(n))
    return mean_y + slope * (n - 1 + step - mean_x)


def _seasonal(history, step):
    return history[len(history) - 12 + (step - 1) % 12]


# name -> (function, months of history required)
MODELS = {"naive": (_naive, 1), "moving_average_3": (_moving_average, 3),
          "linear_trend": (_linear, 3), "seasonal_naive": (_seasonal, 12)}


def forecast(business: Business, horizon: int = 3) -> dict:
    """Pick the baseline with the lowest rolling-origin backtest error."""
    series, dropped = revenue_series(business)
    values = [v for _, v in series]
    result = {"status": "unavailable", "excluded_incomplete_month": dropped}
    if None in values:
        return {**result, "reason": "Some months have no data, so zero sales and missing data cannot be told apart."}
    if len(values) < MIN_HISTORY:
        return {**result, "reason": f"Needs at least {MIN_HISTORY} complete months; found {len(values)}."}

    # Every model is scored on the same origins so their errors are comparable.
    scores = {}
    candidates = {n: m for n, m in MODELS.items() if len(values) - m[1] >= MIN_FOLDS}
    start = max(3, max(needed for _, needed in candidates.values()))
    for name, (model, _) in candidates.items():
        errors: Dict[int, list] = {}
        actuals = []
        for origin in range(start, len(values)):
            for step in range(1, min(horizon, len(values) - origin) + 1):
                actual = values[origin + step - 1]
                errors.setdefault(step, []).append(abs(model(values[:origin], step) - actual))
                actuals.append(actual)
        flat = [e for step in errors.values() for e in step]
        scale = sum(abs(a) for a in actuals)
        scores[name] = {
            "mae": sum(flat) / len(flat),
            "wape_pct": round(100 * sum(flat) / scale, 2) if scale else None,
            "folds": len(values) - start,
            "errors": errors,
        }
    best = min(scores, key=lambda n: (scores[n]["mae"], n))
    errors = scores[best]["errors"]
    points = []
    for step in range(1, horizon + 1):
        value = MODELS[best][0](values, step)
        observed = errors.get(step)
        band = percentile(observed, 0.8) if observed and len(observed) >= MIN_FOLDS else None
        points.append({
            "month": month_label(series[-1][0] + step),
            "forecast": money(value),
            "low": None if band is None else money(value - band),
            "high": None if band is None else money(value + band),
        })
    return {
        **result,
        "status": "forecast",
        "model": best,
        "points": points,
        "backtest": {n: {"mae": money(s["mae"]), "wape_pct": s["wape_pct"], "folds": s["folds"]}
                     for n, s in scores.items()},
        "interval": "Forecast plus or minus the 80th percentile of backtest errors at that horizon; null with too few tests.",
        "caveat": "Baseline only. The model was chosen on the same backtest, so real errors may be larger.",
    }
