"""FIN-011: formula behaviour and invalid or incomplete data."""

from datetime import datetime
from io import BytesIO
from pathlib import Path

import openpyxl
import pytest

from finance import CalculationError, ReportConfig, build_report
from finance.formulas import FORMULAS


def codes(report):
    return {w.code for w in report["warnings"]}


def metric(report, name):
    return report["summary"][name]


def test_decimal_sums_are_exact(report_from):
    report = report_from("revenue\n" + "0.10\n" * 3)
    assert metric(report, "net_revenue").value == "0.30"


@pytest.mark.parametrize("currency,expected", [("USD", "2.01"), ("JPY", "2"), ("KWD", "2.005")])
def test_rounding_follows_currency(report_from, currency, expected):
    report = report_from("revenue\n1.0025\n1.0025\n", currency=currency)
    assert metric(report, "net_revenue").value == expected


def test_rounds_only_final_value(report_from):
    report = report_from("revenue\n0.004\n0.004\n")
    assert metric(report, "net_revenue").value == "0.01"


def test_thousands_separator(report_from):
    assert metric(report_from('revenue\n"1,234.50"\n'), "net_revenue").value == "1234.50"


@pytest.mark.parametrize("bad", ['"1.234,50"', '"12,5"', "$10", "abc", "NaN", "inf", "1e5"])
def test_unreadable_revenue_excludes_row(report_from, bad):
    report = report_from(f"revenue\n100\n{bad}\n")
    assert metric(report, "net_revenue").value == "100.00"
    assert metric(report, "net_revenue").status == "partial"
    assert report["provenance"]["rows"] == {"read": 2, "used": 1, "excluded": 1}
    warning = next(w for w in report["warnings"] if w.code == "INVALID_REVENUE_INPUT")
    assert warning.sample_rows == [3]


def test_missing_cogs_uses_matching_rows_only(report_from):
    report = report_from("revenue,cogs\n100,40\n900,\n")
    assert metric(report, "net_revenue").value == "1000.00"
    assert metric(report, "gross_profit").value == "60.00"
    assert metric(report, "gross_margin_pct").value == "60.0000"
    assert metric(report, "gross_profit").status == "partial"
    assert metric(report, "gross_profit").rows_used == 1
    assert "MISSING_COGS" in codes(report)


def test_no_cost_columns_is_unavailable_not_zero(report_from):
    report = report_from("revenue\n100\n")
    for name in ("cogs", "gross_profit", "gross_margin_pct", "contribution_margin"):
        assert metric(report, name).value is None
        assert metric(report, name).status == "unavailable"
    assert "MISSING_COLUMN" in codes(report)


def test_unit_cost_and_unit_price(report_from):
    report = report_from("qty,unit_price,unit_cost\n3,10,4\n")
    assert metric(report, "gross_revenue").value == "30.00"
    assert metric(report, "cogs").value == "12.00"
    assert metric(report, "gross_profit").value == "18.00"
    assert metric(report, "net_revenue").status == "assumed"
    assert "DISCOUNT_ASSUMED_ZERO" in codes(report)


def test_assumed_discounts_do_not_feed_discount_analysis(report_from):
    impact = report_from("qty,unit_price\n1,10\n")["discount_impact"]
    assert impact["rows_with_known_discount"] == 0
    assert impact["metrics"]["discounted_line_share_pct"].value is None


def test_discount_derived_from_gross_and_net(report_from):
    report = report_from("gross_revenue,net_revenue\n100,80\n")
    assert metric(report, "total_discounts").value == "20.00"
    assert metric(report, "discount_rate_pct").value == "20.0000"


@pytest.mark.parametrize("csv,code", [
    ("gross_revenue,discount,net_revenue\n100,10,80\n", "REVENUE_MISMATCH"),
    ("quantity,unit_price,gross_revenue\n2,10,25\n", "GROSS_REVENUE_MISMATCH"),
    ("gross_revenue,discount\n100,150\n", "INVALID_DISCOUNT"),
    ("gross_revenue,discount\n100,-5\n", "INVALID_DISCOUNT"),
])
def test_inconsistent_rows_are_rejected(report_from, csv, code):
    with pytest.raises(CalculationError, match=code):
        report_from(csv)


@pytest.mark.parametrize("csv", ["quantity,cogs\n1,2\n", "revenue\n", "amount\n5\n"])
def test_unusable_files(report_from, csv):
    with pytest.raises(CalculationError):
        report_from(csv)


def test_explicit_mapping(report_from):
    report = report_from("amount\n5\n", column_mapping={"net_revenue": "amount"})
    assert metric(report, "net_revenue").value == "5.00"


def test_ambiguous_columns_require_mapping(report_from):
    with pytest.raises(CalculationError, match="Several columns"):
        report_from("revenue,net_sales\n1,2\n")


