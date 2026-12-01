from fastapi import APIRouter, UploadFile, File, HTTPException, status, Depends
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session
from io import BytesIO
from hashlib import sha256
import logging
from typing import List

from database import get_db
from config import get_settings
from storage import upload_file, download_file, ensure_bucket_exists
from file_parser import FileParser, DataProfiler
from models.dataset import Dataset, UploadStatus
from models.report import FinancialReport
from schemas.dataset import (
    DatasetResponse,
    DatasetDetailResponse,
    FileUploadResponse,
    DataQualityIssue,
    DatasetType,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/datasets", tags=["datasets"])
settings = get_settings()


@router.on_event("startup")
async def startup():
    ensure_bucket_exists()


@router.post("/upload", response_model=FileUploadResponse)
async def upload_file_endpoint(
    file: UploadFile = File(...),
    organization_id: str = "default",
    dataset_type: DatasetType = DatasetType.SALES,
    db: Session = Depends(get_db),
):
    """Upload a CSV or XLSX file for analysis."""

    # Validate file extension
    file_ext = file.filename.split(".")[-1].lower()
    if file_ext not in settings.allowed_extensions:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File type .{file_ext} not supported. Allowed types: {', '.join(settings.allowed_extensions)}",
        )

    # Read file content
    file_content = await file.read()
    file_size_mb = len(file_content) / (1024 * 1024)

    if file_size_mb > settings.max_upload_size_mb:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File size {file_size_mb:.2f}MB exceeds maximum {settings.max_upload_size_mb}MB",
        )

    try:
        # Create dataset record
        dataset = Dataset(
            organization_id=organization_id,
            dataset_type=dataset_type.value,
            file_name=file.filename,
            file_size=len(file_content),
            file_sha256=sha256(file_content).hexdigest(),
            mime_type=file.content_type or "application/octet-stream",
            upload_status=UploadStatus.VALIDATING,
        )
        db.add(dataset)
        db.flush()

        # Upload to MinIO
        file_data = BytesIO(file_content)
        object_name = upload_file(
            file_name=file.filename,
            file_data=file_data,
            content_type=file.content_type or "application/octet-stream",
            organization_id=organization_id,
        )

        dataset.file_path = object_name

        # Parse and profile the file
        file_data.seek(0)
        try:
            df = FileParser.parse_file(file_data, file.filename)
            profile = DataProfiler.profile_dataframe(df)
            quality_issues = DataProfiler.detect_data_quality_issues(df)
            column_mapping = DataProfiler.infer_column_mapping(df)

            dataset.upload_status = UploadStatus.VALIDATED
            dataset.total_rows = profile["total_rows"]
            dataset.total_columns = profile["total_columns"]
            dataset.profile_data = profile
            dataset.data_quality_issues = [issue.dict() if hasattr(issue, "dict") else issue for issue in quality_issues]
            dataset.column_mapping = column_mapping

        except Exception as e:
            logger.error(f"Error parsing file: {e}")
            dataset.upload_status = UploadStatus.FAILED
            dataset.error_message = str(e)

        db.commit()

        return FileUploadResponse(
            file_name=dataset.file_name,
            file_size=dataset.file_size,
            upload_status=dataset.upload_status,
            created_at=dataset.created_at,
        )

    except Exception as e:
        db.rollback()
        logger.error(f"Error uploading file: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Error uploading file",
        )


@router.get("/", response_model=List[DatasetResponse])
async def list_datasets(
    organization_id: str = "default",
    db: Session = Depends(get_db),
):
    """List all datasets for an organization."""
    datasets = db.query(Dataset).filter(
        Dataset.organization_id == organization_id
    ).all()
    return datasets


@router.get("/{dataset_id}", response_model=DatasetDetailResponse)
async def get_dataset(
    dataset_id: int,
    db: Session = Depends(get_db),
):
    """Get detailed information about a dataset."""
    dataset = db.query(Dataset).filter(Dataset.id == dataset_id).first()
    if not dataset:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Dataset not found",
        )
    return dataset


@router.get("/{dataset_id}/preview")
async def preview_dataset(
    dataset_id: int,
    limit: int = 10,
    db: Session = Depends(get_db),
):
    """Get a preview of the first N rows of a dataset."""
    dataset = db.query(Dataset).filter(Dataset.id == dataset_id).first()
    if not dataset:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Dataset not found",
        )

    try:
        file_data = download_file(dataset.file_path)
        df = FileParser.parse_file(file_data, dataset.file_name)

        preview_data = df.head(limit).to_dict(orient="records")
        return {
            "total_rows": len(df),
            "preview_rows": len(preview_data),
            "data": preview_data,
        }
    except Exception as e:
        logger.error(f"Error previewing dataset: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Error previewing dataset",
        )


@router.delete("/{dataset_id}")
async def delete_dataset(
    dataset_id: int,
    db: Session = Depends(get_db),
):
    """Delete a dataset and its associated file."""
    dataset = db.query(Dataset).filter(Dataset.id == dataset_id).first()
    if not dataset:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Dataset not found",
        )

    try:
        # Delete from MinIO
        from storage import delete_file
        delete_file(dataset.file_path)

        # Delete from database
        db.query(FinancialReport).filter(
            FinancialReport.dataset_id == dataset.id
        ).delete()
        db.delete(dataset)
        db.commit()

        return {"message": "Dataset deleted successfully"}
    except Exception as e:
        db.rollback()
        logger.error(f"Error deleting dataset: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Error deleting dataset",
        )
