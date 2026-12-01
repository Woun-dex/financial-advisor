from sqlalchemy import Column, DateTime, Integer, JSON, String, Text
from sqlalchemy.sql import func

from database import Base


class AdvisoryRun(Base):
    __tablename__ = "advisory_runs"

    id = Column(Integer, primary_key=True, index=True)
    organization_id = Column(String, index=True, nullable=False)
    thread_id = Column(String(36), unique=True, nullable=False)
    status = Column(String(20), nullable=False)  # running | awaiting_approval | completed | failed
    request = Column(JSON, nullable=False)
    pending_approval = Column(JSON, nullable=True)
    approvals = Column(JSON, nullable=True)
    report = Column(JSON, nullable=True)
    error = Column(Text, nullable=True)
    created_at = Column(DateTime, server_default=func.now(), nullable=False)
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now(), nullable=False)