@pytest.mark.parametrize("csv,currency", [
    ("revenue,currency\n1,USD\n2,EUR\n", None),
    ("revenue,currency\n1,EUR\n", "USD"),
    ("revenue\n1\n", None),
    ("revenue\n1\n", "XXX"),
])
def test_currency_is_never_guessed_or_mixed(report_from, csv, currency):
    with pytest.raises(CalculationError):
        report_from(csv, currency=currency)


def test_blank_currency_excluded(report_from):
    report = report_from("revenue,currency\n1,eur\n2,\n", currency=None)
    assert report["currency"] == "EUR"
    assert metric(report, "net_revenue").value == "1.00"
    assert "MISSING_CURRENCY" in codes(report)


def test_returns_and_non_positive_denominator(report_from):
    report = report_from("revenue,cogs\n-100,-60\n")
    assert metric(report, "gross_profit").value == "-40.00"
    assert metric(report, "gross_margin_pct").value is None
    assert "NEGATIVE_REVENUE" in codes(report)


def test_negative_cost_on_sale_ignored(report_from):
    report = report_from("revenue,cogs\n100,-60\n")
    assert metric(report, "cogs").value is None
    assert "NEGATIVE_COST" in codes(report)


def test_gap_month_has_no_growth(report_from):
    months = report_from("date,revenue\n2025-01-01,10\n2025-03-01,20\n")["periods"]["month"]
    assert [m["period"] for m in months] == ["2025-01", "2025-02", "2025-03"]
    assert months[1]["metrics"]["net_revenue"].value is None
    assert months[2]["metrics"]["net_revenue_growth_pct"].value is None


def test_year_over_year_across_boundary(report_from):
    periods = report_from("date,revenue\n2024-12-31,100\n2025-01-01,150\n2025-12-01,125\n")["periods"]
    assert periods["month"][1]["metrics"]["net_revenue_growth_pct"].value == "50.0000"
    assert periods["month"][-1]["metrics"]["net_revenue_yoy_growth_pct"].value == "25.0000"
    assert periods["year"][1]["metrics"]["net_revenue_growth_pct"].value == "175.0000"


def test_invalid_date_makes_periods_partial(report_from):
    report = report_from("date,revenue\n2025-01-01,10\n01/02/2025,20\n")
    assert "INVALID_DATE" in codes(report)
    assert report["periods"]["month"][0]["metrics"]["net_revenue"].status == "partial"
    assert metric(report, "net_revenue").value == "30.00"


def test_custom_date_format(report_from):
    report = report_from("date,revenue\n01/02/2025,20\n", date_format="%d/%m/%Y")
    assert report["periods"]["month"][0]["period"] == "2025-02"


def test_duplicates_blank_lines_and_unassigned_product(report_from):
    report = report_from("product,revenue\nA,1\n\nA,1\n,3\n")
    warnings = {w.code: w.sample_rows for w in report["warnings"]}
    assert warnings["POSSIBLE_DUPLICATE"] == [4]
    assert warnings["MISSING_PRODUCT"] == [5]
    assert [p["product"] for p in report["products"]] == [None, "A"]


def test_extra_fields_rejected(report_from):
    with pytest.raises(CalculationError):
        report_from("revenue\n1,2\n")


def test_excel_matches_csv_precision():
    book = openpyxl.Workbook()
    for row in (["date", "revenue"], ["2025-01-01", 0.1], ["2025-01-02", 0.2]):
        book.active.append(row)
    book.create_sheet("notes")
    buffer = BytesIO()
    book.save(buffer)
    report = build_report(buffer.getvalue(), "data.xlsx", ReportConfig(currency="KWD"))
    assert metric(report, "net_revenue").value == "0.300"
    assert "EXTRA_SHEETS_IGNORED" in codes(report)


def test_large_amounts_keep_every_digit(report_from):
    report = report_from("revenue\n123456789012345678.01\n0.00000000000000000001\n")
    assert metric(report, "net_revenue").value == "123456789012345678.01"


def test_excel_dates_and_long_decimals():
    book = openpyxl.Workbook()
    book.active.append(["date", "revenue"])
    book.active.append([datetime(2025, 3, 4), 1 / 3])
    book.active.append([datetime(2025, 3, 5), 0.00001])
    buffer = BytesIO()
    book.save(buffer)
    config = ReportConfig(currency="USD", date_format="%d/%m/%Y")
    report = build_report(buffer.getvalue(), "data.xlsx", config)
    assert report["provenance"]["rows"]["excluded"] == 0
    assert report["periods"]["month"][0]["period"] == "2025-03"


def test_mistyped_year_is_rejected(report_from):
    with pytest.raises(CalculationError, match="100 years"):
        report_from("date,revenue\n0205-01-01,1\n2025-01-01,1\n")


def test_every_formula_is_documented():
    document = (Path(__file__).parents[2] / "docs" / "FINANCIAL_FORMULAS.md").read_text()
    for name in FORMULAS:
        assert f"`{name}`" in document
