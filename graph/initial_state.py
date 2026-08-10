"""Builds the state dict handed to graph.invoke().

One function, used by every caller - the CLI, the Streamlit UI and the smoke test - so there
is exactly one definition of "what the graph is given at the start". `row` is a DB row from
the `applications` table (Phase 4) or a plain literal dict (Phase 1-3); both are mappings
with the same keys.
"""
from __future__ import annotations

from typing import Any, Mapping

from graph.state import ScreeningState

# The applicant fields the graph reads. Anything else on the row (status, submitted_at,
# a previously computed recommendation) is intentionally NOT carried into state: the
# recommendation must be recomputed from scratch on every run.
APPLICANT_FIELDS = (
    "applicant_name",
    "income",
    "employment_status",
    "existing_monthly_debt",
    "requested_amount",
    "credit_score",
)


def _number(value: Any) -> float | None:
    """Postgres NUMERIC comes back as Decimal, which does not mix with float arithmetic.
    None stays None - a missing field must stay visibly missing, not silently become 0.0.
    """
    return None if value is None else float(value)


def build_initial_state(row: Mapping[str, Any]) -> ScreeningState:
    return {
        "application_id": row["application_id"],
        "applicant_name": row.get("applicant_name"),
        "income": _number(row.get("income")),
        "employment_status": row.get("employment_status"),
        "existing_monthly_debt": _number(row.get("existing_monthly_debt")),
        "requested_amount": _number(row.get("requested_amount")),
        "credit_score": None if row.get("credit_score") is None else int(row["credit_score"]),
        "agent_path": [],
    }
