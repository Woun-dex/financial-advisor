"""Upload to report, with SQLite and in-memory object storage."""

from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import api.analytics
import api.datasets
import api.intelligence
import storage
from database import Base, get_db
from main import app
from models.report import FinancialReport

BASE = "/api/v1/analytics"


@pytest.fixture
def env(monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)

    def override():
        with session() as db:
            yield db

    files = {}

    def upload(file_name, file_data, content_type, organization_id):
        key = f"{organization_id}/{len(files)}/{file_name}"
        files[key] = file_data.getvalue()
        return key

    monkeypatch.setattr(api.datasets, "upload_file", upload)
    monkeypatch.setattr(storage, "delete_file", files.pop)
    monkeypatch.setattr(api.analytics, "download_file", lambda key: BytesIO(files[key]))
    monkeypatch.setattr(api.intelligence, "download_file", lambda key: BytesIO(files[key]))
    app.dependency_overrides[get_db] = override
    yield TestClient(app), session, files
    app.dependency_overrides.clear()


def upload_golden(client, content):
    response = client.post("/api/v1/datasets/upload", files={"file": ("sales.csv", content, "text/csv")})
    assert response.status_code == 200, response.text
    assert response.json()["upload_status"] == "validated"
    return client.get("/api/v1/datasets/").json()[0]["id"]


def test_upload_to_report(env, golden_bytes):
    client, session, _ = env
    dataset_id = upload_golden(client, golden_bytes)
    url = f"{BASE}/datasets/{dataset_id}/reports"

    first = client.post(url, json={"currency": "USD"})
    assert first.status_code == 200, first.text
    body = first.json()
    assert body["report"]["summary"]["net_revenue"]["value"] == "6695.00"
    assert body["report"]["provenance"]["dataset_id"] == dataset_id

    assert client.post(url, json={"currency": "USD"}).json()["report_id"] == body["report_id"]
    assert len(client.get(url).json()) == 1

    markdown = client.get(f"{BASE}/reports/{body['report_id']}", params={"format": "markdown"})
    assert "6695.00" in markdown.text

    assert client.delete(f"/api/v1/datasets/{dataset_id}").status_code == 200
    with session() as db:
        assert db.query(FinancialReport).count() == 0


def test_errors(env, golden_bytes):
    client, _, files = env
    dataset_id = upload_golden(client, golden_bytes)
    url = f"{BASE}/datasets/{dataset_id}/reports"

    assert client.post(url, json={}).status_code == 422
    assert client.post(url, json={"currency": "USD", "typo": 1}).status_code == 422
    other = client.post(url, params={"organization_id": "other"}, json={"currency": "USD"})
    assert other.status_code == 404

    files[next(iter(files))] = b"revenue\n1\n"
    assert client.post(url, json={"currency": "USD"}).status_code == 409


def test_intelligence_endpoints(env):
    from tests.test_intelligence import elastic_sales

    client, _, _ = env

    def upload(name, content, kind):
        response = client.post("/api/v1/datasets/upload", params={"dataset_type": kind},
                               files={"file": (name, content, "text/csv")})
        assert response.status_code == 200, response.text
        return max(d["id"] for d in client.get("/api/v1/datasets/").json())

    sales = upload("sales.csv", elastic_sales(), "sales")
    customers = upload("customers.csv", "customer,segment\nC1,SMB\n", "customers")
    base = {"sales_dataset_id": sales, "sales": {"currency": "USD"}}
    url = "/api/v1/intelligence"

    for path, extra in (
        ("/pricing", {}),
        ("/pricing/simulate", {"product": "A", "price_change_pct": 5}),
        ("/pricing/optimize", {"product": "A"}),
        ("/revenue", {"customers": {"dataset_id": customers}}),
    ):
        first = client.post(url + path, json={**base, **extra})
        assert first.status_code == 200, first.text
        assert client.post(url + path, json={**base, **extra}).json() == first.json()

    wrong = client.post(url + "/pricing", json={**base, "costs": {"dataset_id": customers}})
    assert wrong.status_code == 422
    unknown = client.post(url + "/pricing/optimize", json={**base, "product": "Z"})
    assert unknown.status_code == 422
    other = client.post(url + "/pricing", params={"organization_id": "x"}, json=base)
    assert other.status_code == 404


def test_advisor_endpoints(env, tmp_path):
    from advisor.llm import AgentRefusal
    from api import advisor
    from tests.test_advisor import FakeLLM
    from tests.test_intelligence import elastic_sales

    client, session, _ = env
    llm = FakeLLM(fail={"critic": [AgentRefusal("no")]})
    app.dependency_overrides[advisor.get_llm] = lambda: llm
    app.dependency_overrides[advisor.get_session_factory] = lambda: session
    app.dependency_overrides[advisor.get_checkpoint_url] = lambda: f"sqlite:///{tmp_path}/cp.db"

    dataset_id = upload_golden(client, elastic_sales().encode())
    base = "/api/v1/advisor/runs"
    body = {"sales_dataset_id": dataset_id, "sales": {"currency": "USD"}}
    run_id = client.post(base, json=body).json()["run_id"]
    url = f"{base}/{run_id}"

    assert client.get(url).json()["status"] == "failed"
    assert client.get(url, params={"organization_id": "x"}).status_code == 404
    assert client.post(f"{url}/retry").status_code == 202
    state = client.get(url).json()
    assert state["status"] == "awaiting_approval", state
    assert llm.calls.count("strategist") == 1
    assert client.get(url, params={"format": "markdown"}).status_code == 409

    assert client.post(f"{url}/approvals", json={"approver": "Sam", "decisions": []}).status_code == 422
    decision = {"approver": "Sam", "decisions": [{"recommendation_id": "R0-1", "approved": True}]}
    assert client.post(f"{url}/approvals", json=decision).status_code == 202
    state = client.get(url).json()
    assert state["status"] == "completed", state
    assert state["approvals"]["approver"] == "Sam"
    assert state["report"]["recommendations"][0]["approval_status"] == "approved"
    assert client.post(f"{url}/approvals", json=decision).status_code == 409
    assert "advisory report" in client.get(url, params={"format": "markdown"}).text
