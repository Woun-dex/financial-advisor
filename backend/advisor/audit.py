"""Deterministic support checks that the critic applies before any model judgement."""

import re
from decimal import ROUND_HALF_UP, Decimal
from typing import Dict, Iterable, List

_NUMBER = re.compile(r"\d+(?:,\d{3})*(?:\.\d+)?")
_ABBREVIATED = re.compile(r"\d\s?(?:k|m|bn|thousand|million|billion)\b", re.IGNORECASE)
_EVIDENCE_ID = re.compile(r"\b(?:DATA|FIN|PRC|REV)-\d{3}\b")
_ALIAS = re.compile(r"\bcustomer_\d+\b")


def _numbers(text: str) -> List[Decimal]:
    return [Decimal(n.replace(",", "")) for n in _NUMBER.findall(_EVIDENCE_ID.sub(" ", text))]


def unsupported_numbers(text: str, evidence: Iterable[dict]) -> List[str]:
    """Numbers in text that no cited evidence statement contains, allowing rounding."""
    statements = " ".join(item["statement"] for item in evidence)
    known = _numbers(statements)
    missing = [alias for alias in _ALIAS.findall(text) if alias not in _ALIAS.findall(statements)]
    for number in _numbers(_ALIAS.sub(" ", text)):
        step = Decimal(1).scaleb(number.as_tuple().exponent)
        if not any(k.quantize(step, rounding=ROUND_HALF_UP) == number for k in known):
            missing.append(str(number))
    if _ABBREVIATED.search(text):
        missing.append("abbreviated amount")
    return missing


def check_claim(text: str, evidence_ids: List[str], evidence: Dict[str, dict]) -> List[str]:
    if not evidence_ids:
        return ["No evidence is cited."]
    unknown = [i for i in evidence_ids if i not in evidence]
    if unknown:
        return [f"Unknown evidence ids: {', '.join(unknown)}."]
    missing = unsupported_numbers(text, [evidence[i] for i in evidence_ids])
    return [f"Figures not found in cited evidence: {', '.join(missing)}."] if missing else []


def check_recommendation(rec: dict, evidence: Dict[str, dict]) -> List[str]:
    text = " ".join([rec["title"], rec["action"], rec["rationale"], *rec["risks"]])
    problems = check_claim(text, rec["evidence_ids"], evidence)
    if problems:
        return problems
    cited = [evidence[i] for i in rec["evidence_ids"]]
    if rec["category"] == "price_change" and not any(e["kind"] == "price_change" for e in cited):
        problems.append("A price change needs a cited price_change result from the optimiser.")
    allowed = {"low"}
    if any(e["data"].get("confidence") == "medium" for e in cited):
        allowed.add("medium")
    if rec["confidence"] not in allowed:
        problems.append("Stated confidence is higher than the cited evidence supports.")
    return problems


DECISION_EVIDENCE = {"price_change", "discount_reduction", "loss_making_product", "customer_win_back"}


def needs_approval(rec: dict, evidence: Dict[str, dict]) -> bool:
    """Only a pure investigation that cites no actionable opportunity skips approval."""
    return rec["category"] != "investigate" or any(
        evidence[i]["kind"] in DECISION_EVIDENCE for i in rec["evidence_ids"])
