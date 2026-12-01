from sqlalchemy import Column, DateTime, Integer, JSON, String, UniqueConstraint
from sqlalchemy.sql import func

from database import Base


class FinancialReport(Base):
    """Immutable snapshot of one calculation run."""

    __tablename__ = "financial_reports"
    __table_args__ = (
        UniqueConstraint(
            "dataset_id", "calculation_version", "source_sha256", "config_sha256",
            name="uq_financial_reports_inputs",
        ),
    )

    id = Column(Integer, primary_key=True, index=True)
    dataset_id = Column(Integer, index=True, nullable=False)
    calculation_version = Column(String(32), nullable=False)
    source_sha256 = Column(String(64), nullable=False)
    config_sha256 = Column(String(64), nullable=False)
    currency = Column(String(3), nullable=False)
    report = Column(JSON, nullable=False)
    created_at = Column(DateTime, server_default=func.now(), nullable=False)
