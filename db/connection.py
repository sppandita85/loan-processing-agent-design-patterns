"""Postgres connection helper for the loan screening database."""
from __future__ import annotations

from contextlib import contextmanager
from typing import Iterator

import psycopg
from psycopg.rows import dict_row

from config.settings import settings


class DatabaseUnavailable(RuntimeError):
    """Raised when Postgres cannot be reached.

    Exists so the UI can show a sentence naming the service and the fix, instead of
    leaking a psycopg stack trace at a loan officer.
    """


@contextmanager
def get_conn() -> Iterator[psycopg.Connection]:
    """Yields a connection, committing on success and rolling back on any exception."""
    try:
        conn = psycopg.connect(settings.database_url, row_factory=dict_row)
    except psycopg.OperationalError as exc:
        raise DatabaseUnavailable(
            f"Cannot reach Postgres at {settings.database_url}. "
            "Is the `postgres` container running, and has `python -m db.seed` been run?"
        ) from exc

    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
