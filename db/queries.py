"""Every SQL statement the app runs, in one place.

Keeping them here rather than inline in the UI means the Streamlit layer never contains a
query, and the two-table decision model (upserted current state + append-only history) is
enforced in exactly one function that can be read end to end.
"""
from __future__ import annotations

from typing import Any

from config.settings import settings
from db.connection import get_conn


def list_applications() -> list[dict[str, Any]]:
    """All applications, newest first, for the officer's work list."""
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT application_id, applicant_name, requested_amount, credit_score, "
                "       status, recommendation "
                "FROM applications ORDER BY application_id"
            )
            return [dict(row) for row in cur.fetchall()]


def get_application(application_id: int) -> dict[str, Any] | None:
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM applications WHERE application_id = %s",
                        (application_id,))
            row = cur.fetchone()
    return dict(row) if row else None


def save_recommendation(application_id: int, recommendation: str, reason: str) -> None:
    """Records the agent's recommendation and logs that screening happened.

    Never moves an application backwards out of 'decided': re-screening one an officer has
    already acted on must not quietly reopen it.
    """
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE applications SET recommendation = %s, "
                "  status = CASE WHEN status = 'decided' THEN 'decided' ELSE 'screened' END "
                "WHERE application_id = %s",
                (recommendation, application_id),
            )
            cur.execute(
                "INSERT INTO screening_audit_log (application_id, action, detail, actor) "
                "VALUES (%s, 'screened', %s, 'system')",
                (application_id, f"{recommendation}: {reason}"[:1000]),
            )


def record_officer_decision(
    application_id: int,
    recommendation: str,
    officer_action: str,
    final_decision: str,
    note: str | None = None,
) -> None:
    """Writes the officer's decision to BOTH tables, in one transaction.

    officer_decisions is UPSERTED - it holds only the current decision.
    screening_audit_log is APPENDED - it keeps every decision ever made, including ones
    later superseded. Re-deciding an application therefore replaces one row and adds one
    row; the smoke test asserts exactly that.
    """
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO officer_decisions (application_id, recommendation, "
                "    officer_action, final_decision, note, officer_name) "
                "VALUES (%s, %s, %s, %s, %s, %s) "
                "ON CONFLICT (application_id) DO UPDATE SET "
                "    recommendation = EXCLUDED.recommendation, "
                "    officer_action = EXCLUDED.officer_action, "
                "    final_decision = EXCLUDED.final_decision, "
                "    note = EXCLUDED.note, "
                "    officer_name = EXCLUDED.officer_name, "
                "    decided_at = now()",
                (application_id, recommendation, officer_action, final_decision, note,
                 settings.officer_name),
            )
            cur.execute(
                "INSERT INTO screening_audit_log (application_id, action, detail, actor) "
                "VALUES (%s, %s, %s, %s)",
                (application_id, officer_action,
                 f"final decision {final_decision} against a {recommendation} recommendation"
                 + (f" - {note}" if note else ""),
                 settings.officer_name),
            )
            cur.execute("UPDATE applications SET status = 'decided' WHERE application_id = %s",
                        (application_id,))


def get_decision(application_id: int) -> dict[str, Any] | None:
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM officer_decisions WHERE application_id = %s",
                        (application_id,))
            row = cur.fetchone()
    return dict(row) if row else None


def list_audit_log(application_id: int | None = None) -> list[dict[str, Any]]:
    """The append-only history, oldest first. All applications when given no id."""
    with get_conn() as conn:
        with conn.cursor() as cur:
            if application_id is None:
                cur.execute("SELECT * FROM screening_audit_log ORDER BY audit_id")
            else:
                cur.execute(
                    "SELECT * FROM screening_audit_log WHERE application_id = %s "
                    "ORDER BY audit_id",
                    (application_id,),
                )
            return [dict(row) for row in cur.fetchall()]
