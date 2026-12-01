"""Workflow tests with a scripted model; no API calls."""

import threading

import pytest
from langgraph.types import Command

from advisor import audit, prompts
from advisor.checkpoints import checkpointer
from advisor.contracts import Analysis, Review, Strategy
from advisor.evaluate import evaluate
from advisor.graph import Context, SourceChanged, build_graph
from advisor.llm import AgentOutputError, AgentRefusal
from advisor.render import to_markdown
from intelligence.models import PriceConstraints
from tests.test_intelligence import business, elastic_sales, flat_sales

NAMES = {prompts.DATA: "data", prompts.FINANCIAL: "financial", prompts.PRICING: "pricing",
         prompts.REVENUE: "revenue", prompts.STRATEGY: "strategist", prompts.CRITIC: "critic"}


def recommendation(ids, **changes):
    return {"title": "Review results", "category": "investigate", "action": "Look into it.",
            "rationale": "The evidence shows it.", "evidence_ids": ids, "confidence": "low",
            "risks": [], **changes}


class FakeLLM:
    model = "fake"

    def __init__(self, drafts=None, fail=None, barrier=None, reject=()):
        self.calls, self.payloads = [], []
        self.drafts = drafts or [[recommendation(["FIN-001"], category="product_change")]]
        self.fail = dict(fail or {})  # agent -> list of exceptions to raise first
        self.barrier, self.reject = barrier, set(reject)

    def complete(self, system, payload, schema):
        name = NAMES[system]
        self.calls.append(name)
        self.payloads.append((name, payload))
        if self.barrier and name in ("financial", "pricing", "revenue"):
            self.barrier.wait(timeout=5)
        if self.fail.get(name):
            raise self.fail[name].pop(0)
        if schema is Analysis:
            first = payload["evidence"][0]["id"]
            return Analysis(summary="Overview.", limitations=[], findings=[
                {"statement": "Supported.", "evidence_ids": [first]},
                {"statement": "Revenue will reach 999999.", "evidence_ids": [first]},
            ])
        if schema is Strategy:
            recs = self.drafts[min(self.calls.count("strategist"), len(self.drafts)) - 1]
            return Strategy(executive_summary="Summary.", recommendations=recs)
        return Review(summary_supported=True, summary_reason="ok", verdicts=[
            {"recommendation_id": r["id"], "supported": r["title"] not in self.reject, "reason": "checked"}
            for r in payload["recommendations"]])


@pytest.fixture
def run(tmp_path):
    url = f"sqlite:///{tmp_path}/checkpoints.db"
    config = {"configurable": {"thread_id": "t1"}}

    def go(llm, data=None, graph_input=None, load=None):
        data = data or business(elastic_sales())
        with checkpointer(url) as saver:
            context = Context(llm, load or (lambda: data), PriceConstraints())
            graph = build_graph(context, saver, retry_interval=0)
            if graph_input == "resume":
                graph.invoke(None, config)
            else:
                graph.invoke(graph_input or {"question": "How to grow?", "revision": 0}, config)
            return graph.get_state(config)

    return go


def approve(snapshot, approved=True):
    return Command(resume={"approver": "Sam", "decided_at": "2026-01-01T00:00:00Z", "decisions": [
        {"recommendation_id": r["id"], "approved": approved, "comment": ""}
        for r in snapshot.interrupts[0].value["recommendations"]]})


def test_end_to_end_with_approval_across_restarts(run):
    llm = FakeLLM()
    paused = run(llm)
    assert paused.interrupts and "report" not in paused.values
    # A new graph and connection resume from the stored checkpoint.
    done = run(llm, graph_input=approve(paused))
    report = done.values["report"]
    assert report["recommendations"][0]["approval_status"] == "approved"
    assert report["recommendations"][0]["evidence"][0]["id"] == "FIN-001"
    assert report["approvals"][0]["approver"] == "Sam"
    assert sorted(llm.calls) == sorted(["data", "financial", "pricing", "revenue", "strategist", "critic"])
    for analysis in report["analyses"].values():
        assert len(analysis["findings"]) == 1 and len(analysis["dropped_findings"]) == 1
    assert "Approval record" in to_markdown(report, "completed")


def test_declined_recommendation_is_recorded(run):
    paused = run(FakeLLM())
    done = run(FakeLLM(), graph_input=approve(paused, approved=False))
    assert done.values["report"]["recommendations"][0]["approval_status"] == "declined"


