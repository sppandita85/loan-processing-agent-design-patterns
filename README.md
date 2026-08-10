# Loan Application Screener

A multi-agent loan screener built with **LangGraph**, a local **Ollama / llama3.1** model,
**Postgres** and **Streamlit**. An application is checked against the bank's eligibility
rules and the system produces a **recommendation** — `APPROVE`, `REJECT` or `NEEDS_REVIEW` —
for a human loan officer to finalise.

**The agent recommends. It never decides.** A loan officer always has the last word, and the
screen shows every check, every figure and every threshold behind the suggestion.

This is a **training project** for an Agentic AI course. It is written for reading aloud in a
classroom: obvious agent boundaries, plain `if` logic where the decision is made, and
comments that explain *why* rather than *what*.

---

## Quick start

Needs the shared local containers (`postgres` on 5432, `ollama` on 11434):

```bash
docker compose -f ~/docker/postgres-pgadmin/docker-compose.yml up -d postgres ollama
docker exec ollama ollama list          # llama3.1 must be present
```

Then:

```bash
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env

.venv/bin/python -m db.seed              # creates loan_processing_db, loads 15 applications
.venv/bin/python -m scripts.smoke_test   # prints SMOKE TEST PASSED
.venv/bin/streamlit run ui/app.py        # officer dashboard on :8501
```

Watch a single screening run in the terminal:

```bash
.venv/bin/python -m scripts.screen_once      # a hardcoded applicant; needs no services
.venv/bin/python -m scripts.screen_once 7    # application 7 from the database
```

---

## The pattern: Planner / Executor / Validator / Arbitration

```
Application → Planner → Executor → Validator → Arbitration → END → human officer decides
```

| Agent | Job | Uses the LLM? |
|---|---|---|
| **Planner** | Decides *which* checks to run. Makes the to-do list; ticks nothing off. | **Yes** |
| **Executor** | Runs each check, recording the real values alongside pass/fail. | No |
| **Validator** | Confirms the screening is sound: complete, on present data, correctly calculated. | Partly — see below |
| **Arbitration** | Combines the results into one recommendation. Plain `if` logic. | **No, and never** |

Four nodes, four edges, no branches and no cycles — see [graph/builder.py](graph/builder.py).
The graph deliberately **ends** at arbitration: the officer's Approve / Override / Reject is
handled by the Streamlit layer, not by a node.

### Where the LLM is allowed to matter

The model **plans** the checklist and **explains** the outcome in readable English. It is
never shown a threshold, never judges whether a rule passed, and never picks the
recommendation. Two guardrails sit between it and the pipeline:

- a check name it invents is **dropped** (it may only choose from the registry);
- a mandatory check it forgets is **added back**, and `plan_method` records that it happened.

`plan_method` is one of `llm`, `llm_topped_up` or `default_fallback`, and is shown on screen —
so the officer sees what the model actually contributed. In practice llama3.1 drops a rule
fairly often, and the UI says so rather than hiding it.

In the Validator, `validation_ok` is computed **entirely in code**. The model only writes the
prose in `validation_notes`. A compliance gate decided by a local language model would be
neither auditable nor reproducible.

---

## The eligibility rules

Thresholds live alone in [config/rules.py](config/rules.py) — numbers only, no logic, so the
policy can be changed without touching code. They are applied in
[rules/eligibility.py](rules/eligibility.py).

| Rule | Threshold | Type |
|---|---|---|
| Minimum income | ≥ 15,000 **per month** | hard → `REJECT` |
| Debt-to-income | (existing debt + estimated EMI) / income ≤ 40% | hard → `REJECT` |
| Credit score | ≥ 650 | hard → `REJECT` |
| Credit score | 650–680 | soft → `NEEDS_REVIEW` |
| Requested amount | ≤ 250,000 | hard → `REJECT` |

`income` is **monthly** — DTI compares a monthly instalment against it. The new loan's EMI is
estimated crudely as `requested_amount / 60`, with no interest, so the arithmetic stays
verifiable in your head.

### Arbitration, in full

```python
if not validation_ok:  NEEDS_REVIEW   # the checks can't be trusted; a human looks
elif any hard_fail:    REJECT
elif any soft_flag:    NEEDS_REVIEW
elif all passed:       APPROVE
else:                  NEEDS_REVIEW   # defensive: never fall through to an approval
```

**The order is the policy.** Validation is checked first because if the checks themselves are
unreliable, acting on them automatically is wrong in *either* direction.

### Missing data never rejects

A check whose input is absent returns `soft_flag`, never `hard_fail`. An application with
nothing filled in comes back `NEEDS_REVIEW`, never `REJECT` — you do not decline someone
because a number never reached the database. The smoke test asserts this directly.

---

## Human in the loop

The officer sees the recommendation, the reasons, and a row per check showing the applicant's
actual figure against the rule. They can then:

- **Approve** — agree with the recommendation;
- **Reject** — decline the loan;
- **Override** — decide against the recommendation, which **requires a written reason**.

A `NEEDS_REVIEW` case has no "agree" button by design: it was referred *to* the officer, so
they must actively choose.

Decisions are written to two tables. `officer_decisions` is **upserted** and holds only the
current decision; `screening_audit_log` is **append-only** and keeps every decision ever made,
including superseded ones. Re-deciding an application replaces one row and adds one row.

---

## Degrading rather than crashing

| Failure | What happens |
|---|---|
| Ollama unreachable | Planner uses the default checklist; Validator writes deterministic notes. **Recommendations are identical.** |
| Ollama hangs | Hard timeout (`OLLAMA_TIMEOUT_S`) fires, then the same fallback. |
| Postgres down | `DatabaseUnavailable` with a sentence naming the service and the fix, not a stack trace. |
| Model invents a rule | Dropped, and logged. |
| Model forgets a rule | Added back, and reported as `llm_topped_up`. |

The smoke test proves the strongest of these: with Ollama pointed at a dead port, every
recommendation is **unchanged**.

---

## Layout

```
config/rules.py         the thresholds - numbers only
config/settings.py      typed settings from .env
rules/eligibility.py    the four checks + CHECK_REGISTRY
graph/state.py          the shared state passed between agents
graph/builder.py        the wiring
graph/nodes/            planner / executor / validator / arbitration
llm/                    Ollama client, tolerant JSON parsing, prompts
db/                     schema, seed data, queries
ui/                     Streamlit dashboard
scripts/                screen_once.py, smoke_test.py
```

## Non-goals

No real credit-bureau integration, no authentication, no document or KYC upload, no vector
search — and no LLM anywhere in the decision path. `employment_status` is captured and shown
but is deliberately **not** a rule; it is a useful prompt for discussing what belongs in code
versus what belongs in a model.
