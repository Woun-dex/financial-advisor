import calendar

import pytest

from finance import CalculationError
from intelligence import opportunities, pricing, revenue, scenarios
from intelligence.linking import SourceFile, load_business
from intelligence.models import PriceConstraints, SalesConfig

PRICES = [10, 11, 12, 10.5, 11.5, 9.5, 10, 12.5, 11, 9, 10.5, 12]


def month(i):
    year, m = 2025 + i // 12, i % 12 + 1
    return f"{year}-{m:02d}-{calendar.monthrange(year, m)[1]}"


def source(text, name="f.csv"):
    return SourceFile(text.encode(), name)


def business(sales, **related):
    return load_business(source(sales), SalesConfig(currency="USD"),
                         {k: source(v) for k, v in related.items()})


def elastic_sales(elasticity=-2.0, unit_cost=6, prices=PRICES):
    rows = ["date,product,customer,quantity,net_revenue,cogs"]
    for i, price in enumerate(prices):
        units = round(100000 * price ** elasticity, 6)
        rows.append(f"{month(i)},A,C1,{units},{units * price:.6f},{units * unit_cost:.6f}")
    return "\n".join(rows)


def flat_sales(values):
    return "date,revenue\n" + "".join(f"{month(i)},{v}\n" for i, v in enumerate(values))


def parts(data):
    base = pricing.baseline(data, "A")
    return base, pricing.estimate_elasticity("A", pricing.priced_lines(data)["A"], data.as_of)


def test_linking_applies_dated_costs_and_reports_mismatches():
    data = business(
        "date,product,customer,quantity,net_revenue\n"
        "2025-01-10,A,C1,2,20\n2025-03-10,A,C2,2,20\n2024-01-01,A,C1,1,10\n2025-03-11,B,C1,1,5\n",
        costs="product,unit_cost,effective_date,expense_category,amount\n"
              "A,3,2025-01-01,,\nA,4,2025-03-01,,\n,,,rent,100\n",
        customers="customer_id,segment\nC1,SMB\n",
        products="product_id,category,price\nA,Tools,11\n",
    )
    assert [l.cogs for l in data.lines] == [6, 8, None, None]
    assert data.operating_expenses == {"rent": 100}
    codes = {w.code: w.sample_rows for w in data.warnings}
    assert codes["NO_APPLICABLE_COST"] == [4, 5]
    assert codes["CUSTOMER_NOT_IN_CUSTOMERS"] == [3]
    assert codes["PRODUCT_NOT_IN_PRODUCTS"] == [5]
    assert set(data.sources) == {"sales", "costs", "customers", "products"}


def test_conflicting_linked_records_are_rejected():
    with pytest.raises(CalculationError, match="conflicting"):
        business("revenue,customer\n1,C1\n", customers="customer,segment\nC1,a\nC1,b\n")


def test_distribution_and_price_changes():
    data = business(elastic_sales(), competitors="product,competitor_price\nA,10\nA,12\n")
    row = pricing.distribution(data)[0]
    assert (row["min"], row["max"], row["competitor_median_price"]) == (9.0, 12.5, 11.0)
    changes = pricing.price_changes(data)[0]["changes"]
    assert changes[0]["price_change_pct"] == 10.0
    assert changes[0]["units_change_pct"] == pytest.approx(-17.36, abs=0.01)


def test_recovers_known_elasticity():
    _, estimate = parts(business(elastic_sales(-2.0)))
    assert estimate.status == "estimated"
    assert estimate.elasticity == pytest.approx(-2.0, abs=1e-3)
    assert estimate.confidence == "medium"
    assert "not proof" in estimate.interpretation


@pytest.mark.parametrize("sales,status", [
    (elastic_sales(prices=PRICES[:5]), "insufficient_evidence"),
    (elastic_sales(prices=[10] * 12), "insufficient_evidence"),
    (elastic_sales(elasticity=1.5), "inconclusive"),
])
def test_weak_evidence_gives_no_volume_forecast(sales, status):
    base, estimate = parts(business(sales))
    assert estimate.status == status
    assert scenarios.simulate(base, 5, estimate)["scenario"] is None
    assert scenarios.optimise(base, estimate, PriceConstraints())["status"] == "no_recommendation"


def test_simulation_is_reproducible_and_matches_formula():
    base, estimate = parts(business(elastic_sales()))
    first = scenarios.simulate(base, 5, estimate, assumed=-2)
    assert first == scenarios.simulate(base, 5, estimate, assumed=-2)
    assert first["scenario"]["monthly_units"] == pytest.approx(base.monthly_units / 1.05 ** 2, abs=1e-3)
    assert first["elasticity_source"] == "user_assumption"


