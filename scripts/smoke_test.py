"""End-to-end smoke test - this project's test suite.

Reseeds the database, drives the seeded applications through the graph, and asserts the
rules, the reasons, the officer write paths and the audit trail all behave. Finishes by
pointing Ollama at a dead port to prove the pipeline degrades rather than breaks.

Usage: python -m scripts.smoke_test
Exits 0 and prints SMOKE TEST PASSED on success; exits 1 with a list of failures otherwise.
"""
from __future__ import annotations

import logging
import sys

from db import queries, seed, seed_data as sd
from db.connection import get_conn
from graph.builder import build_graph
from graph.initial_state import build_initial_state

# The degraded-mode test deliberately makes Ollama unreachable, and the resulting connection
# stack traces are expected noise that would bury the actual results.
logging.disable(logging.CRITICAL)

FAILURES: list[str] = []
_GRAPH = None


def check(condition: bool, label: str, detail: str = "") -> bool:
    if condition:
        print(f"  PASS  {label}")
    else:
        print(f"  FAIL  {label}" + (f"\n          {detail}" if detail else ""))
        FAILURES.append(label + (f" :: {detail}" if detail else ""))
    return bool(condition)


def get_graph():
    global _GRAPH
    if _GRAPH is None:
        _GRAPH = build_graph()
    return _GRAPH


def application_by_name(name: str) -> dict:
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM applications WHERE applicant_name = %s", (name,))
            row = cur.fetchone()
    if row is None:
        raise AssertionError(f"Seed application not found: {name!r}")
    return dict(row)


def screen(name: str) -> dict:
    return get_graph().invoke(build_initial_state(application_by_name(name)))


# ---------------------------------------------------------------------------
def test_clear_approval() -> None:
    print("\n[1] An application that passes every rule")
    state = screen(sd.CLEAR_APPROVE)

    check(state.get("recommendation") == "APPROVE",
          "recommended APPROVE", f"got {state.get('recommendation')!r}: {state.get('reason')!r}")
    check(len(state.get("check_results") or []) == 4, "all four checks ran",
          str([r["name"] for r in state.get("check_results") or []]))
    check(all(r["passed"] for r in state["check_results"]), "every check passed")
    check(state.get("validation_ok") is True, "validation passed",
          str(state.get("validation_notes")))


def test_agent_path() -> None:
    print("\n[2] The four agents run in order")
    state = screen(sd.CLEAR_APPROVE)
    check(state.get("agent_path") == ["planner", "executor", "validator", "arbitration"],
          "agent_path is planner -> executor -> validator -> arbitration",
          str(state.get("agent_path")))


def test_hard_rules_in_isolation() -> None:
    """Each hard rule broken on its own must reject, and name ITS OWN rule in the reason.

    The "and no other rule" half matters: the rules interact (a low income also inflates
    the debt ratio), so without it a fixture that happens to break two rules would still
    pass this test and hide the fact that the reason text is wrong.
    """
    print("\n[3] Each hard rule, failed in isolation")
    cases = [
        (sd.FAILS_INCOME_ONLY, "Minimum income"),
        (sd.FAILS_DTI_ONLY, "Debt-to-income"),
        (sd.FAILS_CREDIT_ONLY, "Credit score"),
        (sd.FAILS_AMOUNT_ONLY, "Requested amount"),
    ]
    all_labels = {label for _, label in cases}

    for name, label in cases:
        state = screen(name)
        reason = state.get("reason", "")
        check(state.get("recommendation") == "REJECT", f"{name}: REJECT",
              f"got {state.get('recommendation')!r}")
        # The reason opens with "Hard rule failed (<labels>)"; the other rules' labels must
        # not appear there, though their names may recur later in the summary text.
        named = reason.split(")")[0]
        check(label in named, f"{name}: reason names '{label}'", reason[:160])
        check(not (all_labels - {label}) & set(
                  other for other in all_labels if other in named),
              f"{name}: reason names no OTHER rule", named)


def test_borderline_credit() -> None:
    print("\n[4] A borderline credit score is referred, not rejected")
    state = screen(sd.BORDERLINE_CREDIT)
    check(state.get("recommendation") == "NEEDS_REVIEW", "recommended NEEDS_REVIEW",
          f"got {state.get('recommendation')!r}: {state.get('reason')!r}")

    credit = next(r for r in state["check_results"] if r["name"] == "credit_score")
    check(credit["hard_fail"] is False and credit["soft_flag"] is True,
          "credit check raised a soft flag and no hard failure", str(credit))
    check(credit["passed"] is True,
          "the score still cleared the hard minimum", str(credit["value"]))


def test_missing_data_is_never_rejected() -> None:
    """The defining safety property: a gap in the data is never a reason to decline."""
    print("\n[5] Missing data goes to a human, never to a rejection")
    for name in (sd.MISSING_SOME_DATA, sd.ALL_DATA_ABSENT):
        state = screen(name)
        check(state.get("recommendation") == "NEEDS_REVIEW", f"{name}: NEEDS_REVIEW",
              f"got {state.get('recommendation')!r}: {state.get('reason')!r}")
        check(state.get("recommendation") != "REJECT", f"{name}: NOT rejected")

    # An incomplete application is not a broken screening - validation must still pass.
    state = screen(sd.ALL_DATA_ABSENT)
    check(state.get("validation_ok") is True,
          "an empty application is still a SOUND screening", str(state.get("validation_notes")))