def test_investigation_needs_no_approval(run):
    done = run(FakeLLM(drafts=[[recommendation(["DATA-001"])]]))
    assert not done.interrupts
    assert done.values["report"]["recommendations"][0]["approval_status"] == "not_required"


def test_routing_skips_analysts_without_data(run):
    llm = FakeLLM(drafts=[[]])
    done = run(llm, data=business("revenue\n10\n"))
    assert done.values["routes"] == ["financial"]
    assert "pricing" not in llm.calls and "revenue" not in llm.calls
    assert done.values["report"]["recommendations"] == []


def test_analysts_run_in_parallel(run):
    # Each analyst blocks until all three are inside the model call.
    run(FakeLLM(barrier=threading.Barrier(3)))


def test_critic_rejects_then_accepts_revision(run):
    bad = recommendation(["FIN-999"])
    llm = FakeLLM(drafts=[[bad], [recommendation(["DATA-001"])]])
    done = run(llm)
    assert llm.calls.count("strategist") == 2
    assert done.values["report"]["rejected_recommendations"] == []
    assert "rejected_previously" in [p for n, p in llm.payloads if n == "strategist"][1]


def test_unsupported_recommendations_never_reach_report(run):
    drafts = [[recommendation([], title="none"), recommendation(["DATA-001"], title="weak")]]
    llm = FakeLLM(drafts=drafts, reject={"weak"})
    report = run(llm).values["report"]
    assert report["recommendations"] == [] and report["executive_summary"] is None
    assert len(report["rejected_recommendations"]) == 2
    assert llm.calls.count("strategist") == 2


def test_transient_errors_are_retried(run):
    llm = FakeLLM(fail={"pricing": [AgentOutputError("x"), AgentOutputError("x")]},
                  drafts=[[recommendation(["DATA-001"])]])
    run(llm)
    assert llm.calls.count("pricing") == 3


def test_recovery_does_not_repeat_completed_nodes(run):
    llm = FakeLLM(fail={"pricing": [AgentRefusal("no")]}, drafts=[[recommendation(["DATA-001"])]])
    with pytest.raises(AgentRefusal):
        run(llm)
    done = run(llm, graph_input="resume")
    assert done.values["report"]
    assert llm.calls.count("pricing") == 2
    for name in ("data", "financial", "revenue", "strategist"):
        assert llm.calls.count(name) == 1


def test_resume_rejects_changed_sources(run):
    llm = FakeLLM(fail={"strategist": [AgentRefusal("no")]}, drafts=[[]])
    with pytest.raises(AgentRefusal):
        run(llm)
    # The failed strategist needs no files, but an analyst resumed on new files must fail.
    other = FakeLLM(fail={"financial": [AgentRefusal("no")]})
    data = [business(elastic_sales()), business(flat_sales([1] * 8))]
    with checkpointer("sqlite:///:memory:") as saver:
        config = {"configurable": {"thread_id": "t2"}}
        graph = build_graph(Context(other, lambda: data[0], PriceConstraints()), saver, 0)
        with pytest.raises(AgentRefusal):
            graph.invoke({"question": "q", "revision": 0}, config)
        graph = build_graph(Context(other, lambda: data[1], PriceConstraints()), saver, 0)
        with pytest.raises(SourceChanged):
            graph.invoke(None, config)


def test_customer_names_never_reach_the_model(run):
    sales = elastic_sales().replace(",C1,", ",Acme Secret Ltd,")
    llm = FakeLLM(drafts=[[]])
    report = run(llm, data=business(sales)).values["report"]
    assert "Acme Secret" not in str(llm.payloads)
    assert report["customer_aliases"] == {"customer_1": "Acme Secret Ltd"}


@pytest.mark.parametrize("text,ok", [
    ("Revenue was 1,235 USD", True), ("Revenue was 1234.56", True), ("Revenue was 1236", False),
    ("About 1.2k", False), ("See FIN-001", True), ("customer_2 left", False),
])
def test_figure_grounding(text, ok):
    items = [{"statement": "Revenue 1234.56 USD."}]
    assert (audit.unsupported_numbers(text, items) == []) is ok


def test_rule_checks_match_evaluation_dataset():
    results = evaluate()
    assert len(results) >= 7
    assert [r for r in results if r["expected"] != r["predicted"]] == []


def test_agent_schemas_are_accepted_by_the_sdk():
    from anthropic import transform_schema

    for schema in (Analysis, Strategy, Review):
        assert transform_schema(schema)["additionalProperties"] is False
