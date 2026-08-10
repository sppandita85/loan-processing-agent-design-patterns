"""Agent 3 - Validator.

Confirms the screening is trustworthy BEFORE anything acts on it. It does not re-decide the
loan; it decides whether the work done so far can be relied on at all.

THE SPLIT THAT MATTERS:

    validation_ok    computed entirely in CODE, from the three assertions below
    validation_notes written by the LLM (or a deterministic string when it is unreachable)

The model narrates the verdict; it never sets it. A compliance gate decided by a local
language model would be neither auditable nor reproducible - and because `validation_ok`
feeds the first branch of Arbitration, letting a model move it would let a model change a
lending decision.

The three assertions:

  1. COMPLETE      - every mandatory check appears in the results. Catches a Planner that
                     dropped a rule, or an Executor that skipped one.
  2. PRESENT DATA  - no check reported "missing_data" while the fields it needed were
                     actually there. That combination means the run failed to read data it
                     had, which is a defect rather than an incomplete application.
  3. RECOMPUTED    - the debt-to-income figure is recalculated from the application and
                     compared to what the Executor recorded. Catches arithmetic that no
                     longer matches its inputs, i.e. a stale result.

A genuinely incomplete application is NOT a validation failure - assertion 2 passes, the
checks raise their own soft flags, and Arbitration routes it to NEEDS_REVIEW on that basis.
"""
from __future__ import annotations

import logging

from langchain_core.messages import HumanMessage, SystemMessage

from graph.state import ScreeningState
from llm.json_parsing import extract_json
from llm.ollama_client import get_llm
from llm.prompts import VALIDATOR_SYSTEM_PROMPT, build_validator_prompt
from rules.eligibility import DEFAULT_CHECKLIST, REQUIRED_FIELDS, compute_dti

logger = logging.getLogger(__name__)

# The DTI recomputation compares two floats. This tolerance absorbs ordinary floating-point
# noise while still catching a value that was computed from different inputs.
DTI_TOLERANCE = 1e-9


def _assess(state: ScreeningState) -> list[dict]:
    """Runs the three assertions, returning one result dict each.

    Every assertion reports itself whether it passed or failed, so the officer's screen can
    show what the Validator actually examined rather than only its final verdict.
    """
    results = state.get("check_results") or []
    by_name = {result["name"]: result for result in results}
    assessments: list[dict] = []

    # 1. Complete.
    missing = [name for name in DEFAULT_CHECKLIST if name not in by_name]
    assessments.append({
        "name": "completeness",
        "label": "Every required rule ran",
        "passed": not missing,
        "detail": (
            f"All {len(DEFAULT_CHECKLIST)} required rules produced a result."
            if not missing else
            "These mandatory rules did not run: " + ", ".join(missing) + "."
        ),
    })

    # 2. Ran on data that was present.
    wrongly_skipped, genuinely_absent = [], []
    for name, result in by_name.items():
        if result.get("skipped_reason") != "missing_data":
            continue
        needed = REQUIRED_FIELDS.get(name, ())
        if needed and all(state.get(field) is not None for field in needed):
            wrongly_skipped.append(f"{name} (had {', '.join(needed)})")
        else:
            genuinely_absent.append(name)
    assessments.append({
        "name": "data_presence",
        "label": "Each rule used the data that was available",
        "passed": not wrongly_skipped,
        "detail": (
            "Skipped despite the data being present: " + "; ".join(wrongly_skipped) + "."
            if wrongly_skipped else
            f"{len(genuinely_absent)} rule(s) could not run because the applicant did not "
            "supply those figures. That is expected and does not make the screening unsound."
            if genuinely_absent else
            "Every rule ran on figures supplied with the application."
        ),
    })

    # 3. Rules applied correctly - independently recompute the one real calculation.
    dti = by_name.get("debt_to_income")
    income, debt = state.get("income"), state.get("existing_monthly_debt")
    requested = state.get("requested_amount")
    if dti is None or dti.get("value") is None:
        assessments.append({
            "name": "recomputation",
            "label": "The debt-to-income calculation reproduces",
            "passed": True,
            "detail": "No ratio was calculated, so there was nothing to reproduce.",
        })
    elif None not in (income, debt, requested) and income > 0:
        expected = compute_dti(income, debt, requested)
        matches = abs(expected - dti["value"]) <= DTI_TOLERANCE
        assessments.append({
            "name": "recomputation",
            "label": "The debt-to-income calculation reproduces",
            "passed": matches,
            "detail": (
                f"Recomputed independently as {expected:.2%}, matching the recorded figure."
                if matches else
                f"Recorded as {dti['value']:.2%} but recomputing from the application gives "
                f"{expected:.2%}. The result is stale."
            ),
        })
    else:
        assessments.append({
            "name": "recomputation",
            "label": "The debt-to-income calculation reproduces",
            "passed": False,
            "detail": "A ratio was recorded that cannot be reproduced from the "
                      "application's current figures.",
        })

    return assessments


def _deterministic_notes(validation_ok: bool, findings: list[str], checks_run: int) -> str:
    """Used when Ollama is unreachable, so the officer still gets a readable explanation."""
    if validation_ok:
        return (
            f"All {checks_run} required checks ran on the data provided, and the "
            "debt-to-income calculation was reproduced successfully."
        )
    return "The screening could not be verified: " + " ".join(findings)


def _notes_with_llm(state: ScreeningState, validation_ok: bool, findings: list[str]) -> str | None:
    try:
        response = get_llm().invoke([
            SystemMessage(content=VALIDATOR_SYSTEM_PROMPT),
            HumanMessage(content=build_validator_prompt(
                state, state.get("check_results") or [], validation_ok, findings,
            )),
        ])
        parsed = extract_json(response.content)
    except Exception:
        logger.warning("Ollama call failed during validation; using deterministic notes.",
                       exc_info=True)
        return None

    notes = str((parsed or {}).get("notes") or "").strip()
    return notes or None


def validator(state: ScreeningState) -> dict:
    assessments = _assess(state)
    validation_ok = all(assessment["passed"] for assessment in assessments)
    findings = [a["detail"] for a in assessments if not a["passed"]]

    notes = _notes_with_llm(state, validation_ok, findings)
    if notes is None:
        notes = _deterministic_notes(
            validation_ok, findings, len(state.get("check_results") or [])
        )

    return {
        "validation_ok": validation_ok,
        "validation_checks": assessments,
        "validation_notes": notes,
        "agent_path": ["validator"],
    }
