"""The three buttons that make this human-in-the-loop rather than automated lending.

The graph has already ended by the time this renders. Nothing here is a graph node: the
officer's decision is captured by the UI and written straight to Postgres.
"""
from __future__ import annotations

import streamlit as st

from db import queries

# What each action means, and what actually happens to the loan as a result.
ACTIONS = {
    "approved": ("Approve", "APPROVE"),
    "rejected": ("Reject", "REJECT"),
}


def render(application_id: int, state: dict) -> None:
    recommendation = state.get("recommendation", "NEEDS_REVIEW")
    existing = queries.get_decision(application_id)

    if existing:
        st.success(
            f"Decision recorded: **{existing['final_decision']}** "
            f"({existing['officer_action']}) by {existing['officer_name']} "
            f"on {existing['decided_at']:%d %b %Y, %H:%M}."
            + (f"\n\nNote: {existing['note']}" if existing["note"] else "")
        )
        st.caption("Recording a new decision replaces this one, and adds another entry to "
                   "the audit history below. Nothing is ever erased.")

    st.markdown("**Your decision**")
    agree, override = st.columns([1, 1])

    with agree:
        st.caption("Agree with the recommendation")
        # A NEEDS_REVIEW recommendation has no "agree" action - that is the whole point of
        # it. The officer must actively choose approve or reject.
        if recommendation == "NEEDS_REVIEW":
            st.caption("This application was referred to you, so there is nothing to agree "
                       "with. Use Override to record your decision.")
        else:
            label, final = ACTIONS["approved" if recommendation == "APPROVE" else "rejected"]
            if st.button(f"{label} (as recommended)", type="primary",
                         use_container_width=True):
                queries.record_officer_decision(
                    application_id, recommendation,
                    "approved" if final == "APPROVE" else "rejected", final,
                    note="Agreed with the recommendation.",
                )
                st.rerun()

    with override:
        st.caption("Decide differently, or decide a referred case")
        with st.form(f"override-{application_id}"):
            final = st.radio("Final decision", ["APPROVE", "REJECT"], horizontal=True)
            note = st.text_area("Reason (required)", placeholder="Why are you overriding?",
                                height=80)
            submitted = st.form_submit_button("Record override", use_container_width=True)
        if submitted:
            if not note.strip():
                # A recommendation the officer disagreed with is exactly the case a future
                # auditor will ask about, so the reason cannot be optional.
                st.error("An override needs a reason - it is the part the audit trail keeps.")
            else:
                queries.record_officer_decision(
                    application_id, recommendation, "overridden", final, note.strip(),
                )
                st.rerun()


def render_audit_log(application_id: int) -> None:
    entries = queries.list_audit_log(application_id)
    with st.expander(f"Audit history ({len(entries)} entries)"):
        st.caption("Append-only. Superseded decisions stay visible.")
        for entry in entries:
            st.markdown(
                f"`{entry['occurred_at']:%d %b %H:%M}` &nbsp; **{entry['action']}** "
                f"&nbsp;&mdash;&nbsp; {entry['detail']} &nbsp;*({entry['actor']})*"
            )
