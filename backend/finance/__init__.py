"""Deterministic financial engine. No web, database or LLM dependencies."""

from finance.engine import build_report
from finance.models import CALCULATION_VERSION, CalculationError, ReportConfig

__all__ = ["build_report", "CALCULATION_VERSION", "CalculationError", "ReportConfig"]
