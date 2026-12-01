"""FIN-010: hand-calculated expected results."""

import json

from finance import ReportConfig, build_report
from tests.conftest import GOLDEN

EXPECTED = json.loads((GOLDEN / "expected.json").read_text())


def build(content):
    return build_report(content, "sales.csv", ReportConfig(currency="USD"))


def values(metrics, names):
    return {name: metrics[name].value for name in names}


def test_summary(golden_bytes):
    report = build(golden_bytes)
    assert values(report["summary"], EXPECTED["summary"]) == EXPECTED["summary"]
    assert {m.status for m in report["summary"].values()} == {"ok"}
    assert report["warnings"] == []


def test_periods(golden_bytes):
    periods = build(golden_bytes)["periods"]
    for key, granularity in (("months", "month"), ("quarters", "quarter")):
        actual = {p["period"]: values(p["metrics"], EXPECTED[key][p["period"]]) for p in periods[granularity]}
        assert actual == EXPECTED[key]


def test_products(golden_bytes):
    actual = [
        {"product": p["product"], **values(p["metrics"], [k for k in e if k != "product"])}
        for p, e in zip(build(golden_bytes)["products"], EXPECTED["products_ranked"])
    ]
    assert actual == EXPECTED["products_ranked"]


def test_discount_impact(golden_bytes):
    impact = build(golden_bytes)["discount_impact"]
    assert values(impact["metrics"], EXPECTED["discount_impact"]) == EXPECTED["discount_impact"]
    assert impact["discounted_lines"]["metrics"]["gross_margin_pct"].value == EXPECTED["discounted_margin_pct"]
    assert impact["full_price_lines"]["metrics"]["gross_margin_pct"].value == EXPECTED["full_price_margin_pct"]
    bands = {
        b["band"]: [b["row_count"], b["metrics"]["net_revenue"].value, b["metrics"]["total_discounts"].value]
        for b in impact["bands"]
    }
    assert bands == EXPECTED["bands"]


def test_deterministic_with_provenance(golden_bytes):
    first, second = build(golden_bytes), build(golden_bytes)
    assert first == second
    provenance = first["provenance"]
    assert len(provenance["source_sha256"]) == 64
    assert provenance["calculation_version"]
    assert all(m.formula_id in provenance["formulas"] for m in first["summary"].values())
