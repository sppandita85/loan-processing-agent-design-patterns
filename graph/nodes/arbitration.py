"""Agent 4 - Arbitration.

Combines the check results into ONE recommendation.

This is deliberately the least clever file in the project. It is plain `if` logic, it makes
no LLM call, and it never will. Given the same check results it returns the same
recommendation every single time - which is what lets the smoke test assert that pointing
Ollama at a dead port does not change a single decision.

The ladder, in order:

    not validation_ok  -> NEEDS_REVIEW   the checks cannot be trusted; a human looks
    any hard_fail      -> REJECT         a hard rule was broken
    any soft_flag      -> NEEDS_REVIEW   borderline, or a check could not run
    all passed         -> APPROVE
    otherwise          -> NEEDS_REVIEW   defensive: never fall through to an approval

ORDER IS THE POLICY. Validation is checked FIRST, before hard failures, because if the
checks themselves are unreliable then acting on them automatically is wrong in *either*
direction - you can no more reject on a bad check than approve on one. Moving that branch
below the hard-fail branch is a real policy change, not a refactor.

The graph ENDS here. Arbitration recommends; the human loan officer decides.
"""
from __future__ import annotations

import logging

from graph.state import ScreeningState

logger = logging.getLogger(__name__)

APPROVE = "APPROVE"
REJECT = "REJECT"
NEEDS_REVIEW = "NEEDS_REVIEW"


def _summarise(results: list[dict]) -> str:
    """Joins each result's one-line detail, so `reason` names the actual values involved."""
    return " ".join(result["detail"] for result in results)


def _persist(application_id: int | None, recommendation: str, reason: str) -> None:
    """Records the recommendation against the application row, best-effort.

    Deliberately swallows every failure. The recommendation is already decided and is being
    returned in state either way, so a database hiccup must not lose it or fail the run.
    This also lets the graph run with no database at all, which is how
    `scripts/screen_once.py` demonstrates the pipeline.

    Kept as a separate function so the decision ladder above stays free of side effects.
    """
    if not application_id:
        return
    try:
        from db.queries import save_recommendation

        save_recommendation(application_id, recommendation, reason)
    except Exception:
        logger.warning("Could not persist the recommendation for application %s.",
                       application_id, exc_info=True)


def arbitration(state: ScreeningState) -> dict:
    results = state.get("check_results") or []

    if not state.get("validation_ok", False):
        branch = "validation_failed"
        recommendation = NEEDS_REVIEW
        reason = (
            "The screening could not be verified as sound, so it has not been acted on "
            f"automatically. {state.get('validation_notes', '')}".strip()
        )

    elif not results:
        # No checks ran at all. Distinct from "checks ran and passed" - never approve it.
        branch = "no_checks_ran"
        recommendation = NEEDS_REVIEW
        reason = "No eligibility checks were run, so there is nothing to base a decision on."

    elif hard_failures := [r for r in results if r["hard_fail"]]:
        branch = "hard_rule_failed"
        recommendation = REJECT
        rules = ", ".join(r["label"] for r in hard_failures)
        reason = f"Hard rule failed ({rules}). {_summarise(hard_failures)}"

    elif soft_flags := [r for r in results if r["soft_flag"]]:
        branch = "soft_flag_raised"
        recommendation = NEEDS_REVIEW
        rules = ", ".join(r["label"] for r in soft_flags)
        reason = f"Referred for review ({rules}). {_summarise(soft_flags)}"

    elif all(r["passed"] for r in results):
        branch = "all_passed"
        recommendation = APPROVE
        reason = f"All {len(results)} eligibility checks passed. {_summarise(results)}"

    else:
        # Unreachable today: a result that failed without setting hard_fail or soft_flag.
        # Kept so that adding a check with a new outcome shape cannot accidentally approve.
        branch = "unflagged_failure"
        recommendation = NEEDS_REVIEW
        reason = "At least one check did not pass but raised no flag. Referred for review."

    _persist(state.get("application_id"), recommendation, reason)

    return {
        "recommendation": recommendation,
        "reason": reason,
        # Which rung of the ladder fired. Recorded so the UI can show the officer the exact
        # branch taken, rather than leaving them to infer it from the recommendation.
        "decision_branch": branch,
        "agent_path": ["arbitration"],
    }
