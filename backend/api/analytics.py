import hashlib
import logging

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import PlainTextResponse
from pydantic_core import to_jsonable_python
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from database import get_db
from finance import CALCULATION_VERSION, CalculationError, ReportConfig, build_report
from finance.engine import config_sha256
from finance.render import to_markdown
from models.dataset import Dataset
from models.report import FinancialReport
from storage import download_file

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/analytics", tags=["analytics"])


def _get_dataset(db: Session, dataset_id: int, organization_id: str) -> Dataset:
    dataset = db.query(Dataset).filter(
        Dataset.id == dataset_id, Dataset.organization_id == organization_id
    ).first()
    if not dataset:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Dataset not found")
    return dataset


def _envelope(row: FinancialReport) -> dict:
    return {
        "report_id": row.id,
        "dataset_id": row.dataset_id,
        "created_at": row.created_at,
        "report": row.report,
    }


@router.post("/datasets/{dataset_id}/reports")
def create_report(
    dataset_id: int,
    config: ReportConfig,
    organization_id: str = "default",
    db: Session = Depends(get_db),
):
    """Calculate a report, or return the stored one for identical inputs."""
    dataset = _get_dataset(db, dataset_id, organization_id)
    try:
        content = download_file(dataset.file_path).getvalue()
    except Exception as error:
        logger.error(f"Error reading source file: {error}")
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "Source file could not be read")

    source_hash = hashlib.sha256(content).hexdigest()
    if dataset.file_sha256 and dataset.file_sha256 != source_hash:
        raise HTTPException(status.HTTP_409_CONFLICT, "Source file changed since it was uploaded")

    key = {
        "dataset_id": dataset.id,
        "calculation_version": CALCULATION_VERSION,
        "source_sha256": source_hash,
        "config_sha256": config_sha256(config),
    }
    existing = db.query(FinancialReport).filter_by(**key).first()
    if existing:
        return _envelope(existing)

    try:
        report = build_report(content, dataset.file_name, config)
    except CalculationError as error:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(error))
    report["provenance"]["dataset_id"] = dataset.id

    row = FinancialReport(**key, currency=report["currency"], report=to_jsonable_python(report))
    db.add(row)
    try:
        db.commit()
    except IntegrityError:
        # A concurrent request stored the same inputs first.
        db.rollback()
        return _envelope(db.query(FinancialReport).filter_by(**key).one())
    db.refresh(row)
    return _envelope(row)


@router.get("/datasets/{dataset_id}/reports")
def list_reports(
    dataset_id: int,
    organization_id: str = "default",
    db: Session = Depends(get_db),
):
    _get_dataset(db, dataset_id, organization_id)
    rows = db.query(FinancialReport).filter(
        FinancialReport.dataset_id == dataset_id
    ).order_by(FinancialReport.id.desc()).all()
    return [
        {
            "report_id": r.id,
            "calculation_version": r.calculation_version,
            "currency": r.currency,
            "created_at": r.created_at,
        }
        for r in rows
    ]


@router.get("/reports/{report_id}")
def get_report(
    report_id: int,
    organization_id: str = "default",
    format: str = "json",
    db: Session = Depends(get_db),
):
    row = db.get(FinancialReport, report_id)
    if not row:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Report not found")
    _get_dataset(db, row.dataset_id, organization_id)
    if format == "markdown":
        return PlainTextResponse(to_markdown(row.report), media_type="text/markdown")
    return _envelope(row)
