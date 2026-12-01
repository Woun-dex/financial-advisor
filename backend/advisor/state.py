"""Adviser state schema (AI-001). Plain JSON values only, so checkpoints stay portable."""

from typing import Annotated, Dict, List, Optional, TypedDict


def merge(left: dict, right: dict) -> dict:
    """Reducer for keys written by parallel nodes."""
    return {**(left or {}), **(right or {})}


class AdviserState(TypedDict, total=False):
    question: str
    sources: Dict[str, str]
    currency: str
    routes: List[str]
    evidence: Annotated[Dict[str, dict], merge]
    analyses: Annotated[Dict[str, dict], merge]
    aliases: Annotated[Dict[str, str], merge]
    warnings: List[dict]
    draft: dict
    revision: int
    accepted: List[dict]
    rejected: List[dict]
    summary: Optional[str]
    approvals: List[dict]
    report: dict
