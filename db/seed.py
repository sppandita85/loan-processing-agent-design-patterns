"""Creates loan_processing_db, applies the schema, and loads the 15 practice applications.

Safe to rerun at any time - it drops and recreates the database from scratch, which also
wipes any officer decisions and audit history from a previous session.

Usage: python -m db.seed
"""
from __future__ import annotations

import sys
from pathlib import Path

import psycopg

from config.settings import settings
from db import seed_data as sd

SCHEMA_PATH = Path(__file__).parent / "schema.sql"


def recreate_database() -> None:
    """DROP + CREATE the database, via the admin URL.

    This has to run against a *different* database (postgres) because you cannot drop the
    one you are connected to - hence ADMIN_DATABASE_URL existing separately in .env.
    """
    name = settings.database_name
    with psycopg.connect(settings.admin_database_url, autocommit=True) as conn:
        with conn.cursor() as cur:
            # DROP fails with "database is being accessed by other users" if a Streamlit
            # session from earlier is still holding a connection open. Evict them first.
            cur.execute(
                "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                "WHERE datname = %s AND pid <> pg_backend_pid()",
                (name,),
            )
            cur.execute(f'DROP DATABASE IF EXISTS "{name}"')
            cur.execute(f'CREATE DATABASE "{name}"')
    print(f"Recreated database: {name}")


def main() -> int:
    # Validate BEFORE touching the database. A fixture that does not exercise the case its
    # name claims would otherwise seed cleanly and only show up as a confusing demo later.
    sd.validate()
    print(f"Seed data validated: {len(sd.APPLICATIONS)} applications match the rules.")

    recreate_database()

    with psycopg.connect(settings.database_url) as conn:
        conn.execute(SCHEMA_PATH.read_text())
        print("Applied schema (3 tables).")

        columns = ", ".join(sd.COLUMNS)
        placeholders = ", ".join(f"%({c})s" for c in sd.COLUMNS)
        with conn.cursor() as cur:
            for application in sd.APPLICATIONS:
                cur.execute(
                    f"INSERT INTO applications ({columns}) VALUES ({placeholders})",
                    {c: application[c] for c in sd.COLUMNS},
                )
        conn.commit()
        print(f"Inserted {len(sd.APPLICATIONS)} applications "
              "(recommendation left NULL - it is computed at runtime).")

    return 0


if __name__ == "__main__":
    sys.exit(main())
