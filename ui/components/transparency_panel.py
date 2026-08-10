"""The transparency panel: what ran, what the numbers were, and why the answer is the answer.

This is the whole point of the officer's screen. A recommendation with no working shown is
a black box, and an officer cannot sensibly agree or disagree with a black box.
"""
from __future__ import annotations

import pandas as pd
import streamlit as st

BANNER = {
    "APPROVE": ("#e6f4ea", "#1b7a45", "Recommended: APPROVE"),
    "REJECT": ("#fdecea", "#b3261e", "Recommended: REJECT"),
    "NEEDS_REVIEW": ("#fff4e0", "#8a6d1f", "Recommended: NEEDS REVIEW"),
}


def render_recommendation(state: dict) -> None:
    recommendation = state.get("recommendation", "NEEDS_REVIEW")
    background, colour, heading = BANNER.get(recommendation, BANNER["NEEDS_REVIEW"])
    st.markdown(
        f"""<div style="background:{background};border-left:6px solid {colour};
                        padding:14px 16px;border-radius:4px;margin-bottom:6px;">
              <div style="color:{colour};font-weight:700;font-size:1.05rem;">{heading}</div>
              <div style="color:#1a2233;margin-top:6px;">{state.get('reason', '')}</div>
            </div>""",
        unsafe_allow_html=True,
    )
    st.caption("This is a recommendation only. You make the final decision.")


def render_checks(state: dict) -> None:
    """One row per check: the applicant's real figure against the rule it was tested on."""
    results = state.get("check_results") or []
    if not results:
        st.info("No checks were run.")
        return

    def verdict(result: dict) -> str:
        if result["hard_fail"]:
            return "FAIL (hard rule)"
        if result["soft_flag"]:
            return "FLAG (needs review)"
        return "PASS"

    st.dataframe(
        pd.DataFrame([
            {
                "Check": result["label"],
                "Applicant": result["value_display"],
                "Rule": result["threshold_display"],
                "Result": verdict(result),
                "Explanation": result["detail"],
            }
            for result in results
        ]),
        hide_index=True,
        use_container_width=True,
    )


def render_agent_path(state: dict) -> None:
    """The route the application took, as numbered chips."""
    path = state.get("agent_path") or []
    st.markdown(
        " ".join(
            f"""<span style="background:#eef2f7;border:1px solid #d4d9e0;border-radius:12px;
                             padding:3px 10px;margin-right:4px;font-size:0.82rem;
                             color:#1f4e79;">{index + 1}. {name}</span>"""
            for index, name in enumerate(path)
        ),
        unsafe_allow_html=True,
    )


# --- per-agent detail -------------------------------------------------------------------

PLAN_METHOD_TEXT = {
    "llm": ("The model chose this checklist and it was complete - nothing was dropped "
            "and nothing had to be added."),
    "llm_topped_up": ("The model chose the checklist but left a mandatory rule out. It was "
                      "added back automatically, so no rule was skipped."),
    "default_fallback": ("The model was unreachable, so the standard checklist was used "
                         "instead. The recommendation is completely unaffected by this."),
}

# The ladder, in evaluation order, keyed by the branch name arbitration records.
LADDER = [
    ("validation_failed", "The screening was not sound", "NEEDS_REVIEW"),
    ("no_checks_ran", "No checks ran at all", "NEEDS_REVIEW"),
    ("hard_rule_failed", "At least one HARD rule failed", "REJECT"),
    ("soft_flag_raised", "At least one SOFT flag was raised", "NEEDS_REVIEW"),
    ("all_passed", "Every check passed", "APPROVE"),
    ("unflagged_failure", "Something failed without raising a flag", "NEEDS_REVIEW"),
]


def _agent_header(title: str, subtitle: str, uses_llm: str) -> None:
    st.markdown(f"**{title}**")
    st.caption(subtitle)
    st.caption(f"Language model: {uses_llm}")


def _render_planner(state: dict) -> None:
    _agent_header(
        "Planner - decides which rules to check",
        "It builds the to-do list. It never judges whether a rule passed, and is never "
        "shown the bank's thresholds.",
        "**used** to choose the checklist and write the rationale below.",
    )
    method = state.get("plan_method", "unknown")
    checks = state.get("checks_to_run") or []

    left, right = st.columns([1, 2])
    left.metric("Checks planned", len(checks))
    right.metric("How the plan was made", method)

    st.markdown("It decided to run these, in this order:")
    for position, name in enumerate(checks, start=1):
        st.markdown(f"{position}. `{name}`")

    st.info(PLAN_METHOD_TEXT.get(method, ""))
    if state.get("plan_notes"):
        st.markdown("**Its reasoning:**")
        st.caption(state["plan_notes"])


