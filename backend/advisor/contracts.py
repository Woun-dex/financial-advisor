"""Structured agent output contracts (AI-002). The model must return exactly these shapes."""

from enum import Enum
from typing import List

from pydantic import BaseModel, ConfigDict


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Finding(Contract):
    statement: str
    evidence_ids: List[str]


class Analysis(Contract):
    summary: str
    findings: List[Finding]
    limitations: List[str]


class Category(str, Enum):
    PRICE_CHANGE = "price_change"
    DISCOUNT_CHANGE = "discount_change"
    PRODUCT_CHANGE = "product_change"
    CUSTOMER_ACTION = "customer_action"
    INVESTIGATE = "investigate"


class Confidence(str, Enum):
    LOW = "low"
    MEDIUM = "medium"


class Recommendation(Contract):
    title: str
    category: Category
    action: str
    rationale: str
    evidence_ids: List[str]
    confidence: Confidence
    risks: List[str]


class Strategy(Contract):
    executive_summary: str
    recommendations: List[Recommendation]


class Verdict(Contract):
    recommendation_id: str
    supported: bool
    reason: str


class Review(Contract):
    verdicts: List[Verdict]
    summary_supported: bool
    summary_reason: str
