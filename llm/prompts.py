"""Prompts for the two LLM steps: the Planner's checklist and the Validator's notes.

Both prompts are written to a strict rule: the model is never shown a threshold and is never
asked for a pass, a fail, or a recommendation. It selects work to do, and it explains work
already done. The numbers live in config/rules.py and are applied by rules/eligibility.py.
"""
from __future__ import annotations

import json
from typing import Any, Mapping

from rules.eligibility import CHECK_DESCRIPTIONS

# --- Planner ---------------------------------------------------------------------------

PLANNER_SYSTEM_PROMPT = """You are the planning step of a loan application screener.

Your only job is to decide WHICH eligibility checks should run for an application. You do
not evaluate anything: you never decide pass or fail, you never approve or reject, and you
are not told the bank's thresholds.

Choose only from the check names given to you. Do not invent new names.

Respond with a single JSON object and nothing else:

{"checks_to_run": ["<name>", ...], "rationale": "<one sentence>"}

The rationale is shown to a human loan officer, so keep it to one plain sentence about why
this checklist suits this application."""


def _describe_field(value: Any) -> str:
    return "not provided" if value is None else str(value)


def build_planner_prompt(application: Mapping[str, Any]) -> str:
    """The user turn: the available checks, then the application to plan for."""
    catalogue = "\n".join(
        f"  - {name}: {description}" for name, description in CHECK_DESCRIPTIONS.items()
    )
    return f"""Available checks:
{catalogue}

Loan application:
  applicant name        : {_describe_field(application.get("applicant_name"))}
  monthly income        : {_describe_field(application.get("income"))}
  employment status     : {_describe_field(application.get("employment_status"))}
  existing monthly debt : {_describe_field(application.get("existing_monthly_debt"))}
  requested amount      : {_describe_field(application.get("requested_amount"))}
  credit score          : {_describe_field(application.get("credit_score"))}

Which checks should run? Respond with JSON only."""


# --- Validator -------------------------------------------------------------------------

VALIDATOR_SYSTEM_PROMPT = """You are the validation step of a loan application screener.

"Sound" describes the SCREENING PROCESS, not the application. A screening is SOUND when
every required check ran, ran on the data available, and was calculated correctly. A sound
screening can still belong to a weak application that will be declined, and a check that
could not run because the applicant simply did not supply that figure is normal and does
NOT make the screening unsound.

The verdict has ALREADY been decided by deterministic code and is given to you. Do not
question it, do not recompute it, do not hedge against it, and do not offer any opinion on
whether the loan should be granted - a different step decides that.

Your only job is to explain the verdict to a human loan officer in plain English: whether
the screening itself can be relied on, and if not, what went wrong with it.

Respond with a single JSON object and nothing else:

{"notes": "<one to three sentences>"}"""


def build_validator_prompt(
    application: Mapping[str, Any],
    check_results: list[dict],
    validation_ok: bool,
    findings: list[str],
) -> str:
    """The user turn: what ran, what the code concluded, and why."""
    ran = "\n".join(
        f"  - {result['label']}: {result['detail']}" for result in check_results
    ) or "  (no checks ran)"

    problems = "\n".join(f"  - {finding}" for finding in findings) or "  (none)"

    return f"""Application under screening:
{json.dumps({k: application.get(k) for k in
             ("applicant_name", "income", "employment_status", "existing_monthly_debt",
              "requested_amount", "credit_score")}, indent=2, default=str)}

Checks that ran:
{ran}

Deterministic soundness verdict: {"SOUND" if validation_ok else "NOT SOUND"}

Problems the code found:
{problems}

Explain this verdict to the loan officer. Respond with JSON only."""
