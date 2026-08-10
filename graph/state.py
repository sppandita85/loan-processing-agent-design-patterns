"""Single source of truth for the LangGraph state schema.

A TypedDict (not Pydantic) so state stays a plain dict - easy to print, easy to assert on
in the smoke test, and easy to read on a projector.

`total=False` means every key is optional. That is deliberate: each node adds its own keys
as the application moves down the graph, so a state part-way through the run is legitimately
missing the keys that later nodes will produce. Read fields with `state.get(...)`.
"""
from __future__ import annotations

from typing import Annotated, Any, TypedDict


def _append(left: list[str] | None, right: list[str] | None) -> list[str]:
    """Reducer for agent_path: every node appends its own name rather than overwriting,
    so the finished state carries the exact route the application took through the graph.

    Without this reducer, LangGraph's default 'last write wins' would leave agent_path
    holding only the final node's name.
    """
    return (left or []) + (right or [])


class ScreeningState(TypedDict, total=False):
    # --- input (set before graph.invoke, from a DB row or a literal dict) ---
    # Any of the applicant fields may be None: real applications arrive incomplete, and
    # handling that is an explicit requirement. A missing field is never a rejection.
    application_id: int
    applicant_name: str
    income: float | None                # MONTHLY income. DTI compares a monthly EMI to it.
    employment_status: str | None
    existing_monthly_debt: float | None
    requested_amount: float | None
    credit_score: int | None

    # --- planner output ---
    checks_to_run: list[str]            # check names, all drawn from rules.eligibility
    plan_method: str                    # "llm" | "llm_topped_up" | "default_fallback"
    plan_notes: str                     # the planner's rationale, shown to the officer

    # --- executor output ---
    # One dict per check: name, label, passed, value, threshold, hard_fail, soft_flag, detail
    check_results: list[dict[str, Any]]

    # --- validator output ---
    validation_ok: bool                 # computed in CODE, never by the LLM
    # One dict per assertion the validator made: name, label, passed, detail.
    validation_checks: list[dict[str, Any]]
    validation_notes: str               # prose explanation (LLM, or a deterministic fallback)

    # --- arbitration output ---
    recommendation: str                 # "APPROVE" | "REJECT" | "NEEDS_REVIEW"
    reason: str                         # why - shown verbatim to the loan officer
    decision_branch: str                # which rung of the if-ladder fired

    # --- bookkeeping ---
    agent_path: Annotated[list[str], _append]
