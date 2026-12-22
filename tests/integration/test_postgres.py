"""S1-05, S1-06 and S1-08 against PostgreSQL with RLS, triggers and role grants in force."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, event, text
from sqlalchemy.exc import DBAPIError, ProgrammingError

from api.auth import issue_token
from api.main import create_app
from api.services import build_postgres_services
from audit.chain import verify_chain
from audit.postgres import PostgresAuditSink, read_chain
from audit.service import AuditQuery
from core.errors import InvalidTransition, MissingTenantContext, NotFound
from core.keys import InMemoryKeyValueStore
from core.models import (
    EventType,
    NormalizedEvent,
    OperationType,
    Verification,
    VerificationStatus,
)
from core.tenancy import Role, TenantContext
from database.repositories import (
    PostgresDirectoryProvider,
    PostgresInboundEventRepository,
    PostgresTicketRepository,
    PostgresVerificationRepository,
    PostgresWebhookCredentialResolver,
)
from integrations.webhook import sign
from tests.fakes import InMemorySecretProvider
from tests.integration.conftest import TENANT_1, TenantLogins, seeded_uuid

ROOT = Path(__file__).resolve().parents[2]


def _ctx(
    logins: TenantLogins, agent_label: str = "agent-1", corr: str | None = None
) -> TenantContext:
    prefix = "t1" if logins.tenant_id == TENANT_1 else "t2"
    return TenantContext(
        logins.tenant_id,
        seeded_uuid(f"{prefix}-{agent_label}"),
        Role.HELP_DESK_AGENT,
        corr or f"corr-it-{uuid4()}",
    )


def _event(ticket: str, employee: str | None = "EMP-1001") -> NormalizedEvent:
    return NormalizedEvent(
        external_event_id=f"evt-{uuid4()}",
        source_vendor="generic_rest",
        event_type=EventType.TICKET_CREATED,
        occurred_at=datetime(2026, 12, 14, 12, 0, tzinfo=UTC),
        ticket_id=ticket,
        claimed_employee_id=employee,
        requested_operation=OperationType.PASSWORD_RESET,
    )


def _count_statements(engine: Engine) -> list[str]:
    statements: list[str] = []

    def listener(*args: Any) -> None:
        statements.append(str(args[2]))

    event.listen(engine, "before_cursor_execute", listener)
    return statements


# ---------------------------------------------------------------- S1-05 tenant-scoped access


def test_ticket_upsert_is_idempotent_and_resolves_unique_claim(
    tenants: tuple[TenantLogins, TenantLogins], owner: Engine
) -> None:
    t1, _ = tenants
    repo, ctx = PostgresTicketRepository(t1.app), _ctx(t1)
    external = f"T-{uuid4()}"
    first = repo.upsert_from_event(ctx, _event(external))
    second = repo.upsert_from_event(ctx, _event(external))
    assert first == second and repo.get(ctx, first.ticket_id) == first
    assert first.claimed_employee_id == "EMP-1001"
    with owner.connect() as conn:
        resolved = conn.execute(
            text("SELECT claimed_identity_id FROM tickets WHERE ticket_pk = :p"),
            {"p": first.ticket_id},
        ).scalar_one()
    assert resolved == seeded_uuid("t1-emp-1")


def test_unresolvable_claim_is_kept_verbatim(tenants: tuple[TenantLogins, TenantLogins]) -> None:
    t1, _ = tenants
    ticket = PostgresTicketRepository(t1.app).upsert_from_event(
        _ctx(t1), _event(f"T-{uuid4()}", employee="EMP-NOPE")
    )
    assert ticket.claimed_employee_id == "EMP-NOPE"


def test_other_tenant_cannot_read_a_ticket(tenants: tuple[TenantLogins, TenantLogins]) -> None:
    """AC02: through tenant B's login, and through A's login with B's context (RLS)."""
    t1, t2 = tenants
    ticket = PostgresTicketRepository(t1.app).upsert_from_event(_ctx(t1), _event(f"T-{uuid4()}"))
    with pytest.raises(NotFound):
        PostgresTicketRepository(t2.app).get(_ctx(t2), ticket.ticket_id)
    with pytest.raises(NotFound):
        PostgresTicketRepository(t1.app).get(_ctx(t2), ticket.ticket_id)


