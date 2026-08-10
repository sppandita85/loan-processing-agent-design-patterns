"""Typed application settings, loaded once from .env.

Note the module-level `settings` singleton at the bottom. Every other module does
`from config.settings import settings`, which binds *this object* at import time - so
settings are read once per process and Streamlit must be restarted after editing .env.
"""
from __future__ import annotations

import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Settings:
    database_url: str
    admin_database_url: str

    ollama_host: str
    ollama_model: str
    ollama_timeout_s: float

    officer_name: str

    @property
    def database_name(self) -> str:
        """The bare database name, parsed off the end of database_url.

        The seed script needs this separately from the URL because DROP/CREATE DATABASE
        must run against a *different* database (admin_database_url).
        """
        return self.database_url.rsplit("/", 1)[-1].split("?")[0]


def _get(name: str, default: str | None = None) -> str:
    value = os.getenv(name, default)
    if value is None:
        raise RuntimeError(f"Missing required environment variable: {name}")
    return value


def load_settings() -> Settings:
    return Settings(
        database_url=_get(
            "DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/loan_processing_db"
        ),
        admin_database_url=_get(
            "ADMIN_DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/postgres"
        ),
        ollama_host=_get("OLLAMA_HOST", "http://localhost:11434"),
        ollama_model=_get("OLLAMA_MODEL", "llama3.1"),
        ollama_timeout_s=float(_get("OLLAMA_TIMEOUT_S", "60")),
        officer_name=_get("OFFICER_NAME", "Loan Officer"),
    )


settings = load_settings()
