"""PostgreSQL integration fixtures (S1-05, S1-06, S1-08 against the real schema).

Runs only when TRUSTDESK_TEST_DB_OWNER_URL points at a database with migrations and the seed
applied (the CI `database` job). The fixtures create TEST-ONLY tenant-bound logins with random
passwords for both seeded tenants, so row-level security is exercised exactly as in production.
"""

from __future__ import annotations

import hashlib
import os
import secrets
from collections.abc import Iterator
from dataclasses import dataclass
from uuid import UUID

import pytest
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.engine import make_url

OWNER_URL_ENV = "TRUSTDESK_TEST_DB_OWNER_URL"
TENANT_1 = UUID("00000000-0000-4000-8000-000000000001")
TENANT_2 = UUID("00000000-0000-4000-8000-000000000002")


def seeded_uuid(label: str) -> UUID:
    """UUIDs the seed derives with md5(label)::uuid."""
    return UUID(hashlib.md5(label.encode(), usedforsecurity=False).hexdigest())


@dataclass(frozen=True)
class TenantLogins:
    tenant_id: UUID
    app: Engine
    audit: Engine
    credential_id: str
    secret_ref: str
    integration_id: UUID


def _owner_url() -> str:
    url = os.environ.get(OWNER_URL_ENV)
    if not url:
        pytest.skip(f"set {OWNER_URL_ENV} to run PostgreSQL integration tests")
    return url.replace("postgresql://", "postgresql+psycopg://", 1)


@pytest.fixture(scope="session")
def owner() -> Iterator[Engine]:
    engine = create_engine(_owner_url(), isolation_level="AUTOCOMMIT")
    yield engine
    engine.dispose()


def _login(owner: Engine, role: str, group: str, tenant: UUID) -> Engine:
    password = secrets.token_urlsafe(24)
    with owner.connect() as conn:
        exists = conn.execute(
            text("SELECT 1 FROM pg_roles WHERE rolname = :r"), {"r": role}
        ).first()
        verb = "ALTER" if exists else "CREATE"
        # Role names are fixed test constants; the password is random and quoted by the server.
        quoted = conn.execute(text("SELECT quote_literal(:p)"), {"p": password}).scalar_one()
        conn.execute(text(f"{verb} ROLE {role} LOGIN PASSWORD {quoted}"))
        conn.execute(text(f"GRANT {group} TO {role}"))
        conn.execute(
            text(
                "INSERT INTO trustdesk_private.tenant_database_roles (database_role, tenant_id) "
                "VALUES (:r, :t) ON CONFLICT (database_role) DO UPDATE SET tenant_id = :t"
            ),
            {"r": role, "t": tenant},
        )
    url = make_url(str(owner.url.render_as_string(hide_password=False))).set(
        username=role, password=password
    )
    return create_engine(url, isolation_level="READ COMMITTED")


def _integration(owner: Engine, tenant: UUID, label: str) -> tuple[str, str, UUID]:
    credential_id = f"whc-test-{label}-generic-rest"
    secret_ref = f"webhook_test_{label}"
    with owner.connect() as conn:
        integration_id = conn.execute(
            text(
                """
                INSERT INTO integration_settings (tenant_id, kind, vendor, endpoint, secret_ref,
                    is_mock, credential_id, adapter)
                VALUES (:t, 'ticketing', 'generic_rest', 'mock://generic_rest', :ref, true,
                    :cred, 'generic_rest')
                ON CONFLICT (credential_id) DO UPDATE SET enabled = true
                RETURNING integration_id
                """
            ),
            {"t": tenant, "ref": secret_ref, "cred": credential_id},
        ).scalar_one()
    return credential_id, secret_ref, integration_id


@pytest.fixture(scope="session")
def tenants(owner: Engine) -> Iterator[tuple[TenantLogins, TenantLogins]]:
    built = []
    for tenant, label in ((TENANT_1, "t1"), (TENANT_2, "t2")):
        cred, ref, integration = _integration(owner, tenant, label)
        built.append(
            TenantLogins(
                tenant_id=tenant,
                app=_login(owner, f"td_test_app_{label}", "trustdesk_app", tenant),
                audit=_login(owner, f"td_test_audit_{label}", "trustdesk_audit_writer", tenant),
                credential_id=cred,
                secret_ref=ref,
                integration_id=integration,
            )
        )
    yield built[0], built[1]
    for logins in built:
        logins.app.dispose()
        logins.audit.dispose()