def test_login_cannot_write_into_another_tenant(tenants: tuple[TenantLogins, TenantLogins]) -> None:
    """AC03: even a forged context cannot make tenant A's login write tenant B rows."""
    t1, t2 = tenants
    external = f"T-{uuid4()}"
    with pytest.raises(DBAPIError):
        PostgresTicketRepository(t1.app).upsert_from_event(_ctx(t2), _event(external))
    assert list(PostgresTicketRepository(t2.app).find_by_external_id(_ctx(t2), external)) == []


def test_same_external_ticket_id_in_two_tenants(tenants: tuple[TenantLogins, TenantLogins]) -> None:
    t1, t2 = tenants
    external = f"T-{uuid4()}"
    a = PostgresTicketRepository(t1.app).upsert_from_event(_ctx(t1), _event(external))
    b = PostgresTicketRepository(t2.app).upsert_from_event(_ctx(t2), _event(external))
    assert a.ticket_id != b.ticket_id


def test_missing_context_runs_no_sql(tenants: tuple[TenantLogins, TenantLogins]) -> None:
    """AC05: rejected before any statement reaches the database."""
    t1, _ = tenants
    statements = _count_statements(t1.app)
    calls: list[Callable[[], object]] = [
        lambda: PostgresTicketRepository(t1.app).get(None, uuid4()),  # type: ignore[arg-type]
        lambda: PostgresVerificationRepository(t1.app).get(None, uuid4()),  # type: ignore[arg-type]
        lambda: PostgresDirectoryProvider(t1.app).search(None, "Avery"),  # type: ignore[arg-type]
        lambda: PostgresAuditSink(t1.audit, t1.app).list_by_correlation(None, "c"),  # type: ignore[arg-type]
    ]
    for call in calls:
        with pytest.raises(MissingTenantContext):
            call()
    assert statements == []


def _verification(logins: TenantLogins) -> tuple[PostgresVerificationRepository, Verification]:
    ctx = _ctx(logins)
    ticket = PostgresTicketRepository(logins.app).upsert_from_event(ctx, _event(f"T-{uuid4()}"))
    repo = PostgresVerificationRepository(logins.app)
    created = repo.add(
        ctx,
        Verification(
            verification_id=uuid4(),
            ticket_id=ticket.ticket_id,
            identity_id=seeded_uuid("t1-emp-1" if logins.tenant_id == TENANT_1 else "t2-emp-1"),
            operation=OperationType.PASSWORD_RESET,
            requested_by_agent_id=ctx.agent_id,
            status=VerificationStatus.CREATED,
            expires_at=datetime.now(UTC) + timedelta(minutes=15),
        ),
    )
    return repo, created


def test_verification_lifecycle_and_trigger_enforced_transitions(
    tenants: tuple[TenantLogins, TenantLogins],
) -> None:
    t1, _ = tenants
    repo, created = _verification(t1)
    ctx = _ctx(t1)
    assert repo.get(ctx, created.verification_id) == created
    cancelled = repo.update_status(ctx, created.verification_id, VerificationStatus.CANCELLED)
    assert cancelled.status is VerificationStatus.CANCELLED
    with pytest.raises(InvalidTransition):
        repo.update_status(ctx, created.verification_id, VerificationStatus.PENDING)
    assert repo.get(ctx, created.verification_id).status is VerificationStatus.CANCELLED


def test_verification_cannot_jump_to_verified_without_evidence(
    tenants: tuple[TenantLogins, TenantLogins],
) -> None:
    t1, _ = tenants
    repo, created = _verification(t1)
    with pytest.raises(InvalidTransition):
        repo.update_status(_ctx(t1), created.verification_id, VerificationStatus.VERIFIED)


def test_other_tenant_cannot_modify_a_verification(
    tenants: tuple[TenantLogins, TenantLogins],
) -> None:
    t1, t2 = tenants
    repo, created = _verification(t1)
    with pytest.raises(NotFound):
        PostgresVerificationRepository(t2.app).update_status(
            _ctx(t2), created.verification_id, VerificationStatus.CANCELLED
        )
    assert repo.get(_ctx(t1), created.verification_id).status is VerificationStatus.CREATED


def test_directory_search_escapes_wildcards_and_caps_results(
    tenants: tuple[TenantLogins, TenantLogins],
) -> None:
    t1, _ = tenants
    directory = PostgresDirectoryProvider(t1.app)
    ctx = _ctx(t1)
    assert directory.search(ctx, "%") == []
    assert directory.search(ctx, "_") == []
    many = directory.search(ctx, "a", limit=500)
    assert len(many) == 25
    (exact,) = directory.search(ctx, "emp-1001")
    assert exact.directory_object_id == "dir-00001" and exact.identity_id is not None
    assert directory.get(ctx, "dir-00001") == exact
    with pytest.raises(NotFound):
        directory.get(ctx, "dir-99999")


