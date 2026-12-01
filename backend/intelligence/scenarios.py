"""Scenario simulation, constraints and margin optimisation (PRC-005 to PRC-007)."""

from typing import List, Optional

from intelligence.models import Elasticity, PriceConstraints, ProductBaseline
from intelligence.series import money

GRID_STEP_PCT = 0.25
_EPSILON = 1e-9


def _outcome(base: ProductBaseline, price: float, units: float) -> dict:
    cost = base.unit_cost
    return {
        "monthly_units": round(units, 4),
        "monthly_revenue": money(price * units),
        "monthly_profit": None if cost is None else money((price - cost) * units),
    }


def _units(base: ProductBaseline, price: float, elasticity: float) -> float:
    return base.monthly_units * (price / base.price) ** elasticity


def violations(base: ProductBaseline, price: float, constraints: PriceConstraints,
               elasticity: Optional[float]) -> List[str]:
    found = []
    change = 100 * (price / base.price - 1)
    if change > constraints.max_increase_pct + _EPSILON:
        found.append("max_increase_pct")
    if -change > constraints.max_decrease_pct + _EPSILON:
        found.append("max_decrease_pct")
    if constraints.min_price is not None and price < float(constraints.min_price) - _EPSILON:
        found.append("min_price")
    if constraints.max_price is not None and price > float(constraints.max_price) + _EPSILON:
        found.append("max_price")
    if constraints.min_margin_pct is not None:
        # An unknown cost cannot satisfy a margin floor.
        if base.unit_cost is None or 100 * (price - base.unit_cost) / price < constraints.min_margin_pct - _EPSILON:
            found.append("min_margin_pct")
    if constraints.max_volume_loss_pct is not None:
        if elasticity is None:
            found.append("max_volume_loss_pct")
        elif 100 * (1 - _units(base, price, elasticity) / base.monthly_units) > constraints.max_volume_loss_pct + _EPSILON:
            found.append("max_volume_loss_pct")
    if constraints.max_competitor_premium_pct is not None:
        if base.competitor_price is None or \
                100 * (price / base.competitor_price - 1) > constraints.max_competitor_premium_pct + _EPSILON:
            found.append("max_competitor_premium_pct")
    extra = constraints.max_extrapolation_pct / 100
    # Holding or moving back toward the observed range is never extrapolation.
    low = min(base.observed_min_price * (1 - extra), base.price)
    high = max(base.observed_max_price * (1 + extra), base.price)
    if not low - _EPSILON <= price <= high + _EPSILON:
        found.append("max_extrapolation_pct")
    return found


def _choose(estimate: Elasticity, assumed: Optional[float]):
    """Return (central, bounds, source). Only an established or user-stated value is used."""
    if assumed is not None:
        return assumed, [assumed], "user_assumption"
    if estimate.status == "estimated":
        return (estimate.elasticity,
                [estimate.ci95_low, estimate.elasticity, estimate.ci95_high],
                "historical_correlation")
    return None, [], "unavailable"


def simulate(base: ProductBaseline, change_pct: float, estimate: Elasticity,
             assumed: Optional[float] = None,
             constraints: Optional[PriceConstraints] = None) -> dict:
    price = base.price * (1 + change_pct / 100)
    central, bounds, source = _choose(estimate, assumed)
    result = {
        "product": base.product,
        "baseline_months": base.months,
        "current_price": money(base.price),
        "new_price": money(price),
        "price_change_pct": change_pct,
        "elasticity_source": source,
        "elasticity_used": central,
        "baseline": _outcome(base, base.price, base.monthly_units),
        "scenario": None,
        "range": None,
        "break_even_volume_change_pct": None,
        "constraint_violations": violations(base, price, constraints, central) if constraints else [],
        "assumptions": [
            "Constant elasticity demand: units scale with (new price / current price) ^ elasticity.",
            "Unit cost, competitors, seasonality and product mix stay unchanged.",
        ],
    }
    if base.unit_cost is not None and price > base.unit_cost and base.price > base.unit_cost:
        result["break_even_volume_change_pct"] = round(
            100 * ((base.price - base.unit_cost) / (price - base.unit_cost) - 1), 2)
    if central is None:
        result["note"] = (f"No volume forecast: {estimate.reason} "
                          "Provide assumed_elasticity to explore a what-if.")
        return result
    if source == "historical_correlation":
        result["assumptions"].append(estimate.interpretation)
    else:
        result["assumptions"].append(f"Elasticity {assumed} is an assumption supplied by the user.")
    result["scenario"] = _outcome(base, price, _units(base, price, central))
    outcomes = [_outcome(base, price, _units(base, price, e)) for e in bounds]
    result["range"] = {
        key: [min(o[key] for o in outcomes), max(o[key] for o in outcomes)]
        for key in outcomes[0] if outcomes[0][key] is not None
    }
    return result


def optimise(base: ProductBaseline, estimate: Elasticity, constraints: PriceConstraints,
             assumed: Optional[float] = None) -> dict:
    """Highest-profit feasible price on a fixed grid around the current price."""
    central, _, source = _choose(estimate, assumed)
    response = {"product": base.product, "current_price": money(base.price),
                "elasticity_source": source, "recommended": None}
    if central is None:
        return {**response, "status": "no_recommendation", "reason": estimate.reason}
    if base.unit_cost is None:
        return {**response, "status": "no_recommendation", "reason": "Unit cost is unknown."}

    first = int(-constraints.max_decrease_pct / GRID_STEP_PCT)
    last = int(constraints.max_increase_pct / GRID_STEP_PCT)
    feasible, blocked = [], set()
    for step in range(first, last + 1):
        change = step * GRID_STEP_PCT
        price = round(base.price * (1 + change / 100), 2) if step else base.price
        broken = violations(base, price, constraints, central)
        if broken or price <= 0:
            blocked.update(broken)
        else:
            profit = (price - base.unit_cost) * _units(base, price, central)
            feasible.append((profit, -abs(change), price))
    if not feasible:
        return {**response, "status": "infeasible",
                "reason": "No price satisfies every constraint.",
                "blocking_constraints": sorted(blocked)}

    _, _, price = max(feasible)
    scenario = simulate(base, 100 * (price / base.price - 1), estimate, assumed, constraints)
    scenario["price_change_pct"] = round(scenario["price_change_pct"], 4)
    prices = [f[2] for f in feasible]
    at_limit = price in (min(prices), max(prices))
    robust = scenario["range"]["monthly_profit"][0] >= scenario["baseline"]["monthly_profit"]
    return {
        **response,
        "status": "recommended",
        "objective": "maximise monthly profit (net revenue less cogs and variable cost)",
        "recommended": scenario,
        "at_constraint_limit": at_limit,
        "profit_gain_holds_across_interval": robust,
        "reason": ("The best price is at a limit; the constraints, not the demand estimate, set it."
                   if at_limit else "Best price lies inside the allowed range."),
    }
