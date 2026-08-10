"""The sidebar work list, and the service-health banners."""
from __future__ import annotations

import streamlit as st

from db import queries
from db.connection import DatabaseUnavailable
from llm.ollama_client import ollama_available

STATUS_MARK = {"new": "[ ]", "screened": "[~]", "decided": "[x]"}


def render_service_banners() -> None:
    """Says plainly which service is down, and what still works without it."""
    reachable, error = ollama_available()
    if not reachable:
        st.warning(
            "**The language model is unreachable.** Screening still runs on the standard "
            "checklist and every recommendation is unchanged - only the wording of the "
            f"planning and validation notes is simpler.\n\n`{error}`"
        )


def render(selected_id: int | None) -> int | None:
    """Renders the work list and returns the application the officer picked."""
    st.sidebar.title("Applications")

    try:
        applications = queries.list_applications()
    except DatabaseUnavailable as exc:
        st.sidebar.error(str(exc))
        return None

    if not applications:
        st.sidebar.info("No applications. Run `python -m db.seed`.")
        return None

    def label(application: dict) -> str:
        mark = STATUS_MARK.get(application["status"], "[ ]")
        amount = application["requested_amount"]
        amount_text = f"{amount:,.0f}" if amount is not None else "no amount"
        return f"{mark} {application['application_id']:>2}. {application['applicant_name']} - {amount_text}"

    ids = [application["application_id"] for application in applications]
    index = ids.index(selected_id) if selected_id in ids else 0

    chosen = st.sidebar.radio(
        "Select an application",
        options=ids,
        index=index,
        format_func=lambda i: label(next(a for a in applications if a["application_id"] == i)),
        label_visibility="collapsed",
    )

    st.sidebar.caption("`[ ]` not screened  `[~]` screened  `[x]` decided")
    return chosen