# ---------------------------------------------------------------- S1-08 ingestion storage


def test_inbound_event_is_stored_once_and_can_be_dead_lettered(
    tenants: tuple[TenantLogins, TenantLogins], owner: Engine
) -> None:
    t1, _ = tenants
    store, ctx = PostgresInboundEventRepository(t1.app), _ctx(t1)
    event_ = _event(f"T-{uuid4()}")
    body_hash, other_hash = b"\x01" * 32, b"\x02" * 32
    first = store.record(ctx, t1.integration_id, event_, {"password": "[REDACTED]"}, body_hash)
    second = store.record(ctx, t1.integration_id, event_, {}, body_hash)
    different = store.record(ctx, t1.integration_id, event_, {}, other_hash)
    assert not first.duplicate and second.duplicate and second.same_payload
    assert different.duplicate and not different.same_payload
    assert first.receipt_id == second.receipt_id
    store.mark(
        ctx, t1.integration_id, event_.external_event_id, "dead_letter", "processing_failed:X"
    )

    def status() -> tuple[object, ...]:
        with owner.connect() as conn:
            return tuple(
                conn.execute(
                    text("SELECT status, failure_reason FROM inbound_events WHERE receipt_id = :r"),
                    {"r": first.receipt_id},
                ).one()
            )

    assert status() == ("dead_letter", "processing_failed:X")
    # A dead-lettered event can be claimed once; a failed later attempt cannot undo the success.
    assert store.claim(ctx, t1.integration_id, event_.external_event_id)
    assert not store.claim(ctx, t1.integration_id, event_.external_event_id)
    store.mark(ctx, t1.integration_id, event_.external_event_id, "dead_letter", "late_failure")
    assert status() == ("processed", None)


def test_credential_resolution_is_bound_to_the_logins_tenant(
    tenants: tuple[TenantLogins, TenantLogins], owner: Engine
) -> None:
    t1, t2 = tenants
    resolved = PostgresWebhookCredentialResolver(t1.app).resolve(t1.credential_id)
    assert resolved.tenant_id == t1.tenant_id and resolved.adapter == "generic_rest"
    with pytest.raises(NotFound):
        PostgresWebhookCredentialResolver(t1.app).resolve(t2.credential_id)
    with owner.connect() as conn:
        conn.execute(
            text("UPDATE integration_settings SET enabled = false WHERE credential_id = :c"),
            {"c": t1.credential_id},
        )
    try:
        with pytest.raises(NotFound):
            PostgresWebhookCredentialResolver(t1.app).resolve(t1.credential_id)
    finally:
        with owner.connect() as conn:
            conn.execute(
                text("UPDATE integration_settings SET enabled = true WHERE credential_id = :c"),
                {"c": t1.credential_id},
            )


# ---------------------------------------------------------------- S1-06 audit chain


def test_list_events_filters_and_pages_in_chain_order(
    tenants: tuple[TenantLogins, TenantLogins],
) -> None:
    t1, t2 = tenants
    sink = PostgresAuditSink(t1.audit, t1.app)
    corr = f"corr-it-list-{uuid4()}"
    ctx = _ctx(t1, corr=corr)
    first = sink.record(ctx, event_type="it.list", outcome="success", target="target-a")
    second = sink.record(ctx, event_type="it.list", outcome="success", target="target-b")
    third = sink.record(ctx, event_type="it.list", outcome="rejected", target="target-a")

    by_corr = sink.list_events(ctx, AuditQuery(correlation_id=corr))
    assert [e.event_id for e in by_corr] == [first.event_id, second.event_id, third.event_id]
    by_target = sink.list_events(ctx, AuditQuery(correlation_id=corr, target="target-a"))
    assert [e.event_id for e in by_target] == [first.event_id, third.event_id]
    page = sink.list_events(
        ctx, AuditQuery(correlation_id=corr, after_pos=first.chain_pos or 0, limit=1)
    )
    assert [e.event_id for e in page] == [second.event_id]
    since = sink.list_events(ctx, AuditQuery(correlation_id=corr, since=third.occurred_at))
    assert third.event_id in [e.event_id for e in since]
    other = PostgresAuditSink(t2.audit, t2.app)
    assert other.list_events(_ctx(t2), AuditQuery(correlation_id=corr)) == []


