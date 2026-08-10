"""Agent 1 - Planner.

Reads the application and decides WHICH eligibility checks to run. It plans; it does not
evaluate. The LLM never sees a threshold and never produces a pass or a fail.

Two guardrails sit between the model and the checklist it produces:

  1. Names it invents are DROPPED. It may only pick from CHECK_REGISTRY, so a hallucinated
     rule cannot enter the pipeline.
  2. Mandatory names it omits are ADDED BACK. Every rule applies to every application here,
     so a model that forgets one must not be able to silently skip a rule.

`plan_method` records which of those happened, so the officer can see what the model actually
contributed rather than being shown a checklist that looks authoritative either way:

    "llm"               the model returned exactly the right set
    "llm_topped_up"     the model returned a partial set; the rest was added back
    "default_fallback"  the model was unreachable or unusable; the full default was used

Because the top-up guarantees a complete checklist, an unreachable Ollama changes the
`plan_method` label and the notes - never the recommendation.
"""
from __future__ import annotations

import logging

from langchain_core.messages import HumanMessage, SystemMessage

from graph.state import ScreeningState
from llm.json_parsing import extract_json
from llm.ollama_client import get_llm
from llm.prompts import PLANNER_SYSTEM_PROMPT, build_planner_prompt
from rules.eligibility import CHECK_REGISTRY, DEFAULT_CHECKLIST

logger = logging.getLogger(__name__)

FALLBACK_NOTES = (
    "The planning model was unavailable, so the standard checklist was used. "
    "Screening is unaffected: the same rules run either way."
)


def _plan_with_llm(state: ScreeningState) -> dict | None:
    """Returns the parsed model response, or None to trigger the fallback."""
    try:
        response = get_llm().invoke([
            SystemMessage(content=PLANNER_SYSTEM_PROMPT),
            HumanMessage(content=build_planner_prompt(state)),
        ])
        return extract_json(response.content)
    except Exception:
        logger.warning("Ollama call failed during planning; using the default checklist.",
                       exc_info=True)
        return None


def _clean(raw_checks: object) -> list[str]:
    """Keeps only real check names, in the model's order, without duplicates."""
    if not isinstance(raw_checks, list):
        return []
    cleaned: list[str] = []
    for name in raw_checks:
        if not isinstance(name, str):
            continue
        if name not in CHECK_REGISTRY:
            logger.warning("Planner proposed unknown check %r; dropping it.", name)
            continue
        if name not in cleaned:
            cleaned.append(name)
    return cleaned


def planner(state: ScreeningState) -> dict:
    parsed = _plan_with_llm(state)
    proposed = _clean(parsed.get("checks_to_run") if parsed else None)

    if not proposed:
        return {
            "checks_to_run": list(DEFAULT_CHECKLIST),
            "plan_method": "default_fallback",
            "plan_notes": FALLBACK_NOTES,
            "agent_path": ["planner"],
        }

    # Add back anything mandatory the model left out, preserving its ordering first.
    missing = [name for name in DEFAULT_CHECKLIST if name not in proposed]
    checks_to_run = proposed + missing

    rationale = str(parsed.get("rationale") or "").strip() or "No rationale returned."
    if missing:
        rationale += (
            f" (The planner omitted {', '.join(missing)}; "
            "added back because every rule applies to every application.)"
        )

    return {
        "checks_to_run": checks_to_run,
        "plan_method": "llm_topped_up" if missing else "llm",
        "plan_notes": rationale,
        "agent_path": ["planner"],
    }