def _render_executor(state: dict) -> None:
    results = state.get("check_results") or []
    _agent_header(
        "Executor - runs the rules",
        "Ordinary code, running each rule from the plan and recording the real figures.",
        "**not used.** A model must never be what decides whether a rule passed.",
    )

    # Worth stating plainly: this is ONE agent doing N pieces of work, not N agents. The
    # distinction matters when students count "how many agents ran".
    st.info(
        f"**One Executor agent ran, and it carried out {len(results)} checks.** "
        "There is a single executor node in the graph; it loops over the planned rules "
        "rather than spawning one agent per rule."
    )

    counts = st.columns(4)
    counts[0].metric("Checks run", len(results))
    counts[1].metric("Passed", sum(1 for r in results if r["passed"]))
    counts[2].metric("Hard failures", sum(1 for r in results if r["hard_fail"]))
    counts[3].metric("Soft flags", sum(1 for r in results if r["soft_flag"]))

    for position, result in enumerate(results, start=1):
        if result["hard_fail"]:
            outcome, colour = "FAILED (hard rule)", "#b3261e"
        elif result["soft_flag"]:
            outcome, colour = "FLAGGED (needs review)", "#8a6d1f"
        else:
            outcome, colour = "PASSED", "#1b7a45"

        with st.expander(f"{position}. {result['label']} - {outcome}", expanded=False):
            st.markdown(
                f"""<span style="color:{colour};font-weight:600;">{outcome}</span>""",
                unsafe_allow_html=True,
            )
            fields = st.columns(3)
            fields[0].markdown(f"**Rule id**\n\n`{result['name']}`")
            fields[1].markdown(f"**Applicant's figure**\n\n{result['value_display']}")
            fields[2].markdown(f"**Must be**\n\n{result['threshold_display']}")
            st.markdown("**What it worked out**")
            st.write(result["detail"])
            if result.get("skipped_reason"):
                st.caption(f"This rule did not evaluate. Reason code: "
                           f"`{result['skipped_reason']}`.")


def _render_validator(state: dict) -> None:
    ok = state.get("validation_ok")
    _agent_header(
        "Validator - checks the work",
        "Asks whether the screening itself can be trusted - not whether the loan is a good "
        "one. A sound screening can still belong to an application that is declined.",
        "**used only to write the summary at the bottom.** The verdict itself is decided "
        "in code, because a compliance gate must be reproducible.",
    )

    if ok:
        st.success("Verdict: **SOUND** - the screening can be relied on.")
    else:
        st.error("Verdict: **NOT SOUND** - the screening cannot be relied on, so the "
                 "application was referred to you rather than acted on automatically.")

    st.markdown("**What it examined**")
    for assessment in state.get("validation_checks") or []:
        mark = "PASS" if assessment["passed"] else "FAIL"
        colour = "#1b7a45" if assessment["passed"] else "#b3261e"
        st.markdown(
            f"""<div style="margin-bottom:8px;">
                  <span style="color:{colour};font-weight:600;">{mark}</span>
                  &nbsp; <b>{assessment['label']}</b><br/>
                  <span style="color:#5b6472;font-size:0.88rem;">{assessment['detail']}</span>
                </div>""",
            unsafe_allow_html=True,
        )

    if state.get("validation_notes"):
        st.markdown("**Its summary for you**")
        st.caption(state["validation_notes"])


def _render_arbitration(state: dict) -> None:
    results = state.get("check_results") or []
    branch = state.get("decision_branch")
    _agent_header(
        "Arbitration - reaches the recommendation",
        "Combines the results into one answer using fixed rules, in a fixed order.",
        "**not used, and never will be.** Given the same checks it returns the same "
        "answer every time.",
    )

    st.markdown("**What it was given**")
    inputs = st.columns(4)
    inputs[0].metric("Screening sound?", "yes" if state.get("validation_ok") else "no")
    inputs[1].metric("Hard failures", sum(1 for r in results if r["hard_fail"]))
    inputs[2].metric("Soft flags", sum(1 for r in results if r["soft_flag"]))
    inputs[3].metric("Checks passed", sum(1 for r in results if r["passed"]))

    st.markdown("**The rules it applied, in order**")
    st.caption("The first line that is true wins. The order is the policy: soundness is "
               "checked before anything else, because untrustworthy checks cannot be acted "
               "on in either direction.")
    for name, condition, outcome in LADDER:
        fired = name == branch
        style = ("background:#eef2f7;border-left:4px solid #1f4e79;font-weight:600;"
                 if fired else "border-left:4px solid #d4d9e0;color:#5b6472;")
        suffix = " &nbsp;&lt;-- this one applied" if fired else ""
        st.markdown(
            f"""<div style="{style}padding:5px 10px;margin-bottom:3px;font-size:0.88rem;">
                  If {condition} &rarr; <b>{outcome}</b>{suffix}
                </div>""",
            unsafe_allow_html=True,
        )

    st.markdown("**Result**")
    st.markdown(f"### {state.get('recommendation')}")
    st.write(state.get("reason", ""))
    st.caption("The graph ends here. What happens to this loan is your decision, below.")


def render_agent_details(state: dict) -> None:
    """One tab per agent, showing exactly what that agent contributed."""
    planner, executor, validator, arbitration = st.tabs([
        "1. Planner", "2. Executor", "3. Validator", "4. Arbitration",
    ])
    with planner:
        _render_planner(state)
    with executor:
        _render_executor(state)
    with validator:
        _render_validator(state)
    with arbitration:
        _render_arbitration(state)
