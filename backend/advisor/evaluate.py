"""Evaluate the critic on labelled cases (AI-016).

python -m advisor.evaluate          rule checks only, free
python -m advisor.evaluate --live   adds the model critic; calls the Claude API and costs money
"""

import argparse
import json
import sys
from pathlib import Path

from advisor import audit, prompts
from advisor.contracts import Review
from advisor.llm import ClaudeLLM

CASES = Path(__file__).parent.parent / "evals" / "critic_cases.json"


def evaluate(llm=None) -> list:
    dataset = json.loads(CASES.read_text())
    evidence = dataset["evidence"]
    results = []
    for case in dataset["cases"]:
        if llm is None and case["caught_by"] == "model":
            continue
        rec = {k: v for k, v in case.items() if k not in ("name", "supported", "caught_by")}
        rec["id"] = case["name"]
        reasons = audit.check_recommendation(rec, evidence)
        predicted = not reasons
        if predicted and llm is not None:
            # The id is neutralised so the case name cannot hint at the answer.
            rec["id"] = "R0-1"
            cited = [v for k, v in evidence.items() if k in rec["evidence_ids"] or k.startswith("DATA")]
            review = llm.complete(prompts.CRITIC, {
                "executive_summary": "", "recommendations": [rec],
                "evidence": [{k: e[k] for k in ("id", "kind", "statement")} for e in cited],
            }, Review)
            given = [v for v in review.verdicts if v.recommendation_id == "R0-1"]
            predicted = bool(given) and all(v.supported for v in given)
        results.append({"name": case["name"], "expected": case["supported"], "predicted": predicted})
    return results


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m advisor.evaluate")
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--model", default="claude-opus-5-5")
    args = parser.parse_args()
    results = evaluate(ClaudeLLM(args.model) if args.live else None)
    for item in results:
        mark = "pass" if item["expected"] == item["predicted"] else "FAIL"
        print(f"{mark}  {item['name']}")
    wrong = sum(r["expected"] != r["predicted"] for r in results)
    accepted_unsupported = sum(r["predicted"] and not r["expected"] for r in results)
    print(f"{len(results) - wrong}/{len(results)} correct; unsupported accepted: {accepted_unsupported}")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