def test_recommendation_persisted() -> None:
    print("\n[6] The recommendation is written back to the database")
    row = application_by_name(sd.FAILS_CREDIT_ONLY)
    state = screen(sd.FAILS_CREDIT_ONLY)
    stored = queries.get_application(row["application_id"])

    check(stored["recommendation"] == state["recommendation"],
          "applications.recommendation matches the run",
          f"stored {stored['recommendation']!r} vs {state['recommendation']!r}")
    check(stored["status"] == "screened", "status advanced to 'screened'",
          str(stored["status"]))
    check(any(entry["action"] == "screened"
              for entry in queries.list_audit_log(row["application_id"])),
          "screening was written to the audit log")


def test_officer_decisions() -> None:
    print("\n[7] Officer decisions: approve, override, and re-deciding")
    approved = application_by_name(sd.CLEAR_APPROVE)["application_id"]
    referred = application_by_name(sd.BORDERLINE_CREDIT)["application_id"]

    queries.record_officer_decision(approved, "APPROVE", "approved", "APPROVE",
                                    "Agreed with the recommendation.")
    decision = queries.get_decision(approved)
    check(decision["officer_action"] == "approved" and decision["final_decision"] == "APPROVE",
          "approve wrote officer_decisions", str(decision))
    check(queries.get_application(approved)["status"] == "decided",
          "application marked decided")
    check(any(entry["action"] == "approved" for entry in queries.list_audit_log(approved)),
          "approve appended an audit row")

    # Override: the officer approves an application the agent referred.
    queries.record_officer_decision(referred, "NEEDS_REVIEW", "overridden", "APPROVE",
                                    "Long-standing customer, verified separately.")
    decision = queries.get_decision(referred)
    check(decision["officer_action"] == "overridden" and decision["final_decision"] == "APPROVE",
          "override wrote officer_decisions", str(decision))
    check(decision["recommendation"] == "NEEDS_REVIEW",
          "override kept what the agent had recommended", str(decision["recommendation"]))
    check(decision["note"] is not None, "override stored the officer's reason")
    check(any(entry["action"] == "overridden" for entry in queries.list_audit_log(referred)),
          "override appended an audit row")

    # Re-deciding must REPLACE the decision but ADD to the history.
    before = len(queries.list_audit_log(referred))
    queries.record_officer_decision(referred, "NEEDS_REVIEW", "rejected", "REJECT",
                                    "New information received.")
    after = queries.list_audit_log(referred)
    current = queries.get_decision(referred)

    check(current["final_decision"] == "REJECT" and current["officer_action"] == "rejected",
          "re-deciding upserted officer_decisions", str(current))
    check(len(after) == before + 1, "re-deciding appended one audit row",
          f"{before} -> {len(after)}")
    check([entry["action"] for entry in after].count("overridden") == 1,
          "the superseded override is STILL in the audit log",
          str([entry["action"] for entry in after]))

    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT count(*) AS n FROM officer_decisions WHERE application_id = %s",
                        (referred,))
            rows = cur.fetchone()["n"]
    check(rows == 1, "officer_decisions still holds exactly one row for it", str(rows))


def test_degraded_mode() -> None:
    """Ollama unreachable: the run must complete AND reach the identical recommendation.

    This is the strongest claim the project makes. The rules are deterministic code, so a
    language model that is switched off entirely cannot change a lending decision - it can
    only make the explanations plainer.
    """
    print("\n[8] Degraded mode - the language model is unreachable")
    import llm.ollama_client as ollama_module

    names = [sd.CLEAR_APPROVE, sd.FAILS_DTI_ONLY, sd.BORDERLINE_CREDIT, sd.ALL_DATA_ABSENT]
    healthy = {name: screen(name)["recommendation"] for name in names}

    original = ollama_module.settings
    # Port 1 is reserved and never listens, so the client fails fast instead of hanging.
    dead = type(original)(**{**original.__dict__,
                             "ollama_host": "http://localhost:1", "ollama_timeout_s": 2.0})
    # Patch the binding inside llm.ollama_client SPECIFICALLY. Every module does
    # `from config.settings import settings`, so each holds its own reference to the
    # original object - rebinding config.settings.settings would leave the client happily
    # using the real host and make this whole test silently vacuous.
    ollama_module.settings = dead
    ollama_module.reset_llm()

    try:
        for name in names:
            state = screen(name)
            check(state.get("plan_method") == "default_fallback",
                  f"{name}: planner fell back to the default checklist",
                  str(state.get("plan_method")))
            check(state.get("recommendation") == healthy[name],
                  f"{name}: recommendation UNCHANGED ({healthy[name]})",
                  f"degraded gave {state.get('recommendation')!r}")
            check(state.get("agent_path") == ["planner", "executor", "validator", "arbitration"],
                  f"{name}: all four agents still ran", str(state.get("agent_path")))
        check(bool(state.get("validation_notes")),
              "validator still produced notes without the model",
              str(state.get("validation_notes"))[:120])
    finally:
        ollama_module.settings = original
        ollama_module.reset_llm()


def main() -> int:
    print("=" * 72)
    print("Loan Application Screener - smoke test")
    print("=" * 72)

    print("\n[0] Reseeding the database")
    seed.main()

    test_clear_approval()
    test_agent_path()
    test_hard_rules_in_isolation()
    test_borderline_credit()
    test_missing_data_is_never_rejected()
    test_recommendation_persisted()
    test_officer_decisions()
    test_degraded_mode()

    print("\n" + "=" * 72)
    if FAILURES:
        print(f"SMOKE TEST FAILED - {len(FAILURES)} check(s) failed:")
        for failure in FAILURES:
            print(f"  - {failure}")
        return 1
    print("SMOKE TEST PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
