"""Plain Markdown rendering of a report dictionary (JSON form)."""

from typing import List

_SUMMARY = (
    "gross_revenue", "total_discounts", "net_revenue", "units_sold", "cogs", "gross_profit",
    "gross_margin_pct", "variable_costs", "contribution_margin", "contribution_margin_pct",
    "discount_rate_pct",
)


def _label(name: str) -> str:
    return name.replace("_pct", " %").replace("_", " ").capitalize()


def _escape(text: object) -> str:
    return str(text).replace("|", "\\|").replace("\n", " ")


def _value(metric: dict) -> str:
    if metric["value"] is None:
        return "n/a"
    mark = {"partial": " (partial)", "assumed": " (assumed)"}.get(metric["status"], "")
    return metric["value"] + mark


def _table(header: List[str], rows: List[List[str]]) -> List[str]:
    out = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    out += ["| " + " | ".join(_escape(c) for c in row) + " |" for row in rows]
    return out + [""]


def to_markdown(report: dict) -> str:
    provenance = report["provenance"]
    rows = provenance["rows"]
    out = [
        "# Financial performance report", "",
        f"Source: {_escape(provenance['source_file'])}  ",
        f"SHA-256: `{provenance['source_sha256']}`  ",
        f"Calculation version: {provenance['calculation_version']}  ",
        f"Currency: {report['currency']}  ",
        f"Rows read / used / excluded: {rows['read']} / {rows['used']} / {rows['excluded']}", "",
        "## Warnings", "",
    ]
    if report["warnings"]:
        out += _table(["Severity", "Message", "Rows", "Sample rows"], [
            [w["severity"], w["message"], w["row_count"] or "-",
             ", ".join(map(str, w["sample_rows"])) or "-"]
            for w in report["warnings"]
        ])
    else:
        out += ["None.", ""]

    out += ["## Summary", ""]
    out += _table(["Metric", "Value"], [[_label(n), _value(report["summary"][n])] for n in _SUMMARY])

    columns = ("net_revenue", "gross_profit", "gross_margin_pct", "contribution_margin")
    for granularity, periods in report["periods"].items():
        if periods:
            names = columns + ("net_revenue_growth_pct",)
            out += [f"## By {granularity}", ""]
            out += _table(["Period"] + [_label(n) for n in names], [
                [p["period"]] + [_value(p["metrics"][n]) for n in names] for p in periods
            ])

    if report["products"]:
        names = columns + ("revenue_share_pct",)
        out += ["## Product profitability", ""]
        out += _table(["Rank", "Product"] + [_label(n) for n in names], [
            [p["rank"], p["product"] or "(unassigned)"] + [_value(p["metrics"][n]) for n in names]
            for p in report["products"]
        ])

    impact = report["discount_impact"]
    out += ["## Discount impact", ""]
    out += _table(["Metric", "Value"], [[_label(n), _value(m)] for n, m in impact["metrics"].items()])
    names = ("net_revenue", "total_discounts", "gross_margin_pct")
    out += _table(["Discount band", "Rows"] + [_label(n) for n in names], [
        [b["band"], b["row_count"]] + [_value(b["metrics"][n]) for n in names] for b in impact["bands"]
    ])

    out += ["## Formulas", ""]
    out += _table(["Metric", "Formula"], [[k, v] for k, v in provenance["formulas"].items()])
    return "\n".join(out)
