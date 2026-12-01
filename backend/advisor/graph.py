"""LangGraph orchestration (AI-003 to AI-015)."""

from dataclasses import dataclass
from functools import lru_cache
from threading import Lock
from typing import Callable, Dict

from langgraph.graph import END, START, StateGraph
from langgraph.types import RetryPolicy, interrupt

from advisor import ADVISOR_VERSION, audit, evidence, prompts
from advisor.contracts import Analysis, Review, Strategy
from advisor.llm import LLM, is_transient
from advisor.state import AdviserState
from finance import CALCULATION_VERSION
from intelligence import INTELLIGENCE_VERSION, pricing
from intelligence.linking import Business
from intelligence.models import PriceConstraints

MAX_REVISIONS = 1
ANALYSTS = ("financial", "pricing", "revenue")


class SourceChanged(Exception):
    pass


@dataclass
class Context:
    llm: LLM
    load: Callable[[], Business]
    constraints: PriceConstraints
    forecast_months: int = 3


def build_graph(context: Context, checkpointer, retry_interval: float = 1.0):
    cached = lru_cache(maxsize=1)(context.load)
    # Parallel nodes of a resumed run may load at once; the database session is not thread-safe.
    lock = Lock()

    def business(state: AdviserState = None) -> Business:
        with lock:
            data = cached()
        # A resumed run must see the same files as the work already checkpointed.
        if state and state.get("sources") and state["sources"] != data.sources:
            raise SourceChanged("Source files changed after this run started.")
        return data

    def analyse(name: str, system: str, state: AdviserState, items: Dict[str, dict]) -> dict:
        result = context.llm.complete(system, {"question": state["question"], "evidence": _brief(items)}, Analysis)
        findings, dropped = [], []
        for finding in result.findings:
            problems = audit.check_claim(finding.statement, finding.evidence_ids, items)
            (dropped if problems else findings).append(
                {**finding.model_dump(), **({"problems": problems} if problems else {})})
        summary = "" if audit.unsupported_numbers(result.summary, items.values()) else result.summary
        return {"summary": summary, "findings": findings, "dropped_findings": dropped,
                "limitations": [t for t in result.limitations
                                if not audit.unsupported_numbers(t, items.values())]}

    def data_intelligence(state: AdviserState):
        data = business()
        items = evidence.data_quality(data)
        routes = ["financial"]
        if pricing.priced_lines(data) and data.as_of:
            routes.append("pricing")
        if data.as_of:
            routes.append("revenue")
        return {
            "sources": data.sources, "currency": data.currency, "routes": routes,
            "warnings": [w.model_dump(mode="json") for w in data.warnings],
            "evidence": items, "analyses": {"data": analyse("data", prompts.DATA, state, items)},
        }

    def financial(state: AdviserState):
        items = evidence.financial(business(state))
        return {"evidence": items, "analyses": {"financial": analyse("financial", prompts.FINANCIAL, state, items)}}

    def pricing_agent(state: AdviserState):
        items = evidence.pricing_evidence(business(state), context.constraints)
        return {"evidence": items, "analyses": {"pricing": analyse("pricing", prompts.PRICING, state, items)}}

    def revenue_agent(state: AdviserState):
        items, aliases = evidence.revenue_evidence(business(state), context.constraints, context.forecast_months)
        return {"evidence": items, "aliases": aliases,
                "analyses": {"revenue": analyse("revenue", prompts.REVENUE, state, items)}}

    def strategist(state: AdviserState):
        payload = {
            "question": state["question"],
            "analyses": {k: {f: v[f] for f in ("summary", "findings", "limitations")}
                         for k, v in sorted(state["analyses"].items())},
            "evidence": _brief(state["evidence"]),
        }
        if state.get("rejected"):
            payload["rejected_previously"] = state["rejected"]
            payload["accepted_previously"] = state["accepted"]
        draft = context.llm.complete(prompts.STRATEGY, payload, Strategy).model_dump(mode="json")
        for number, item in enumerate(draft["recommendations"], start=1):
            item["id"] = f"R{state.get('revision', 0)}-{number}"
        return {"draft": draft}

    def critic(state: AdviserState):
        draft, items = state["draft"], state["evidence"]
        problems = {r["id"]: audit.check_recommendation(r, items) for r in draft["recommendations"]}
        candidates = [r for r in draft["recommendations"] if not problems[r["id"]]]
        cited = {i for r in candidates for i in r["evidence_ids"]}
        review = context.llm.complete(prompts.CRITIC, {
            "question": state["question"],
            "executive_summary": draft["executive_summary"],
            "recommendations": candidates,
            # Quality warnings are always shown so ignored limitations can be caught.
            "evidence": _brief({k: v for k, v in items.items() if k in cited or k.startswith("DATA")}),
        }, Review)
        verdicts: Dict[str, list] = {}
        for verdict in review.verdicts:
            verdicts.setdefault(verdict.recommendation_id, []).append(verdict)
        accepted, rejected = [], []
        for rec in draft["recommendations"]:
            reasons = problems[rec["id"]]
            if not reasons:
                given = verdicts.get(rec["id"], [])
                if not given:
                    reasons = ["The critic gave no verdict."]
                else:
                    reasons = [v.reason for v in given if not v.supported]
            if reasons:
                rejected.append({**rec, "rejection_reasons": reasons})
            else:
                accepted.append({**rec, "requires_approval": audit.needs_approval(rec, items)})
        summary = draft["executive_summary"]
        if not review.summary_supported or rejected or audit.unsupported_numbers(summary, items.values()):
            summary = None
        return {"accepted": accepted, "rejected": rejected, "summary": summary,
                "revision": state.get("revision", 0) + 1}

    def approval(state: AdviserState):
        pending = [r for r in state["accepted"] if r["requires_approval"]]
        if not pending:
            return {"approvals": []}
        answer = interrupt({"type": "approval_required", "recommendations": pending})
        wanted = {r["id"] for r in pending}
        decisions = {d["recommendation_id"]: d for d in answer["decisions"]}
        if set(decisions) != wanted:
            raise ValueError("A decision is required for each pending recommendation.")
        return {"approvals": [
            {**decisions[i], "approver": answer["approver"], "decided_at": answer["decided_at"]}
            for i in sorted(wanted)
        ]}

    def report(state: AdviserState):
        decided = {a["recommendation_id"]: a for a in state["approvals"]}
        recommendations = []
        for rec in state["accepted"]:
            decision = decided.get(rec["id"])
            status = "not_required" if decision is None else "approved" if decision["approved"] else "declined"
            recommendations.append({**rec, "approval_status": status,
                                    "evidence": [state["evidence"][i] for i in rec["evidence_ids"]]})
        return {"report": {
            "question": state["question"],
            "executive_summary": state["summary"],
            "recommendations": recommendations,
            "rejected_recommendations": state["rejected"],
            "analyses": state["analyses"],
            "evidence": state["evidence"],
            "approvals": state["approvals"],
            "customer_aliases": state.get("aliases", {}),
            "data_warnings": state["warnings"],
            "provenance": {
                "model": context.llm.model, "advisor_version": ADVISOR_VERSION,
                "calculation_version": CALCULATION_VERSION, "intelligence_version": INTELLIGENCE_VERSION,
                "currency": state["currency"], "source_sha256": state["sources"],
            },
        }}

    def after_critic(state: AdviserState) -> str:
        return "strategist" if state["rejected"] and state["revision"] <= MAX_REVISIONS else "approval"

    graph = StateGraph(AdviserState)
    retry = RetryPolicy(max_attempts=3, initial_interval=retry_interval, retry_on=is_transient)
    nodes = {"data_intelligence": data_intelligence, "financial": financial, "pricing": pricing_agent,
             "revenue": revenue_agent, "strategist": strategist, "critic": critic}
    for name, node in nodes.items():
        graph.add_node(name, node, retry_policy=retry)
    graph.add_node("approval", approval)
    graph.add_node("compile_report", report)

    graph.add_edge(START, "data_intelligence")
    # Conditional routing: the chosen analysts run in parallel in one step.
    graph.add_conditional_edges("data_intelligence", lambda s: s["routes"], list(ANALYSTS))
    for name in ANALYSTS:
        graph.add_edge(name, "strategist")
    graph.add_edge("strategist", "critic")
    graph.add_conditional_edges("critic", after_critic, ["strategist", "approval"])
    graph.add_edge("approval", "compile_report")
    graph.add_edge("compile_report", END)
    return graph.compile(checkpointer=checkpointer)


def _brief(items: Dict[str, dict]) -> list:
    return [{"id": i["id"], "kind": i["kind"], "statement": i["statement"]} for _, i in sorted(items.items())]
