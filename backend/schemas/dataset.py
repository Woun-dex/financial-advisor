from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
from datetime import datetime
from enum import Enum


class UploadStatusEnum(str, Enum):
    PENDING = "pending"
    VALIDATING = "validating"
    VALIDATED = "validated"
    PARSING = "parsing"
    PARSED = "parsed"
    PROFILING = "profiling"
    COMPLETED = "completed"
    FAILED = "failed"


class ColumnProfile(BaseModel):
    name: str
    type: str
    non_null_count: int
    null_count: int
    null_percentage: float
    unique_count: int
    min: Optional[float] = None
    max: Optional[float] = None
    mean: Optional[float] = None
    median: Optional[float] = None
    std: Optional[float] = None
    min_date: Optional[str] = None
    max_date: Optional[str] = None
    top_values: Optional[Dict[str, int]] = None


class DataQualityIssue(BaseModel):
    type: str
    severity: str
    message: str
    column: Optional[str] = None
    percentage: Optional[float] = None


class DatasetProfile(BaseModel):
    total_rows: int
    total_columns: int
    columns: List[ColumnProfile]
    missing_values: Dict[str, Dict[str, Any]]
    duplicates: Dict[str, Any]
    data_quality_issues: List[DataQualityIssue]


class DatasetType(str, Enum):
    SALES = "sales"
    PRODUCTS = "products"
    COSTS = "costs"
    CUSTOMERS = "customers"
    MARKETING = "marketing"
    COMPETITORS = "competitors"


class DatasetBase(BaseModel):
    file_name: str
    organization_id: str


class DatasetCreate(DatasetBase):
    pass


class DatasetResponse(BaseModel):
    id: int
    file_name: str
    organization_id: str
    file_size: int
    mime_type: str
    upload_status: UploadStatusEnum
    dataset_type: str = "sales"
    total_rows: Optional[int]
    total_columns: Optional[int]
    error_message: Optional[str]
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class DatasetDetailResponse(DatasetResponse):
    profile_data: Optional[Dict[str, Any]] = None
    data_quality_issues: Optional[List[DataQualityIssue]] = None
    column_mapping: Optional[Dict[str, str]] = None


class ColumnMappingRequest(BaseModel):
    source_column: str
    canonical_column: str
    user_confirmed: bool = False


class ColumnMappingResponse(BaseModel):
    id: int
    dataset_id: int
    source_column: str
    canonical_column: str
    confidence_score: float
    user_confirmed: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class FileUploadResponse(BaseModel):
    file_name: str
    file_size: int
    upload_status: UploadStatusEnum
    created_at: datetime