def test_database_hashes_verify_in_python(tenants: tuple[TenantLogins, TenantLogins]) -> None:
    t1, _ = tenants
    sink = PostgresAuditSink(t1.audit, t1.app)
    ctx = _ctx(t1, corr="corr-it-hash-001")
    first = sink.record(
        ctx,
        event_type="it.hash",
        outcome="success",
        target="x",
        detail={"bb": 1, "a": ["é\n\t", None, 1.5], "api_key": "k-123", "nested": {"z": True}},
    )
    second = sink.record(ctx, event_type="it.hash", outcome="rejected")
    assert second.prev_hash == first.hash
    assert first.detail["api_key"] == "[REDACTED]"
    assert verify_chain(read_chain(t1.app, t1.tenant_id)).valid


def test_concurrent_audit_writes_keep_one_chain(
    tenants: tuple[TenantLogins, TenantLogins],
) -> None:
    """AC04: eight writers on separate connections, one tenant."""
    t1, _ = tenants
    sink = PostgresAuditSink(t1.audit, t1.app)
    before = len(read_chain(t1.app, t1.tenant_id))
    errors: list[BaseException] = []

    def write(worker: int) -> None:
        try:
            for n in range(10):
                sink.record(
                    _ctx(t1, corr="corr-it-concurrent"),
                    event_type=f"w{worker}.{n}",
                    outcome="success",
                )
        except BaseException as exc:  # pragma: no cover - surfaced by the assert
            errors.append(exc)

    threads = [threading.Thread(target=write, args=(w,)) for w in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert errors == []
    chain = read_chain(t1.app, t1.tenant_id)
    assert len(chain) == before + 80
    assert verify_chain(chain).valid


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE audit_events SET outcome = 'tampered'",
        "DELETE FROM audit_events",
        "TRUNCATE audit_events",
    ],
)
def test_audit_rows_cannot_be_changed_by_app_or_writer(
    tenants: tuple[TenantLogins, TenantLogins], statement: str
) -> None:
    t1, _ = tenants
    PostgresAuditSink(t1.audit, t1.app).record(_ctx(t1), event_type="it.guard", outcome="success")
    before = read_chain(t1.app, t1.tenant_id)
    for engine in (t1.app, t1.audit):
        with pytest.raises((ProgrammingError, DBAPIError)), engine.begin() as conn:
            conn.execute(text(statement))
    assert read_chain(t1.app, t1.tenant_id) == before


def test_app_login_cannot_insert_audit_rows(tenants: tuple[TenantLogins, TenantLogins]) -> None:
    t1, _ = tenants
    with pytest.raises(ProgrammingError), t1.app.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO audit_events (tenant_id, event_type, correlation_id) "
                "VALUES (:t, 'forged', 'c')"
            ),
            {"t": t1.tenant_id},
        )


_APPEND = text(
    "SELECT append_audit_event(:event_type, 'corr-append', 'it-agent', NULL, :outcome, NULL)"
)


@pytest.mark.parametrize(
    "event_type,outcome",
    [("forged.event", "success"), ("evidence.recorded", "success"), ("ticket.upserted", "nope")],
)
def test_app_login_can_only_append_allowlisted_audit_events(
    tenants: tuple[TenantLogins, TenantLogins], event_type: str, outcome: str
) -> None:
    """ADR-0004 / FR-06: the API role's audit append is limited to the events it emits."""
    t1, _ = tenants
    before = read_chain(t1.app, t1.tenant_id)
    with pytest.raises(DBAPIError, match="not allowed for this role"), t1.app.begin() as conn:
        conn.execute(_APPEND, {"event_type": event_type, "outcome": outcome})
    assert read_chain(t1.app, t1.tenant_id) == before


def test_app_login_appends_allowlisted_event_into_its_own_tenant(
    owner: Engine, tenants: tuple[TenantLogins, TenantLogins]
) -> None:
    t1, t2 = tenants
    with t1.app.begin() as conn:
        conn.execute(_APPEND, {"event_type": "ticket.upserted", "outcome": "success"})
    with owner.connect() as conn:
        rows = conn.execute(
            text("SELECT tenant_id FROM audit_events WHERE correlation_id = 'corr-append'")
        ).all()
    assert {r.tenant_id for r in rows} == {t1.tenant_id}
    assert verify_chain(read_chain(t1.app, t1.tenant_id)).valid


