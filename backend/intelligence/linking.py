"""Join sales with products, costs, customers and competitor files."""

import hashlib
from bisect import bisect_right
from dataclasses import dataclass, field, replace
from datetime import date
from decimal import Decimal
from typing import Dict, List, Optional, Tuple

from finance.ingest import read_table
from finance.models import CalculationError, DataWarning, ReportConfig, SalesLine, Severity
from finance.money import parse_decimal
from finance.normalize import (WarningLog, _normalise_name, _parse_day, normalise,
                               resolve_columns, resolve_currency)
from intelligence.models import FileConfig, SalesConfig

# kind -> field -> (accepted column names, required)
SCHEMAS = {
    "products": {
        "product": (("product", "productid", "sku", "productname", "item"), True),
        "category": (("category", "productcategory"), False),
        "list_price": (("listprice", "price", "unitprice"), False),
    },
    "costs": {
        "product": (("product", "productid", "sku", "productname", "item"), False),
        "unit_cost": (("unitcost", "unitcogs"), False),
        "effective_date": (("effectivedate", "validfrom", "date"), False),
        "expense_category": (("expensecategory", "expense", "category"), False),
        "amount": (("amount", "expenseamount"), False),
    },
    "customers": {
        "customer": (("customer", "customerid", "customername", "clientid"), True),
        "segment": (("segment", "customersegment"), True),
        "acquisition_date": (("acquisitiondate", "signupdate"), False),
    },
    "competitors": {
        "product": (("product", "productid", "sku", "productname", "item"), True),
        "price": (("competitorprice", "price"), True),
        "competitor": (("competitor", "competitorname"), False),
        "observed_date": (("date", "observeddate", "observationdate"), False),
    },
}


@dataclass
class SourceFile:
    content: bytes
    name: str
    config: FileConfig = field(default_factory=FileConfig)


@dataclass
class Business:
    currency: str
    lines: List[SalesLine]
    as_of: Optional[date]
    warnings: List[DataWarning]
    sources: Dict[str, str]
    excluded_rows: int
    categories: Dict[str, str] = field(default_factory=dict)
    list_prices: Dict[str, Decimal] = field(default_factory=dict)
    segments: Dict[str, str] = field(default_factory=dict)
    competitor_prices: Dict[str, List[Decimal]] = field(default_factory=dict)
    operating_expenses: Dict[str, Decimal] = field(default_factory=dict)


def _rows(kind: str, source: SourceFile, log: WarningLog):
    frame, warnings = read_table(source.content, source.name)
    for warning in warnings:
        log.add(f"{kind.upper()}_{warning.code}", warning.severity, warning.message)
    schema = SCHEMAS[kind]
    unknown = set(source.config.column_mapping) - set(schema)
    if unknown:
        raise CalculationError(f"Unknown {kind} fields: {', '.join(sorted(unknown))}")

    mapping: Dict[str, str] = {}
    for name, (aliases, required) in schema.items():
        chosen = source.config.column_mapping.get(name)
        if chosen is not None:
            if chosen not in frame.columns:
                raise CalculationError(f"{kind}: column '{chosen}' is not in the file.")
        else:
            matches = [c for c in frame.columns
                       if _normalise_name(c) in aliases
                       and c not in source.config.column_mapping.values()]
            if len(matches) > 1:
                raise CalculationError(f"{kind}: several columns could be '{name}': {', '.join(matches)}.")
            chosen = matches[0] if matches else None
        if chosen:
            mapping[name] = chosen
        elif required:
            raise CalculationError(f"{kind}: no column found for '{name}'.")
    for row, record in zip(frame.index, frame.to_dict(orient="records")):
        yield int(row), {name: record[column] for name, column in mapping.items()}


def _invalid(log: WarningLog, kind: str, row: int, problem: str) -> None:
    log.add(f"{kind.upper()}_INVALID_ROW", Severity.WARNING,
            f"{kind}: {problem}; row ignored.", row)


def _unique(target: dict, key: str, value, kind: str) -> None:
    if key in target and target[key] != value:
        raise CalculationError(f"{kind}: conflicting values for '{key}'.")
    target[key] = value


