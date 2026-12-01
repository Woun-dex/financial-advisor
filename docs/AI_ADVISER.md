# AI adviser

Code: `backend/advisor/`. Claude interprets figures computed by the deterministic engines.

## Workflow

```
data_intelligence -> [financial | pricing | revenue] -> strategist -> critic -> approval -> compile_report
                      (chosen by data, run in parallel)      ^__________| one revision
```

Pricing runs only if there are priced, dated product sales; revenue only if sales are dated.

## Setup

```bash
cd backend
pip install -r requirements.txt
alembic upgrade head
export ANTHROPIC_API_KEY=...   # or `ant auth login`
```

`ADVISOR_MODEL` (default `claude-opus-5-5`) and `ADVISOR_EFFORT` (default `high`) are settings. A run makes at least 4 to 6 model calls, more with retries or a revision, and each is billed. Requests enable Anthropic's server-side refusal fallback, so another model may answer a declined request; provenance records only the configured model.

## API (`/api/v1/advisor`)

| Request | Purpose |
|---|---|
| `POST /runs` | Start. Body is the intelligence data request plus `question`, `forecast_months`, `constraints`. Returns at once. |
| `GET /runs/{id}` | Status, pending approvals, report. `?format=markdown` for the report. |
| `POST /runs/{id}/approvals` | `{"approver": "...", "decisions": [{"recommendation_id": "R0-1", "approved": true, "comment": ""}]}` |
| `POST /runs/{id}/retry` | Continue a failed run from its checkpoint. |

Statuses: `running`, `awaiting_approval`, `completed`, `failed`.

## Safeguards

- **Tools:** each node calls its engine functions itself and gives the model evidence items with ids. The model has no tool that calculates and does not choose which tools run.
- **Schemas:** every model reply must match a strict JSON schema, validated again locally.
- **Rule checks:** recommendations need existing evidence ids; digits in their text must appear in the cited evidence; a price change must cite an optimiser result; confidence cannot exceed the evidence.
- **Critic:** a second model call judges whether the evidence supports each remaining recommendation. It cannot overrule a rule check.
- **Analyst findings** get the citation and figure checks only, not the model critic.
- Numbers written as words are not caught by the figure check. Rule checks confirm that figures exist in the evidence, not that they are used correctly.
- **Approval:** every accepted recommendation needs a decision, except investigations that cite no actionable opportunity.

## Recovery

Model calls are retried up to 3 times per node for connection errors, rate limits, server errors and invalid output. State is checkpointed after each step (PostgreSQL; SQLite file for local use). Retrying a failed run repeats only unfinished nodes, and fails if the source files changed.

A run interrupted by a server crash stays `running` and has no automatic recovery. Runs execute as in-process background tasks.

## Data sent to Anthropic

Aggregated figures, product and segment names, column-level warnings and the question. Customer identifiers in evidence are replaced with aliases; the mapping stays in the report. Anything typed into the question is sent as written.

Approver names are self-declared until authentication exists.

## Evaluation

`backend/evals/critic_cases.json` holds labelled recommendations.

```bash
python -m advisor.evaluate          # rule checks, free
python -m advisor.evaluate --live   # includes the model critic, billed
```

The set is small and covers the critic only. It does not score analysis or strategy quality.
