"""Financial domain models (FIN-001)."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from enum import Enum
from typing import Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field

# Bump whenever a formula or a data-cleaning rule changes.
CALCULATION_VERSION = "1.1.0"


class CalculationError(ValueError):
    """The data or configuration cannot produce a trustworthy report."""


class Field_(str, Enum):
    DATE = "date"
    PRODUCT = "product"
    CUSTOMER = "customer"
    QUANTITY = "quantity"
    UNIT_PRICE = "unit_price"
    GROSS_REVENUE = "gross_revenue"
    DISCOUNT = "discount"
    NET_REVENUE = "net_revenue"
    COGS = "cogs"
    UNIT_COST = "unit_cost"
    VARIABLE_COST = "variable_cost"
    CURRENCY = "currency"


class ReportConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    currency: Optional[str] = Field(None, description="ISO 4217 code, e.g. USD")
    column_mapping: Dict[Field_, str] = Field(
        default_factory=dict, description="Financial field -> source column name"
    )
    date_format: Optional[str] = Field(
        None, description="strptime format, e.g. %d/%m/%Y. Default is ISO 8601."
    )


@dataclass(frozen=True)
class SalesLine:
    """One validated source row. None means unknown, never zero."""

    row: int
    day: Optional[date]
    product: Optional[str]
    quantity: Optional[Decimal]
    gross_revenue: Optional[Decimal]
    discount: Optional[Decimal]
    net_revenue: Decimal
    cogs: Optional[Decimal]
    variable_cost: Optional[Decimal]
    discount_assumed: bool = False
    customer: Optional[str] = None


class Severity(str, Enum):
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"


class DataWarning(BaseModel):
    code: str
    severity: Severity
    message: str
    field: Optional[str] = None
    row_count: int = 0
    sample_rows: List[int] = Field(default_factory=list)


class MetricStatus(str, Enum):
    OK = "ok"
    ASSUMED = "assumed"
    PARTIAL = "partial"
    UNAVAILABLE = "unavailable"


class Metric(BaseModel):
    """A value plus the facts needed to trace it (FIN-012)."""

    value: Optional[str]
    unit: str
    status: MetricStatus
    formula_id: str
    rows_used: int
    rows_total: int
    note: Optional[str] = None
