import hashlib
import json
import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import Field
from sqlalchemy.orm import Session

from api.analytics import _get_dataset
from database import get_db
from finance import CALCULATION_VERSION, CalculationError
from intelligence import INTELLIGENCE_VERSION, opportunities, pricing, revenue, scenarios
from intelligence.linking import SourceFile, load_business
from intelligence.models import FileConfig, PriceConstraints, SalesConfig, Strict
from storage import download_file

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/intelligence", tags=["intelligence"])


class LinkedFile(Strict):
    dataset_id: int
    config: FileConfig = Field(default_factory=FileConfig)


class DataRequest(Strict):
    sales_dataset_id: int
    sales: SalesConfig = Field(default_factory=SalesConfig)
    products: Optional[LinkedFile] = None
    costs: Optional[LinkedFile] = None
    customers: Optional[LinkedFile] = None
    competitors: Optional[LinkedFile] = None


class RevenueRequest(DataRequest):
    forecast_months: int = Field(3, ge=1, le=12)
    constraints: PriceConstraints = Field(default_factory=PriceConstraints)


class SimulationRequest(DataRequest):
    product: str
    price_change_pct: float = Field(gt=-100, le=1000)
    assumed_elasticity: Optional[float] = Field(None, ge=-20, le=0)
    baseline_months: int = Field(3, ge=1, le=24)
    constraints: Optional[PriceConstraints] = None


class OptimisationRequest(DataRequest):
    product: str
    assumed_elasticity: Optional[float] = Field(None, ge=-20, le=0)
    baseline_months: int = Field(3, ge=1, le=24)
    constraints: PriceConstraints = Field(default_factory=PriceConstraints)


def _load(db: Session, request: DataRequest, organization_id: str):
    def source(dataset_id: int, kind: str, config: FileConfig) -> SourceFile:
        dataset = _get_dataset(db, dataset_id, organization_id)
        if dataset.dataset_type != kind:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                f"Dataset {dataset_id} is a '{dataset.dataset_type}' file, expected '{kind}'.",
            )
        try:
            content = download_file(dataset.file_path).getvalue()
        except Exception as error:
            logger.error(f"Error reading source file: {error}")
            raise HTTPException(status.HTTP_502_BAD_GATEWAY, "Source file could not be read")
        if dataset.file_sha256 and dataset.file_sha256 != hashlib.sha256(content).hexdigest():
            raise HTTPException(status.HTTP_409_CONFLICT, "Source file changed since it was uploaded")
        return SourceFile(content, dataset.file_name, config)

    sales = source(request.sales_dataset_id, "sales", FileConfig())
    related = {
        kind: source(linked.dataset_id, kind, linked.config)
        for kind in ("products", "costs", "customers", "competitors")
        if (linked := getattr(request, kind)) is not None
    }
    return load_business(sales, request.sales, related)


def _respond(request: DataRequest, business, body: dict) -> dict:
    canonical = json.dumps(request.model_dump(mode="json"), sort_keys=True)
    return {
        **body,
        "warnings": business.warnings,
        "provenance": {
            "intelligence_version": INTELLIGENCE_VERSION,
            "calculation_version": CALCULATION_VERSION,
            "currency": business.currency,
            "source_sha256": business.sources,
            "request_sha256": hashlib.sha256(canonical.encode()).hexdigest(),
            "excluded_sales_rows": business.excluded_rows,
        },
    }


def _run(db, request, organization_id, build):
    try:
        business = _load(db, request, organization_id)
        return _respond(request, business, build(business))
    except (CalculationError, ValueError) as error:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(error))


@router.post("/pricing")
def pricing_analysis(request: DataRequest, organization_id: str = "default",
                     db: Session = Depends(get_db)):
    return _run(db, request, organization_id, lambda b: {
        "price_distribution": pricing.distribution(b),
        "price_changes": pricing.price_changes(b),
        "elasticity": pricing.elasticities(b),
    })


@router.post("/pricing/simulate")
def simulate_price(request: SimulationRequest, organization_id: str = "default",
                   db: Session = Depends(get_db)):
    def build(business):
        base = pricing.baseline(business, request.product, request.baseline_months)
        estimate = pricing.estimate_elasticity(
            request.product, pricing.priced_lines(business)[request.product], business.as_of)
        return {"elasticity": estimate, "simulation": scenarios.simulate(
            base, request.price_change_pct, estimate, request.assumed_elasticity, request.constraints)}

    return _run(db, request, organization_id, build)


@router.post("/pricing/optimize")
def optimise_price(request: OptimisationRequest, organization_id: str = "default",
                   db: Session = Depends(get_db)):
    def build(business):
        base = pricing.baseline(business, request.product, request.baseline_months)
        estimate = pricing.estimate_elasticity(
            request.product, pricing.priced_lines(business)[request.product], business.as_of)
        return {"elasticity": estimate, "optimisation": scenarios.optimise(
            base, estimate, request.constraints, request.assumed_elasticity)}

    return _run(db, request, organization_id, build)


@router.post("/revenue")
def revenue_analysis(request: RevenueRequest, organization_id: str = "default",
                     db: Session = Depends(get_db)):
    def build(business):
        by_customer = revenue.customers(business)
        return {
            "customers": by_customer,
            "segments": revenue.segments(business, by_customer["customers"]),
            "trend": revenue.trend(business),
            "forecast": revenue.forecast(business, request.forecast_months),
            "operating_expenses": {k: float(v) for k, v in sorted(business.operating_expenses.items())},
            "opportunities": opportunities.identify(business, request.constraints),
        }

    return _run(db, request, organization_id, build)
