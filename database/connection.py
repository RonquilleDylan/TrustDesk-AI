"""Database engines for the API (S1-05). Passwords are read through SecretProvider by secret_ref.

Two logins are used, matching ADR-0001 and ADR-0002:
  * the application login (group role trustdesk_app) for tenant-owned reads and writes;
  * the audit-writer login (group role trustdesk_audit_writer) for audit events written outside
    a state change's transaction.
The API role cannot INSERT, UPDATE or DELETE audit rows directly; it may append an allowlisted
event through the SECURITY DEFINER function append_audit_event() in the same transaction as the
state change it records (ADR-0004).
Each login is bound to exactly one tenant by trustdesk_private.tenant_database_roles, and row-level
security uses that binding, so every query is tenant-scoped twice: by the explicit tenant_id
predicate in the repository and by RLS.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass

from sqlalchemy import Engine, create_engine
from sqlalchemy.engine import URL

from core.interfaces import SecretProvider


@dataclass(frozen=True, slots=True)
class DatabaseLogin:
    host: str
    port: int
    name: str
    user: str
    password_ref: str

    def url(self, secrets: SecretProvider) -> URL:
        """SQLAlchemy URL. The password is never logged: URL renders it masked."""
        password = secrets.get(self.password_ref).decode("utf-8").rstrip("\r\n")
        return URL.create(
            "postgresql+psycopg",
            username=self.user,
            password=password,
            host=self.host,
            port=self.port,
            database=self.name,
        )


def logins_from_env(env: Mapping[str, str] | None = None) -> tuple[DatabaseLogin, DatabaseLogin]:
    """(application login, audit-writer login) from DB_* environment variables."""
    source = os.environ if env is None else env
    host = source.get("DB_HOST", "localhost")
    port = int(source.get("DB_PORT", "5432"))
    name = source.get("DB_NAME", "trustdesk")
    app = DatabaseLogin(
        host,
        port,
        name,
        source.get("DB_APP_USER", "trustdesk_login"),
        source.get("DB_APP_PASSWORD_REF", "db_app_password"),
    )
    audit = DatabaseLogin(
        host,
        port,
        name,
        source.get("DB_AUDIT_USER", "trustdesk_audit_login"),
        source.get("DB_AUDIT_PASSWORD_REF", "db_audit_password"),
    )
    return app, audit


def make_engine(login: DatabaseLogin, secrets: SecretProvider) -> Engine:
    """Pooled engine. READ COMMITTED is required by the audit hash trigger and is the default."""
    return create_engine(
        login.url(secrets),
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=5,
        isolation_level="READ COMMITTED",
        connect_args={"connect_timeout": 5},
        # Keep request data (IDs, payloads, audit detail) out of exception messages and logs.
        hide_parameters=True,
    )