def test_tampering_by_a_privileged_user_is_detected(
    tenants: tuple[TenantLogins, TenantLogins], owner: Engine
) -> None:
    """AC03: even with the trigger disabled, a changed row fails verification (rolled back)."""
    t1, _ = tenants
    PostgresAuditSink(t1.audit, t1.app).record(_ctx(t1), event_type="it.tamper", outcome="success")
    with owner.connect().execution_options(isolation_level="READ COMMITTED") as conn:
        tx = conn.begin()
        try:
            conn.execute(text("ALTER TABLE audit_events DISABLE TRIGGER audit_no_update_delete"))
            conn.execute(
                text(
                    "UPDATE audit_events SET outcome = 'forged' WHERE tenant_id = :t "
                    "AND chain_pos = (SELECT max(chain_pos) FROM audit_events WHERE tenant_id = :t)"
                ),
                {"t": t1.tenant_id},
            )
            result = verify_chain(read_chain_on(conn, t1))
            assert not result.valid
            assert result.reason == "event content does not match its hash"
        finally:
            tx.rollback()
    assert verify_chain(read_chain(t1.app, t1.tenant_id)).valid


def read_chain_on(conn: Any, logins: TenantLogins) -> list[Any]:
    from audit.postgres import _record

    rows = conn.execute(
        text(
            "SELECT tenant_id, chain_pos, event_id, occurred_at, event_type, correlation_id, "
            "actor, target, outcome, detail, prev_hash, hash FROM audit_events "
            "WHERE tenant_id = :t ORDER BY chain_pos"
        ),
        {"t": logins.tenant_id},
    ).all()
    return [_record(r) for r in rows]


