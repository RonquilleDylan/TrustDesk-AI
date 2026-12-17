"""Alembic environment. Settings come from environment variables; the password from a file.

DB_HOST (localhost), DB_PORT (5432), DB_NAME (trustdesk), DB_OWNER_USER (trustdesk),
DB_OWNER_PASSWORD_FILE (required). Migrations run as the database owner, never as the app role.
"""

from __future__ import annotations

import os
from pathlib import Path

from alembic import context
from sqlalchemy import create_engine, pool
from sqlalchemy.engine import URL


def _url() -> URL:
    password = Path(os.environ["DB_OWNER_PASSWORD_FILE"]).read_text(encoding="utf-8").rstrip("\r\n")
    return URL.create(
        "postgresql+psycopg",
        username=os.environ.get("DB_OWNER_USER", "trustdesk"),
        password=password,
        host=os.environ.get("DB_HOST", "localhost"),
        port=int(os.environ.get("DB_PORT", "5432")),
        database=os.environ.get("DB_NAME", "trustdesk"),
    )


def run_migrations_online() -> None:
    engine = create_engine(_url(), poolclass=pool.NullPool)
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=None)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    raise RuntimeError("Offline migrations are not supported; run against a live database.")
run_migrations_online()
