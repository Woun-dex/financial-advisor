"""Map source columns to financial fields and validate every row."""

import re
from datetime import date, datetime
from decimal import Decimal
from typing import Dict, List, Optional, Tuple

import pandas as pd

from finance.models import CalculationError, DataWarning, Field_, ReportConfig, SalesLine, Severity
from finance.money import ZERO, minor_units, parse_decimal

# Exact matches only (after removing case, spaces and punctuation).
ALIASES: Dict[Field_, Tuple[str, ...]] = {
    Field_.DATE: ("date", "transactiondate", "orderdate", "salesdate", "invoicedate", "postingdate"),
    Field_.PRODUCT: ("product", "productname", "productid", "sku", "item"),
    Field_.CUSTOMER: ("customer", "customerid", "customername", "clientid"),
    Field_.QUANTITY: ("quantity", "qty", "units", "unitssold"),
    Field_.UNIT_PRICE: ("unitprice", "listprice"),
    Field_.GROSS_REVENUE: ("grossrevenue", "grosssales"),
    Field_.DISCOUNT: ("discount", "discountamount", "discounts"),
    Field_.NET_REVENUE: ("netrevenue", "netsales", "revenue", "sales"),
    Field_.COGS: ("cogs", "costofgoodssold", "costofgoods"),
    Field_.UNIT_COST: ("unitcost", "unitcogs"),
    Field_.VARIABLE_COST: ("variablecost", "variablecosts"),
    Field_.CURRENCY: ("currency", "currencycode"),
}

_SAMPLE_SIZE = 20


class WarningLog:
    def __init__(self) -> None:
        self._items: Dict[Tuple[str, Optional[str]], DataWarning] = {}

    def add(self, code: str, severity: Severity, message: str,
            row: Optional[int] = None, field: Optional[Field_] = None) -> None:
        name = field.value if field else None
        item = self._items.get((code, name))
        if item is None:
            item = DataWarning(code=code, severity=severity, message=message, field=name)
            self._items[(code, name)] = item
        if row is not None:
            item.row_count += 1
            if len(item.sample_rows) < _SAMPLE_SIZE:
                item.sample_rows.append(row)

    def extend(self, warnings: List[DataWarning]) -> None:
        for warning in warnings:
            self._items[(warning.code, warning.field)] = warning

    def all(self) -> List[DataWarning]:
        order = {Severity.ERROR: 0, Severity.WARNING: 1, Severity.INFO: 2}
        return sorted(self._items.values(), key=lambda w: (order[w.severity], w.code, w.field or ""))


def _normalise_name(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.lower())


def resolve_columns(columns: List[str], overrides: Dict[Field_, str]) -> Dict[Field_, str]:
    mapping: Dict[Field_, str] = {}
    for field, source in overrides.items():
        if source not in columns:
            raise CalculationError(f"Mapped column '{source}' for '{field.value}' is not in the file.")
        mapping[field] = source
    if len(set(mapping.values())) != len(mapping):
        raise CalculationError("A source column cannot be mapped to more than one field.")

    for field, aliases in ALIASES.items():
        if field in mapping:
            continue
        matches = [c for c in columns if c not in overrides.values() and _normalise_name(c) in aliases]
        if len(matches) > 1:
            raise CalculationError(
                f"Several columns could be '{field.value}': {', '.join(matches)}. "
                "Choose one with column_mapping."
            )
        if matches:
            mapping[field] = matches[0]

    has_revenue = (
        Field_.GROSS_REVENUE in mapping
        or Field_.NET_REVENUE in mapping
        or {Field_.QUANTITY, Field_.UNIT_PRICE} <= mapping.keys()
    )
    if not has_revenue:
        raise CalculationError(
            "No revenue source found. Provide net_revenue, gross_revenue, or both quantity "
            f"and unit_price via column_mapping. Columns in file: {', '.join(columns)}"
        )
    return mapping


def resolve_currency(frame: pd.DataFrame, mapping: Dict[Field_, str], requested: Optional[str]) -> str:
    requested = requested.strip().upper() if requested else None
    column = mapping.get(Field_.CURRENCY)
    found = sorted({v.upper() for v in frame[column] if v}) if column else []
    if len(found) > 1:
        raise CalculationError(
            f"Mixed currencies ({', '.join(found)}) cannot be summed. No FX conversion is applied."
        )
    if found and requested and found[0] != requested:
        raise CalculationError(f"Requested currency {requested} but the file contains {found[0]}.")
    currency = requested or (found[0] if found else None)
    if currency is None:
        raise CalculationError("Currency is unknown. Set 'currency' or provide a currency column.")
    if minor_units(currency) is None:
        raise CalculationError(f"Unsupported currency code: {currency}")
    return currency


def _parse_day(text: str, date_format: Optional[str]) -> Optional[date]:
    if date_format:
        try:
            return datetime.strptime(text, date_format).date()
        except ValueError:
            pass  # real Excel date cells arrive as ISO text
    try:
        return datetime.fromisoformat(text).date()
    except ValueError:
        return None


