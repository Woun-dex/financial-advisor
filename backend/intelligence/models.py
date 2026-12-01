"""Pricing and revenue domain models (PRC-001)."""

from decimal import Decimal
from typing import Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator

from finance.models import Field_


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class FileConfig(Strict):
    column_mapping: Dict[str, str] = Field(default_factory=dict)
    date_format: Optional[str] = None


class SalesConfig(Strict):
    currency: Optional[str] = None
    column_mapping: Dict[Field_, str] = Field(default_factory=dict)
    date_format: Optional[str] = None


class PriceConstraints(Strict):
    """PRC-006. Percentages are relative to the current price."""

    min_price: Optional[Decimal] = Field(None, gt=0)
    max_price: Optional[Decimal] = Field(None, gt=0)
    max_increase_pct: float = Field(10, ge=0, le=100)
    max_decrease_pct: float = Field(10, ge=0, lt=100)
    min_margin_pct: Optional[float] = Field(None, lt=100)
    max_volume_loss_pct: Optional[float] = Field(None, ge=0, le=100)
    max_competitor_premium_pct: Optional[float] = Field(None, ge=-100)
    # How far outside historically observed prices a recommendation may go.
    max_extrapolation_pct: float = Field(10, ge=0, le=100)

    @model_validator(mode="after")
    def ordered(self):
        if self.min_price and self.max_price and self.min_price > self.max_price:
            raise ValueError("min_price cannot exceed max_price")
        return self


class ProductBaseline(BaseModel):
    """Recent monthly run rate that scenarios start from."""

    product: str
    months: List[str]
    price: float
    monthly_units: float
    unit_cost: Optional[float]
    observed_min_price: float
    observed_max_price: float
    competitor_price: Optional[float] = None


class Elasticity(BaseModel):
    product: str
    status: str  # estimated | inconclusive | insufficient_evidence
    reason: str
    observations: int
    elasticity: Optional[float] = None
    ci95_low: Optional[float] = None
    ci95_high: Optional[float] = None
    r_squared: Optional[float] = None
    confidence: str = "none"  # none | low | medium; never high for observational data
    interpretation: str = (
        "Historical correlation between price and quantity. It is not proof that price "
        "changes caused volume changes."
    )


class Opportunity(BaseModel):
    type: str
    subject: str
    action: str
    annual_impact_low: float
    annual_impact_mid: float
    annual_impact_high: float
    impact_measure: str
    confidence: str
    confidence_reason: str
    effort: str
    assumptions: List[str]
    evidence: Dict[str, object]
    score: float = 0
    rank: int = 0