def load_business(sales: SourceFile, config: SalesConfig,
                  related: Dict[str, SourceFile]) -> Business:
    log = WarningLog()
    sales_config = ReportConfig(**config.model_dump())
    frame, read_warnings = read_table(sales.content, sales.name)
    log.extend(read_warnings)
    mapping = resolve_columns(list(frame.columns), sales_config.column_mapping)
    currency = resolve_currency(frame, mapping, sales_config.currency)
    lines = normalise(frame, mapping, currency, sales_config.date_format, log)
    if not lines:
        raise CalculationError("The sales file has no valid rows.")

    sources = {"sales": hashlib.sha256(sales.content).hexdigest()}
    business = Business(currency, lines, None, [], sources, len(frame) - len(lines))
    costs: Dict[str, Dict[date, Decimal]] = {}

    for kind, source in related.items():
        sources[kind] = hashlib.sha256(source.content).hexdigest()
        for row, record in _rows(kind, source, log):
            product = record.get("product", "")
            if kind == "products":
                if not product:
                    _invalid(log, kind, row, "blank product")
                    continue
                if record.get("category"):
                    _unique(business.categories, product, record["category"], kind)
                if record.get("list_price"):
                    price = parse_decimal(record["list_price"])
                    if price is None or price <= 0:
                        _invalid(log, kind, row, "invalid list price")
                    else:
                        _unique(business.list_prices, product, price, kind)
            elif kind == "customers":
                if not record["customer"] or not record["segment"]:
                    _invalid(log, kind, row, "blank customer or segment")
                    continue
                _unique(business.segments, record["customer"], record["segment"], kind)
            elif kind == "competitors":
                price = parse_decimal(record["price"])
                if not product or price is None or price <= 0:
                    _invalid(log, kind, row, "missing product or invalid price")
                    continue
                business.competitor_prices.setdefault(product, []).append(price)
            elif product:  # unit cost row
                cost = parse_decimal(record.get("unit_cost", ""))
                raw_date = record.get("effective_date", "")
                day = _parse_day(raw_date, source.config.date_format) if raw_date else date.min
                if cost is None or cost < 0 or day is None:
                    _invalid(log, kind, row, "invalid unit cost or effective date")
                    continue
                _unique(costs.setdefault(product, {}), day, cost, f"costs for {product}")
            else:  # operating expense row
                amount = parse_decimal(record.get("amount", ""))
                if amount is None:
                    _invalid(log, kind, row, "neither a product cost nor an expense amount")
                    continue
                name = record.get("expense_category") or "uncategorised"
                business.operating_expenses[name] = business.operating_expenses.get(name, 0) + amount

    if "costs" in related:
        business.lines = _apply_costs(business.lines, costs, log)
    if "products" in related:
        known = set(business.categories) | set(business.list_prices)
        _unmatched(log, business.lines, "product", known, "PRODUCT_NOT_IN_PRODUCTS")
    if "customers" in related:
        _unmatched(log, business.lines, "customer", set(business.segments), "CUSTOMER_NOT_IN_CUSTOMERS")

    days = [line.day for line in business.lines if line.day]
    business.as_of = max(days) if days else None
    business.warnings = log.all()
    return business


def _apply_costs(lines, costs, log: WarningLog) -> List[SalesLine]:
    """Fill missing COGS with the unit cost in force on the sale date."""
    history: Dict[str, Tuple[list, list]] = {
        p: (sorted(v), [v[d] for d in sorted(v)]) for p, v in costs.items()
    }
    result = []
    for line in lines:
        if line.cogs is None:
            cost = None
            if line.product in history and line.quantity is not None:
                days, values = history[line.product]
                if line.day is not None:
                    position = bisect_right(days, line.day)
                    cost = values[position - 1] if position else None
                elif days == [date.min]:
                    cost = values[0]
            if cost is None:
                log.add("NO_APPLICABLE_COST", Severity.WARNING,
                        "No unit cost applies to this sale; its margin is unknown.", line.row)
            else:
                line = replace(line, cogs=cost * line.quantity)
        result.append(line)
    return result


def _unmatched(log, lines, attribute: str, known: set, code: str) -> None:
    for line in lines:
        value = getattr(line, attribute)
        if value is not None and value not in known:
            log.add(code, Severity.WARNING,
                    f"Sales {attribute} has no matching record in the linked file.", line.row)