def test_optimiser_finds_analytic_optimum():
    # With elasticity -2 and unit cost 6 the profit-maximising price is 12.
    base, estimate = parts(business(elastic_sales()))
    wide = PriceConstraints(max_increase_pct=50, max_decrease_pct=50)
    result = scenarios.optimise(base, estimate, wide)
    assert result["recommended"]["new_price"] == pytest.approx(12, abs=0.05)
    assert result["at_constraint_limit"] is False


@pytest.mark.parametrize("limits", [
    {"max_increase_pct": 2}, {"max_price": "11"}, {"min_margin_pct": 40},
    {"max_volume_loss_pct": 3}, {"max_competitor_premium_pct": 0},
])
def test_optimiser_respects_constraints(limits):
    data = business(elastic_sales(), competitors="product,price\nA,11\n")
    base, estimate = parts(data)
    constraints = PriceConstraints(**{"max_increase_pct": 50, "max_decrease_pct": 50, **limits})
    result = scenarios.optimise(base, estimate, constraints)
    assert result["status"] == "recommended"
    assert result["recommended"]["constraint_violations"] == []
    price = result["recommended"]["new_price"]
    assert scenarios.violations(base, price, constraints, estimate.elasticity) == []


def test_infeasible_constraints():
    base, estimate = parts(business(elastic_sales()))
    result = scenarios.optimise(base, estimate, PriceConstraints(min_price="100"))
    assert result["status"] == "infeasible"
    assert "min_price" in result["blocking_constraints"]


def test_customers_and_segments():
    data = business(
        "date,customer,revenue\n2025-01-01,big,800\n2025-06-30,mid,150\n2025-06-30,small,50\n",
        customers="customer,segment\nbig,Enterprise\nmid,SMB\nsmall,SMB\n",
    )
    result = revenue.customers(data)
    assert [(r["customer"], r["value_tier"], r["activity"]) for r in result["customers"]] == [
        ("big", "A", "lapsed"), ("mid", "B", "active"), ("small", "C", "active")]
    groups = revenue.segments(data, result["customers"])["by_business_segment"]
    assert [(g["segment"], g["net_revenue"]) for g in groups] == [("Enterprise", 800), ("SMB", 200)]
    win_back = [o for o in opportunities.identify(data, PriceConstraints()) if o.type == "customer_win_back"]
    assert win_back[0].subject == "big" and win_back[0].annual_impact_mid == 80


def test_forecast_backtests_and_picks_linear():
    data = business(flat_sales([100 + 10 * i for i in range(12)]))
    result = revenue.forecast(data, 3)
    assert result["model"] == "linear_trend"
    assert [p["forecast"] for p in result["points"]] == [220, 230, 240]
    assert result["backtest"]["linear_trend"]["mae"] == 0
    assert result["backtest"]["naive"]["folds"] >= 3


def test_seasonality_and_seasonal_model():
    data = business(flat_sales([100 if i % 12 != 11 else 300 for i in range(36)]))
    assert revenue.forecast(data, 12)["model"] == "seasonal_naive"
    assert revenue.trend(data)["seasonality"]["index_by_calendar_month"]["12"] > 2


def test_forecast_refuses_gaps_and_short_history():
    assert revenue.forecast(business(flat_sales([1] * 5)))["status"] == "unavailable"
    gap = business("date,revenue\n2025-01-31,1\n2025-09-30,1\n")
    assert "no data" in revenue.forecast(gap)["reason"]


def test_incomplete_last_month_excluded():
    data = business(flat_sales([100] * 7) + "2025-08-02,5\n")
    assert revenue.forecast(data)["excluded_incomplete_month"] == "2025-08"
    assert revenue.forecast(data)["points"][0]["forecast"] == 100


def test_opportunities_are_complete_and_ranked():
    found = opportunities.identify(business(elastic_sales()), PriceConstraints())
    assert found[0].type == "price_change"
    assert [o.rank for o in found] == list(range(1, len(found) + 1))
    assert [o.score for o in found] == sorted((o.score for o in found), reverse=True)
    for item in found:
        assert item.assumptions and item.confidence in ("low", "medium")
        assert item.annual_impact_low <= item.annual_impact_mid <= item.annual_impact_high


def test_incomplete_month_does_not_affect_pricing():
    full = business(elastic_sales())
    partial = business(elastic_sales() + "\n2026-01-02,A,C1,1,10,6")
    assert parts(partial) == parts(full)
