# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

The venv is `.venv` (Python 3.12). Either activate it or call `.venv/bin/python` directly.

```bash
# The containers are NOT part of this repo - the compose file lives at
# ~/docker/postgres-pgadmin/docker-compose.yml, compose project "local-containers".
docker compose -f ~/docker/postgres-pgadmin/docker-compose.yml up -d postgres ollama
docker exec ollama ollama list          # llama3.1 must be present

python -m db.seed                       # DROPS and recreates loan_processing_db
python -m scripts.smoke_test            # the test suite - RESEEDS first
streamlit run ui/app.py                 # officer dashboard on :8501

python -m scripts.screen_once           # one hardcoded applicant, no DB and no Ollama needed
python -m scripts.screen_once 7         # application 7 from the database
```

**There is no pytest and no linter.** `scripts/smoke_test.py` is a plain script: numbered
test functions appending to a module-level `FAILURES` list, with `main()` reseeding and
calling them in order. To run one test:

```bash
.venv/bin/python -c "
from scripts import smoke_test as st
st.test_borderline_credit()
print('FAILURES:', st.FAILURES)"
```

A single test does **not** reseed. `test_officer_decisions` in particular leaves rows in
`officer_decisions` and marks applications `decided`; reseed before trusting a rerun.

To exercise the Streamlit app headlessly (it catches script errors that a plain HTTP 200
will not):

```bash
PYTHONPATH=. .venv/bin/python -c "
from streamlit.testing.v1 import AppTest
at = AppTest.from_file('ui/app.py', default_timeout=300); at.run()
print([e.value for e in at.exception])"
```

## Architecture

```
Application → planner → executor → validator → arbitration → END → officer decides
```

Four nodes, four edges, **no conditional edges and no cycles**. Source of truth:
[`graph/state.py`](graph/state.py) (state schema), [`graph/builder.py`](graph/builder.py)
(wiring).

### There is no checkpointer - on purpose

`build_graph()` calls `compile()` with no checkpointer. Screening is fast and deterministic
so caching buys nothing, and `agent_path` uses an **append reducer** — a served checkpoint
would replay it and report a doubled path. If you ever add one, that is the first thing that
will break.

The graph **ends** at arbitration. The officer's Approve / Override / Reject is handled by
the Streamlit layer and written to Postgres; it is not a node and there is no `interrupt()`.

### The LLM plans and explains. It never decides.

| Step | LLM role | Fallback |
|---|---|---|
| Planner | picks the checklist, writes a rationale | `DEFAULT_CHECKLIST` |
| Executor | none | — |
| Validator | writes `validation_notes` only | deterministic notes string |
| Arbitration | **none, and must stay that way** | — |

Two guardrails in `planner.py`: unknown check names are **dropped**, and missing mandatory
checks are **added back**. `plan_method` (`llm` / `llm_topped_up` / `default_fallback`)
records which happened and is surfaced in the UI. llama3.1 omits a rule often enough that
you will see `llm_topped_up` on a normal run — that is the guardrail working, not a bug.

**`validation_ok` is computed in code and the LLM must never set it.** It feeds the *first*
branch of arbitration, so a model able to move it would be a model able to move a lending
decision.

### Two invariants that will bite

**Arbitration's branch order IS the policy.** `not validation_ok` is checked *before*
`hard_fail`, because untrustworthy checks cannot be acted on in either direction. Reordering
those branches is a policy change, not a refactor.

**Missing data must never produce `hard_fail`.** `_missing()` in `rules/eligibility.py` sets
`soft_flag` instead, which is the only reason the all-data-absent application returns
`NEEDS_REVIEW` rather than `REJECT`. `skipped_reason` distinguishes `"missing_data"` (the
field was absent) from `"not_computable"` (present but unusable, e.g. zero income as a
divisor) — the Validator treats only the first as a possible Executor defect, and conflating
them would downgrade a zero-income `REJECT` into `NEEDS_REVIEW`.

### Adding a rule

Four edits, in order: a threshold in `config/rules.py`; a `check_*` function in
`rules/eligibility.py`; entries in `CHECK_REGISTRY`, `REQUIRED_FIELDS` and
`CHECK_DESCRIPTIONS`; then a seed fixture. `DEFAULT_CHECKLIST` derives from the registry, so
the Planner, the Validator's completeness assertion and the top-up logic all pick it up with
no further changes. `seed_data.validate()` will fail the seed until the fixtures agree.

### Seed data is validated before it is written

`db/seed_data.py` carries an `expect` field per row (fixture intent, never inserted), and
`validate()` runs the real rules over every row before `db.seed` touches Postgres. It also
asserts that the four isolation rows break **exactly one** hard rule each.

That last part is not paranoia: the rules interact. A low income also inflates the debt
ratio, and a large requested amount inflates the instalment inside that same ratio. Tuning
those four rows so exactly one rule fails took deliberate effort, and a careless edit will
silently break the smoke test's "reason names no OTHER rule" assertion.

`applications.recommendation` is **not** seeded — it starts NULL and is written at runtime by
`arbitration._persist()`, so screening is a genuine test rather than a read.

### The two decision tables must stay in step

`officer_decisions` is upserted (current decision, one row per application);
`screening_audit_log` is append-only (full history). `queries.record_officer_decision()`
writes both in one transaction and is the only function that may. Re-deciding replaces one
row and adds one row — the smoke test asserts exactly that, including that the superseded
action is still readable.

### Degraded mode: patch the right binding

Every module does `from config.settings import settings`, binding the object at import time.
Rebinding `config.settings.settings` does **not** reach them. The degraded-mode test patches
**`llm.ollama_client.settings`** specifically and calls `reset_llm()` to drop the cached
client. Getting this wrong makes the test pass while still hitting the live service.

Settings are read once at import, so **restart Streamlit after editing `.env`**.

### Streamlit reruns the whole script

Every interaction re-executes `ui/app.py`. Screening involves two LLM calls, so a completed
run is cached in `st.session_state[f"screening-{id}"]` and re-used until "Screen again" pops
it. The compiled graph is behind `@st.cache_resource`.

## Documentation

`BUILD_PHASES.pdf` is a plain-language summary of the six build phases for a non-technical
audience. It is generated by `scripts/make_phase_pdf.py`, which needs `reportlab` — installed
separately on purpose, since it is a documentation tool and not an app dependency.

## Non-goals

No real credit-bureau integration, no authentication, no document/KYC upload, no vector
search, and no LLM in the decision path. `employment_status` is captured and displayed but is
deliberately not a rule.
