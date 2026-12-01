import logging
from datetime import datetime, timezone
from typing import List, Optional
from uuid import uuid4

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from fastapi.responses import PlainTextResponse
from langgraph.types import Command
from pydantic import Field
from pydantic_core import to_jsonable_python
from sqlalchemy.orm import Session, sessionmaker

from advisor.checkpoints import checkpointer
from advisor.graph import Context, build_graph
from advisor.llm import ClaudeLLM
from advisor.render import to_markdown
from api.analytics import _get_dataset
from api.intelligence import DataRequest, _load
from config import get_settings
from database import SessionLocal, get_db
from intelligence.models import PriceConstraints, Strict
from models.advisory import AdvisoryRun

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/advisor", tags=["advisor"])


class RunRequest(DataRequest):
    question: str = Field("How can the company improve revenue and profit?", min_length=3, max_length=2000)
    forecast_months: int = Field(3, ge=1, le=12)
    constraints: PriceConstraints = Field(default_factory=PriceConstraints)


class Decision(Strict):
    recommendation_id: str
    approved: bool
    comment: str = Field("", max_length=2000)


class ApprovalRequest(Strict):
    approver: str = Field(min_length=1, max_length=200)
    decisions: List[Decision]


def get_llm():
    settings = get_settings()
    return ClaudeLLM(settings.advisor_model, settings.advisor_effort)


def get_session_factory():
    return SessionLocal


def get_checkpoint_url() -> str:
    return get_settings().database_url


def execute(run_id: int, resume: Optional[dict], sessions: sessionmaker, llm, checkpoint_url: str) -> None:
    """Start, resume after approval, or continue a failed run from its last checkpoint."""
    with sessions() as db:
        run = db.get(AdvisoryRun, run_id)
        try:
            request = RunRequest.model_validate(run.request)
            context = Context(llm, lambda: _load(db, request, run.organization_id),
                              request.constraints, request.forecast_months)
            with checkpointer(checkpoint_url) as saver:
                graph = build_graph(context, saver)
                config = {"configurable": {"thread_id": run.thread_id}}
                snapshot = graph.get_state(config)
                if resume is not None and snapshot.interrupts:
                    graph_input = Command(resume=resume)
                elif snapshot.values:
                    # A recorded approval is replayed if the run failed after it was given.
                    graph_input = Command(resume=run.approvals) if snapshot.interrupts and run.approvals else None
                else:
                    graph_input = {"question": request.question, "revision": 0}
                graph.invoke(graph_input, config)
                snapshot = graph.get_state(config)
            if snapshot.interrupts:
                run.status = "awaiting_approval"
                run.pending_approval = snapshot.interrupts[0].value
            else:
                run.status, run.pending_approval = "completed", None
                run.report = to_jsonable_python(snapshot.values["report"])
            run.error = None
        except Exception as error:
            logger.exception("Advisory run failed")
            db.rollback()
            run.status = "failed"
            detail = getattr(error, "detail", None)
            run.error = f"{type(error).__name__}: {detail or error}"[:1000]
        db.commit()


def _get_run(db: Session, run_id: int, organization_id: str) -> AdvisoryRun:
    run = db.get(AdvisoryRun, run_id)
    if not run or run.organization_id != organization_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Run not found")
    return run


def _claim(db: Session, run: AdvisoryRun, expected: str, **changes) -> None:
    """Move to running only if no other request did so first."""
    updated = db.query(AdvisoryRun).filter(
        AdvisoryRun.id == run.id, AdvisoryRun.status == expected
    ).update({"status": "running", **changes}, synchronize_session=False)
    db.commit()
    if not updated:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Run is no longer '{expected}'")


def _view(run: AdvisoryRun) -> dict:
    return {
        "run_id": run.id, "status": run.status, "error": run.error,
        "pending_approval": run.pending_approval, "approvals": run.approvals,
        "report": run.report, "created_at": run.created_at, "updated_at": run.updated_at,
    }


@router.post("/runs", status_code=status.HTTP_202_ACCEPTED)
def start_run(
    request: RunRequest, tasks: BackgroundTasks, organization_id: str = "default",
    db: Session = Depends(get_db), llm=Depends(get_llm),
    sessions=Depends(get_session_factory), checkpoint_url: str = Depends(get_checkpoint_url),
):
    _get_dataset(db, request.sales_dataset_id, organization_id)
    run = AdvisoryRun(organization_id=organization_id, thread_id=str(uuid4()), status="running",
                      request=request.model_dump(mode="json"))
    db.add(run)
    db.commit()
    tasks.add_task(execute, run.id, None, sessions, llm, checkpoint_url)
    return {"run_id": run.id, "status": "running"}


@router.get("/runs/{run_id}")
def get_run(run_id: int, organization_id: str = "default", format: str = "json",
            db: Session = Depends(get_db)):
    run = _get_run(db, run_id, organization_id)
    if format == "markdown":
        if not run.report:
            raise HTTPException(status.HTTP_409_CONFLICT, f"No final report yet; run is '{run.status}'")
        return PlainTextResponse(to_markdown(run.report, run.status), media_type="text/markdown")
    return _view(run)


@router.post("/runs/{run_id}/approvals", status_code=status.HTTP_202_ACCEPTED)
def approve(
    run_id: int, body: ApprovalRequest, tasks: BackgroundTasks, organization_id: str = "default",
    db: Session = Depends(get_db), llm=Depends(get_llm),
    sessions=Depends(get_session_factory), checkpoint_url: str = Depends(get_checkpoint_url),
):
    run = _get_run(db, run_id, organization_id)
    if run.status != "awaiting_approval":
        raise HTTPException(status.HTTP_409_CONFLICT, f"Run is '{run.status}', not awaiting approval")
    wanted = sorted(r["id"] for r in run.pending_approval["recommendations"])
    if sorted(d.recommendation_id for d in body.decisions) != wanted:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                            f"Provide exactly one decision for each of: {', '.join(wanted)}")
    record = {**body.model_dump(), "decided_at": datetime.now(timezone.utc).isoformat()}
    _claim(db, run, "awaiting_approval", approvals=record)
    tasks.add_task(execute, run.id, record, sessions, llm, checkpoint_url)
    return {"run_id": run.id, "status": "running"}


@router.post("/runs/{run_id}/retry", status_code=status.HTTP_202_ACCEPTED)
def retry_run(
    run_id: int, tasks: BackgroundTasks, organization_id: str = "default",
    db: Session = Depends(get_db), llm=Depends(get_llm),
    sessions=Depends(get_session_factory), checkpoint_url: str = Depends(get_checkpoint_url),
):
    """Continue a failed run; completed nodes are not run again."""
    run = _get_run(db, run_id, organization_id)
    if run.status != "failed":
        raise HTTPException(status.HTTP_409_CONFLICT, "Only failed runs can be retried")
    _claim(db, run, "failed")
    tasks.add_task(execute, run.id, None, sessions, llm, checkpoint_url)
    return {"run_id": run.id, "status": "running"}
