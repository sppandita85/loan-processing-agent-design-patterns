"""Agent 2 - Executor.

Runs each check the Planner asked for and records the outcome WITH the actual value, so the
officer sees the arithmetic rather than a bare verdict.

Pure code, no LLM. A model must never be the thing that decides whether a rule passed - and
because this node is deterministic, the same application always produces the same results,
which is what lets the smoke test assert that an unreachable Ollama cannot change a decision.
"""
from __future__ import annotations

import logging

from graph.state import ScreeningState
from rules.eligibility import CHECK_REGISTRY

logger = logging.getLogger(__name__)


def executor(state: ScreeningState) -> dict:
    results = []
    for name in state.get("checks_to_run") or []:
        check = CHECK_REGISTRY.get(name)
        if check is None:
            # The Planner is an LLM (Phase 3) and may hallucinate a rule this bank does not
            # have. Skip it rather than raising: an invented name must not be able to crash
            # a screening run. The gap this leaves is not silent - the Validator compares
            # what ran against the mandatory set and fails validation if anything is short.
            logger.warning("Planner asked for unknown check %r; skipping it.", name)
            continue
        results.append(check(state))

    return {
        "check_results": results,
        "agent_path": ["executor"],
    }
