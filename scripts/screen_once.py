"""Screens ONE application and prints the result - the quickest way to watch the graph run.

Usage:
    python -m scripts.screen_once          # the hardcoded application below, no database
    python -m scripts.screen_once 7        # application 7 from the database

The no-argument form deliberately needs neither Postgres nor Ollama, so the pipeline can
always be demonstrated even when nothing else is running.
"""
from __future__ import annotations

import sys

from graph.builder import build_graph
from graph.initial_state import build_initial_state

# A straightforward applicant who should clear every rule once Phase 2 lands:
# monthly income 60,000; EMI on 200,000 over 60 months is 3,333; DTI = (8,000 + 3,333) / 60,000
# = 18.9%, comfortably under the 40% ceiling.
HARDCODED_APPLICATION = {
    "application_id": 0,
    "applicant_name": "Ananya Sharma",
    "income": 60_000,
    "employment_status": "salaried",
    "existing_monthly_debt": 8_000,
    "requested_amount": 200_000,
    "credit_score": 745,
}


def print_result(state: dict) -> None:
    print("=" * 72)
    print(f"Application {state.get('application_id')} - {state.get('applicant_name')}")
    print("=" * 72)

    print("\nAgent path:")
    print("  " + " -> ".join(state.get("agent_path", [])))

    print(f"\nPlanner    ({state.get('plan_method')})")
    print(f"  checks_to_run : {state.get('checks_to_run')}")
    print(f"  notes         : {state.get('plan_notes')}")

    print("\nExecutor")
    results = state.get("check_results") or []
    if not results:
        print("  (no check results yet)")
    for result in results:
        verdict = "PASS" if result["passed"] else "FAIL"
        badge = " [HARD]" if result.get("hard_fail") else (" [SOFT]" if result.get("soft_flag") else "")
        print(f"  {verdict}{badge:7} {result['label']}: {result['detail']}")

    print(f"\nValidator  (validation_ok={state.get('validation_ok')})")
    print(f"  notes         : {state.get('validation_notes')}")

    print("\nArbitration")
    print(f"  RECOMMENDATION: {state.get('recommendation')}")
    print(f"  reason        : {state.get('reason')}")
    print("\nThis is a recommendation only - a loan officer makes the final decision.")


def main(argv: list[str]) -> int:
    if argv:
        from db.connection import DatabaseUnavailable
        from db.queries import get_application

        try:
            row = get_application(int(argv[0]))
        except DatabaseUnavailable as exc:
            print(f"ERROR: {exc}")
            return 1
        if row is None:
            print(f"No application with id {argv[0]}. Has `python -m db.seed` been run?")
            return 1
        application = row
    else:
        application = HARDCODED_APPLICATION

    state = build_graph().invoke(build_initial_state(application))
    print_result(state)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