def test_verification_cli_reports_valid_chain(owner: Engine) -> None:
    env = {**os.environ, "DATABASE_URL": owner.url.render_as_string(hide_password=False)}
    result = subprocess.run(  # noqa: S603 - fixed argument list, repository script
        [
            sys.executable,
            str(ROOT / "scripts/verify_audit_chain.py"),
            "--tenant",
            "00000000-0000-4000-8000-000000000001",
        ],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert "VALID" in result.stdout


# ---------------------------------------------------------------- full slice over PostgreSQL


def test_vertical_slice_over_postgres(tenants: tuple[TenantLogins, TenantLogins]) -> None:
    t1, t2 = tenants
    token_key = b"integration-test-token-key-0123456789"
    webhook_secret = b"integration-test-webhook-secret-01"
    secrets = InMemorySecretProvider({"agent_token_key": token_key, t1.secret_ref: webhook_secret})
    services = build_postgres_services(t1.app, t1.audit, secrets, InMemoryKeyValueStore())
    client = TestClient(create_app(services), raise_server_exceptions=False)
    now = int(datetime.now(UTC).timestamp())
    agent = seeded_uuid("t1-agent-1")
    auth = {"Authorization": f"Bearer {issue_token(token_key, t1.tenant_id, agent, now, 600)}"}
    corr = f"corr-it-slice-{uuid4().hex[:8]}"
    external = f"T-{uuid4().hex[:10]}"

    body = json.dumps(
        {
            "external_event_id": f"evt-{uuid4()}",
            "source_vendor": "generic_rest",
            "event_type": "ticket_created",
            "occurred_at": "2026-12-14T12:00:00+00:00",
            "ticket_id": external,
            "claimed_employee_id": "EMP-1001",
            "requested_operation": "password_reset",
        }
    ).encode()
    target = "/v1/integrations/generic_rest/events"
    sig = sign(webhook_secret, t1.credential_id, str(now), "POST", target, body)
    webhook_headers = {
        "X-TrustDesk-Credential-Id": t1.credential_id,
        "X-TrustDesk-Timestamp": str(now),
        "X-TrustDesk-Signature": sig,
        "Idempotency-Key": "idem-it-webhook",
        "Content-Type": "application/json",
        "X-Correlation-Id": corr,
    }
    accepted = client.post(target, content=body, headers=webhook_headers)
    assert accepted.status_code == 202, accepted.text
    duplicate = client.post(target, content=body, headers=webhook_headers)
    assert duplicate.status_code == 200
    assert duplicate.json()["receipt_id"] == accepted.json()["receipt_id"]

    headers = {**auth, "X-Correlation-Id": corr}
    created = client.post(
        "/v1/verifications",
        json={"ticket_id": external, "employee_id": "EMP-1001", "operation": "password_reset"},
        headers={**headers, "Idempotency-Key": f"idem-it-{uuid4().hex}"},
    )
    assert created.status_code == 201, created.text
    vid = created.json()["verification_id"]
    decision = client.post(
        "/v1/authorizations",
        json={"verification_id": vid, "operation_id": str(uuid4())},
        headers={**headers, "Idempotency-Key": f"idem-it-{uuid4().hex}"},
    )
    assert decision.json()["decision"] == "blocked"

    # A token naming tenant 2 is refused by tenant 1's deployment (agent not found under RLS).
    t2_agent = seeded_uuid("t2-agent-1")
    t2_token = issue_token(token_key, t2.tenant_id, t2_agent, now, 600)
    refused = client.get(
        f"/v1/verifications/{vid}", headers={"Authorization": f"Bearer {t2_token}"}
    )
    assert refused.status_code == 401

    # Each request is audited under its own server-generated correlation ID, never the client's.
    sink = PostgresAuditSink(t1.audit, t1.app)
    assert sink.list_by_correlation(_ctx(t1), corr) == []
    per_request = [
        [e.event_type for e in sink.list_by_correlation(_ctx(t1), r.headers["X-Correlation-Id"])]
        for r in (accepted, duplicate, created, decision)
    ]
    assert per_request == [
        ["webhook.accepted", "ticket.upserted"],
        ["webhook.duplicate"],
        ["verification.created"],
        ["authorization.decided"],
    ]
    assert verify_chain(read_chain(t1.app, t1.tenant_id)).valid


def test_verification_and_its_audit_event_commit_together(
    owner: Engine, tenants: tuple[TenantLogins, TenantLogins], monkeypatch: pytest.MonkeyPatch
) -> None:
    """An audit failure rolls the verification back, so a retry creates exactly one (CR-001)."""
    t1, _ = tenants
    token_key = b"integration-test-token-key-0123456789"
    webhook_secret = b"integration-test-webhook-secret-01"
    secrets = InMemorySecretProvider({"agent_token_key": token_key, t1.secret_ref: webhook_secret})
    services = build_postgres_services(t1.app, t1.audit, secrets, InMemoryKeyValueStore())
    client = TestClient(create_app(services), raise_server_exceptions=False)
    now = int(datetime.now(UTC).timestamp())
    auth = {
        "Authorization": f"Bearer {issue_token(token_key, t1.tenant_id, seeded_uuid('t1-agent-1'), now, 600)}"  # noqa: E501
    }
    external = f"T-{uuid4().hex[:10]}"
    body = json.dumps(
        {
            "external_event_id": f"evt-{uuid4().hex}",
            "source_vendor": "generic_rest",
            "event_type": "ticket_created",
            "occurred_at": "2026-12-14T12:00:00+00:00",
            "ticket_id": external,
            "claimed_employee_id": "EMP-1001",
            "requested_operation": "password_reset",
        }
    ).encode()
    target = "/v1/integrations/generic_rest/events"
    sig = sign(webhook_secret, t1.credential_id, str(now), "POST", target, body)
    posted = client.post(
        target,
        content=body,
        headers={
            "X-TrustDesk-Credential-Id": t1.credential_id,
            "X-TrustDesk-Timestamp": str(now),
            "X-TrustDesk-Signature": sig,
            "Idempotency-Key": f"idem-{uuid4().hex}",
            "Content-Type": "application/json",
        },
    )
    assert posted.status_code == 202, posted.text

    real_record = services.audit.record

    def record_then_fail(*args: Any, **kwargs: Any) -> Any:
        real_record(*args, **kwargs)
        raise RuntimeError("audit write lost")

    def count() -> int:
        with owner.connect() as conn:
            return int(
                conn.execute(
                    text(
                        "SELECT count(*) FROM verification_sessions v JOIN tickets t "
                        "ON t.tenant_id = v.tenant_id AND t.ticket_pk = v.ticket_pk "
                        "WHERE t.external_ticket_id = :ext"
                    ),
                    {"ext": external},
                ).scalar_one()
            )

    request = {"ticket_id": external, "employee_id": "EMP-1001", "operation": "password_reset"}
    headers = {**auth, "Idempotency-Key": f"idem-{uuid4().hex}"}
    monkeypatch.setattr(services.audit, "record", record_then_fail)
    failed = client.post("/v1/verifications", json=request, headers=headers)
    assert failed.status_code == 500
    assert count() == 0
    assert services.audit.list_by_correlation(_ctx(t1), failed.headers["X-Correlation-Id"]) == []

    monkeypatch.setattr(services.audit, "record", real_record)
    retried = client.post("/v1/verifications", json=request, headers=headers)
    assert retried.status_code == 201, retried.text
    assert count() == 1
    assert verify_chain(read_chain(t1.app, t1.tenant_id)).valid
