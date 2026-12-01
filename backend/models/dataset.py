from sqlalchemy import Column, String, Integer, DateTime, JSON, Enum, Boolean, Float
from sqlalchemy.sql import func
from datetime import datetime
from enum import Enum as PyEnum
from database import Base


class UploadStatus(str, PyEnum):
    PENDING = "pending"
    VALIDATING = "validating"
    VALIDATED = "validated"
    PARSING = "parsing"
    PARSED = "parsed"
    PROFILING = "profiling"
    COMPLETED = "completed"
    FAILED = "failed"


class Dataset(Base):
    __tablename__ = "datasets"

    id = Column(Integer, primary_key=True, index=True)
    organization_id = Column(String, index=True)
    file_name = Column(String)
    file_path = Column(String)  # MinIO object name
    file_size = Column(Integer)  # bytes
    mime_type = Column(String)

    upload_status = Column(String, default=UploadStatus.PENDING)

    total_rows = Column(Integer, nullable=True)
    total_columns = Column(Integer, nullable=True)

    profile_data = Column(JSON, nullable=True)
    data_quality_issues = Column(JSON, nullable=True)
    column_mapping = Column(JSON, nullable=True)

    error_message = Column(String, nullable=True)

    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())

    file_sha256 = Column(String(64), nullable=True)
    dataset_type = Column(String(20), nullable=False, default="sales", server_default="sales")
    extra_metadata = Column("metadata", JSON, nullable=True)


class ColumnMapping(Base):
    __tablename__ = "column_mappings"

    id = Column(Integer, primary_key=True, index=True)
    dataset_id = Column(Integer, index=True)

    source_column = Column(String)
    canonical_column = Column(String)

    confidence_score = Column(Float)
    user_confirmed = Column(Boolean, default=False)

    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())