def normalise(frame: pd.DataFrame, mapping: Dict[Field_, str], currency: str,
              date_format: Optional[str], log: WarningLog) -> List[SalesLine]:
    # Source files may round line totals, so allow one minor unit of difference.
    tolerance = Decimal(1).scaleb(-minor_units(currency))
    lines: List[SalesLine] = []

    for row, record in zip(frame.index, frame.to_dict(orient="records")):
        invalid: set = set()

        def text(field: Field_) -> str:
            return record[mapping[field]] if field in mapping else ""

        def number(field: Field_) -> Optional[Decimal]:
            raw = text(field)
            if not raw:
                return None
            value = parse_decimal(raw)
            if value is None:
                invalid.add(field)
                log.add("INVALID_NUMBER", Severity.ERROR,
                        f"Unreadable number in '{mapping[field]}'.", row, field)
            return value

        def exclude(code: str, message: str) -> None:
            log.add(code, Severity.ERROR, f"{message} Row excluded from all metrics.", row)

        if Field_.CURRENCY in mapping and not text(Field_.CURRENCY):
            exclude("MISSING_CURRENCY", "Currency is blank.")
            continue

        quantity = number(Field_.QUANTITY)
        price = number(Field_.UNIT_PRICE)
        gross = number(Field_.GROSS_REVENUE)
        discount = number(Field_.DISCOUNT)
        net = number(Field_.NET_REVENUE)

        revenue_fields = {Field_.UNIT_PRICE, Field_.GROSS_REVENUE, Field_.DISCOUNT, Field_.NET_REVENUE}
        if invalid & revenue_fields:
            exclude("INVALID_REVENUE_INPUT", "A revenue input is unreadable.")
            continue

        if quantity is not None and price is not None:
            computed = quantity * price
            if gross is None:
                gross = computed
            elif abs(gross - computed) > tolerance:
                exclude("GROSS_REVENUE_MISMATCH", "Gross revenue differs from quantity x unit price.")
                continue

        assumed = False
        if net is None:
            if gross is None:
                exclude("MISSING_REVENUE", "Revenue cannot be determined.")
                continue
            if discount is None:
                discount, assumed = ZERO, True
                log.add("DISCOUNT_ASSUMED_ZERO", Severity.WARNING,
                        "No discount value; net revenue assumed equal to gross revenue.",
                        row, Field_.DISCOUNT)
            net = gross - discount
        elif gross is None:
            gross = None if discount is None else net + discount
        elif discount is None:
            discount = gross - net
        elif abs(gross - discount - net) > tolerance:
            exclude("REVENUE_MISMATCH", "Gross revenue minus discount differs from net revenue.")
            continue

        if discount is not None:
            base = gross if gross is not None else net + discount
            if not (min(ZERO, base) - tolerance <= discount <= max(ZERO, base) + tolerance):
                exclude("INVALID_DISCOUNT", "Discount has the wrong sign or exceeds gross revenue.")
                continue

        if net < 0:
            log.add("NEGATIVE_REVENUE", Severity.INFO,
                    "Negative revenue is included as a return or credit.", row)

        def cost(field: Field_, value: Optional[Decimal]) -> Optional[Decimal]:
            if value is not None and value < 0 <= net:
                log.add("NEGATIVE_COST", Severity.ERROR,
                        "Negative cost on a non-negative sale was ignored.", row, field)
                return None
            return value

        cogs = number(Field_.COGS)
        unit_cost = number(Field_.UNIT_COST)
        if quantity is not None and unit_cost is not None and Field_.COGS not in invalid:
            computed = quantity * unit_cost
            if cogs is None:
                cogs = computed
            elif abs(cogs - computed) > tolerance:
                log.add("COGS_MISMATCH", Severity.ERROR,
                        "COGS differs from quantity x unit cost; COGS treated as unknown.",
                        row, Field_.COGS)
                cogs = None
        cogs = cost(Field_.COGS, cogs)
        if cogs is None and (Field_.COGS in mapping or Field_.UNIT_COST in mapping):
            log.add("MISSING_COGS", Severity.WARNING,
                    "COGS unknown; row left out of cost and margin metrics.", row, Field_.COGS)

        variable = cost(Field_.VARIABLE_COST, number(Field_.VARIABLE_COST))
        if variable is None and Field_.VARIABLE_COST in mapping:
            log.add("MISSING_VARIABLE_COST", Severity.WARNING,
                    "Variable cost unknown; row left out of contribution margin.",
                    row, Field_.VARIABLE_COST)

        if quantity is None and Field_.QUANTITY in mapping:
            log.add("MISSING_QUANTITY", Severity.WARNING,
                    "Quantity unknown; row left out of units sold.", row, Field_.QUANTITY)

        day = None
        if Field_.DATE in mapping:
            day = _parse_day(text(Field_.DATE), date_format)
            if day is None:
                log.add("INVALID_DATE", Severity.WARNING,
                        "Missing or unreadable date; row left out of period metrics.",
                        row, Field_.DATE)

        product = text(Field_.PRODUCT) or None
        if product is None and Field_.PRODUCT in mapping:
            log.add("MISSING_PRODUCT", Severity.WARNING,
                    "Blank product; row grouped as unassigned.", row, Field_.PRODUCT)

        lines.append(SalesLine(row, day, product, quantity, gross, discount, net,
                               cogs, variable, assumed, text(Field_.CUSTOMER) or None))

    duplicated = frame.duplicated()
    for row in frame.index[duplicated]:
        log.add("POSSIBLE_DUPLICATE", Severity.WARNING,
                "Row is identical to an earlier row. It is still included.", int(row))
    return lines
