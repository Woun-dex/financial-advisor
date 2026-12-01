"""Markdown rendering of an advisory report."""


def _line(text: object) -> str:
    return " ".join(str(text).split())


def to_markdown(report: dict, status: str) -> str:
    provenance = report["provenance"]
    out = ["# Financial advisory report", ""]
    if status != "completed":
        out += [f"**Status: {status}. Not final.**", ""]
    out += [f"Question: {_line(report['question'])}", "",
            "AI-generated from calculated evidence. Review before acting.", ""]
    if report["executive_summary"]:
        out += ["## Summary", "", _line(report["executive_summary"]), ""]
    out += ["## Recommendations", ""]
    if not report["recommendations"]:
        out += ["No recommendation was sufficiently supported by the evidence.", ""]
    for rec in report["recommendations"]:
        out += [f"### {_line(rec['title'])}", "",
                f"Approval: {rec['approval_status']}. Confidence: {rec['confidence']}.", "",
                f"Action: {_line(rec['action'])}", "", f"Why: {_line(rec['rationale'])}", ""]
        out += [f"- Risk: {_line(r)}" for r in rec["risks"]]
        out += [""] + [f"- Evidence {e['id']}: {_line(e['statement'])}" for e in rec["evidence"]] + [""]
    if report["rejected_recommendations"]:
        out += ["## Rejected by the critic", ""]
        out += [f"- {_line(r['title'])}: {_line(' '.join(r['rejection_reasons']))}"
                for r in report["rejected_recommendations"]] + [""]
    out += ["## Analysis", ""]
    for name, analysis in sorted(report["analyses"].items()):
        out += [f"### {name.capitalize()}", ""]
        if analysis["summary"]:
            out += [_line(analysis["summary"]), ""]
        out += [f"- {_line(f['statement'])} [{', '.join(f['evidence_ids'])}]" for f in analysis["findings"]]
        out += [f"- Limitation: {_line(item)}" for item in analysis["limitations"]] + [""]
    if report["approvals"]:
        out += ["## Approval record", ""]
        out += [f"- {a['recommendation_id']}: {'approved' if a['approved'] else 'declined'} by "
                f"{_line(a['approver'])} at {a['decided_at']}. {_line(a['comment'])}" for a in report["approvals"]] + [""]
    if report["customer_aliases"]:
        out += ["## Customer aliases", ""]
        out += [f"- {alias}: {_line(name)}" for alias, name in list(report["customer_aliases"].items())[:20]] + [""]
    out += ["## Provenance", ""]
    out += [f"- {k}: {v}" for k, v in provenance.items()]
    return "\n".join(out) + "\n"
