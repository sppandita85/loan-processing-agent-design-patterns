"""The loan officer's dashboard.

    streamlit run ui/app.py

Streamlit re-executes this entire file on every interaction. Screening involves two LLM
calls, so a completed run is cached in st.session_state and re-used until the officer
explicitly asks to screen again - otherwise every button click would re-run the graph.
"""
from __future__ import annotations

import sys
from pathlib import Path

# `streamlit run ui/app.py` puts THIS file's directory (ui/) on sys.path - not the project
# root - so every `from db import ...` / `from graph import ...` below would fail with
# ModuleNotFoundError. Add the root first. This has to run before the project imports,
# which is why it sits above them rather than in the tidy import block.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import streamlit as st

from db import queries
from db.connection import DatabaseUnavailable
from graph.builder import build_graph
from graph.initial_state import build_initial_state
from ui.components import application_list, officer_actions, transparency_panel

st.set_page_config(page_title="Loan Application Screener", page_icon="=", layout="wide")


@st.cache_resource
def get_graph():
    """One compiled graph for the whole server, not one per rerun."""
    return build_graph()


def render_applicant(application: dict) -> None:
    def money(value) -> str:
        return f"{value:,.0f}" if value is not None else "not provided"

    columns = st.columns(5)
    columns[0].metric("Monthly income", money(application["income"]))
    columns[1].metric("Existing monthly debt", money(application["existing_monthly_debt"]))
    columns[2].metric("Requested amount", money(application["requested_amount"]))
    columns[3].metric("Credit score",
                      application["credit_score"] if application["credit_score"] is not None
                      else "not provided")
    columns[4].metric("Employment", application["employment_status"] or "not provided")


def main() -> None:
    application_list.render_service_banners()

    selected_id = application_list.render(st.session_state.get("selected_id"))
    if selected_id is None:
        st.title("Loan Application Screener")
        st.stop()
    st.session_state["selected_id"] = selected_id

    try:
        application = queries.get_application(selected_id)
    except DatabaseUnavailable as exc:
        st.error(str(exc))
        st.stop()

    st.title(application["applicant_name"])
    st.caption(f"Application {application['application_id']} &nbsp;&bull;&nbsp; "
               f"submitted {application['submitted_at']:%d %b %Y} &nbsp;&bull;&nbsp; "
               f"status: {application['status']}")
    render_applicant(application)
    st.divider()

    # --- screening ------------------------------------------------------------------
    cache_key = f"screening-{selected_id}"
    header, rerun = st.columns([4, 1])
    with header:
        st.subheader("Screening")
    with rerun:
        if st.button("Screen again", use_container_width=True):
            st.session_state.pop(cache_key, None)

    if cache_key not in st.session_state:
        with st.spinner("Running the checks..."):
            st.session_state[cache_key] = get_graph().invoke(build_initial_state(application))

    state = st.session_state[cache_key]

    transparency_panel.render_recommendation(state)
    st.markdown("**Every check that ran**")
    transparency_panel.render_checks(state)

    st.markdown("**Which agents ran**")
    transparency_panel.render_agent_path(state)
    st.markdown("**What each agent did**")
    transparency_panel.render_agent_details(state)

    st.divider()
    officer_actions.render(selected_id, state)
    officer_actions.render_audit_log(selected_id)


main()
