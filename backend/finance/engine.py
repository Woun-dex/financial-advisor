"""Assemble a financial performance report with provenance (FIN-012)."""

import hashlib
import json
from decimal import localcontext

from finance.calculations import Calculator, PERIODS_PER_YEAR, by_period, by_product, discount_impact
from finance.formulas import FORMULAS
from finance.ingest import read_table
from finance.models import CALCULATION_VERSION, CalculationError, Field_, ReportConfig, Severity
from finance.money import PRECISION
from finance.normalize import WarningLog, normalise, resolve_columns, resolve_currency


def config_sha256(config: ReportConfig) -> str:
    canonical = json.dumps(config.model_dump(mode="json"), sort_keys=True)
    return hashlib.sha256(canonical.encode()).hexdigest()


def build_report(content: bytes, file_name: str, config: ReportConfig) -> dict:
    """Same bytes, config and calculation version always give the same report."""
    with localcontext() as context:
        context.prec = PRECISION
        return _build(content, file_name, config)


def _build(content: bytes, file_name: str, config: ReportConfig) -> dict:
    frame, read_warnings = read_table(content, file_name)
    if frame.empty:
        raise CalculationError("The file contains no data rows.")

    mapping = resolve_columns(list(frame.columns), config.column_mapping)
    currency = resolve_currency(frame, mapping, config.currency)

    log = WarningLog()
    log.extend(read_warnings)
    lines = normalise(frame, mapping, currency, config.date_format, log)
    if not lines:
        details = "; ".join(f"{w.code} ({w.row_count} rows)" for w in log.all())
        raise CalculationError(f"No valid rows to calculate from. {details}")

    for field, needed_for in (
        (Field_.DATE, "period aggregation and growth"),
        (Field_.PRODUCT, "product profitability"),
        (Field_.VARIABLE_COST, "contribution margin"),
    ):
        if field not in mapping:
            log.add("MISSING_COLUMN", Severity.WARNING,
                    f"No '{field.value}' column; {needed_for} is unavailable.", field=field)
    if Field_.COGS not in mapping and not {Field_.UNIT_COST, Field_.QUANTITY} <= mapping.keys():
        log.add("MISSING_COLUMN", Severity.WARNING,
                "No COGS source; profit and margin metrics are unavailable.", field=Field_.COGS)

    excluded = len(frame) - len(lines)
    calc = Calculator(currency, excluded)

    return {
        "currency": currency,
        "summary": calc.summarise(lines),
        "periods": {g: by_period(calc, lines, g) for g in PERIODS_PER_YEAR},
        "products": by_product(calc, lines) if Field_.PRODUCT in mapping else [],
        "discount_impact": discount_impact(calc, lines),
        "warnings": log.all(),
        "provenance": {
            "calculation_version": CALCULATION_VERSION,
            "source_file": file_name,
            "source_sha256": hashlib.sha256(content).hexdigest(),
            "config_sha256": config_sha256(config),
            "column_mapping": {f.value: c for f, c in sorted(mapping.items(), key=lambda i: i[0].value)},
            "date_format": config.date_format or "ISO 8601",
            "rounding": "ROUND_HALF_UP on final values only; money to currency minor units, percentages to 4 places",
            "rows": {"read": len(frame), "used": len(lines), "excluded": excluded},
            "formulas": {name: text for name, (_, text) in FORMULAS.items()},
        },
    }
