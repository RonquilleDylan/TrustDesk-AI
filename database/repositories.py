"""Tenant-scoped PostgreSQL repositories (S1-05).

Rules every method follows:
  * The first argument is a TenantContext; require_context() rejects a missing one before any
    SQL runs, so no unscoped query is ever issued (S1-05 AC05).
  * Every statement filters or writes tenant_id = :tenant_id taken from the context, never from
    request data (AC03). Row-level security enforces the same boundary in the database.
  * A row in another tenant is reported as NotFound, exactly like a missing row (AC02).
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from sqlalchemy import Engine, text
from sqlalchemy.exc import DBAPIError

from core.errors import InvalidEvent, InvalidTransition, NotFound
from core.interfaces import MAX_DIRECTORY_RESULTS
from core.models import (
    AuthMethod,
    DirectoryIdentity,
    NormalizedEvent,
    OperationType,
    Ticket,
    Verification,
    VerificationStatus,
    WebhookCredential,
)
from core.tenancy import Role, TenantContext, require_context
from database.transaction import connect

# Ticket and verification queries select the columns _ticket() and _verification() read. They
# are written out in each statement so every SQL string is a literal (no interpolation into text()).
# PostgreSQL raise_exception: the trigger message is the transition rule that failed.
_RAISE_EXCEPTION = "P0001"


def _ticket(row: Any) -> Ticket:
    return Ticket(
        ticket_id=row.ticket_pk,
        source_vendor=row.source_vendor,
        external_ticket_id=row.external_ticket_id,
        claimed_employee_id=row.claimed_employee_ref,
        assigned_agent_ref=row.assigned_agent_ref,
        requested_operation=OperationType(row.requested_operation)
        if row.requested_operation
        else None,
        status=row.status,
    )


def _verification(row: Any) -> Verification:
    return Verification(
        verification_id=row.verification_id,
        ticket_id=row.ticket_pk,
        identity_id=row.identity_id,
        operation=OperationType(row.operation),
        requested_by_agent_id=row.requested_by_agent_id,
        status=VerificationStatus(row.status),
        expires_at=row.expires_at,
    )


class PostgresTicketRepository:
    """TicketRepository backed by the tickets table."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def upsert_from_event(self, ctx: TenantContext, event: NormalizedEvent) -> Ticket:
        """Create the ticket for (vendor, external id) in ctx's tenant, or return the existing one.

        The claimed employee is resolved to a directory identity only when exactly one identity
        in the tenant has that employee ID; the claim itself is always kept verbatim.
        """
        tenant = require_context(ctx).tenant_id
        if event.ticket_id is None:
            raise InvalidEvent("event has no ticket_id")
        params = {
            "tenant_id": tenant,
            "vendor": event.source_vendor,
            "external": event.ticket_id,
            "employee": event.claimed_employee_id,
            "agent_ref": event.assigned_agent_id,
            "operation": event.requested_operation.value if event.requested_operation else None,
        }
        with connect(self._engine, write=True) as conn:
            conn.execute(
                text(
                    """
                    INSERT INTO tickets (tenant_id, source_vendor, external_ticket_id,
                        claimed_employee_ref, assigned_agent_ref, requested_operation,
                        claimed_identity_id, assigned_agent_id)
                    VALUES (:tenant_id, :vendor, :external, :employee, :agent_ref, :operation,
                        CAST((SELECT min(CAST(d.identity_id AS text)) FROM directory_identities d
                              WHERE d.tenant_id = :tenant_id AND d.employee_id = :employee
                              HAVING count(*) = 1) AS uuid),
                        (SELECT a.agent_id FROM agents a
                         WHERE a.tenant_id = :tenant_id AND a.external_ref = :agent_ref))
                    ON CONFLICT (tenant_id, source_vendor, external_ticket_id) DO NOTHING
                    """
                ),
                params,
            )
            row = conn.execute(
                text(
                    """
                    SELECT ticket_pk, source_vendor, external_ticket_id, claimed_employee_ref,
                        assigned_agent_ref, requested_operation, status
                    FROM tickets
                    WHERE tenant_id = :tenant_id AND source_vendor = :vendor
                      AND external_ticket_id = :external
                    """
                ),
                params,
            ).one()
        return _ticket(row)

    def get(self, ctx: TenantContext, ticket_id: UUID) -> Ticket:
        """Ticket by internal ID. Raises NotFound if absent or in another tenant."""
        tenant = require_context(ctx).tenant_id
        with connect(self._engine, write=False) as conn:
            row = conn.execute(
                text(
                    """
                    SELECT ticket_pk, source_vendor, external_ticket_id, claimed_employee_ref,
                        assigned_agent_ref, requested_operation, status
                    FROM tickets
                    WHERE tenant_id = :tenant_id AND ticket_pk = :ticket_id
                    """
                ),
                {"tenant_id": tenant, "ticket_id": ticket_id},
            ).one_or_none()
        if row is None:
            raise NotFound("ticket not found")
        return _ticket(row)

    def find_by_external_id(self, ctx: TenantContext, external_ticket_id: str) -> Sequence[Ticket]:
        """Every ticket in ctx's tenant with this vendor ticket ID (one per vendor at most)."""
        tenant = require_context(ctx).tenant_id
        with connect(self._engine, write=False) as conn:
            rows = conn.execute(
                text(
                    """
                    SELECT ticket_pk, source_vendor, external_ticket_id, claimed_employee_ref,
                        assigned_agent_ref, requested_operation, status
                    FROM tickets
                    WHERE tenant_id = :tenant_id AND external_ticket_id = :external
                    ORDER BY source_vendor
                    """
                ),
                {"tenant_id": tenant, "external": external_ticket_id},
            ).all()
        return [_ticket(r) for r in rows]


class PostgresVerificationRepository:
    """VerificationRepository backed by verification_sessions.

    The database assigns verification_id and the initial status; add() returns the stored row.
    """

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def add(self, ctx: TenantContext, verification: Verification) -> Verification:
        """Insert a new session in status created. Raises ValueError for any other status."""
        tenant = require_context(ctx).tenant_id
        if verification.status is not VerificationStatus.CREATED:
            raise ValueError("new verification sessions start in status 'created'")
        with connect(self._engine, write=True) as conn:
            row = conn.execute(
                text(
                    """
                    INSERT INTO verification_sessions (tenant_id, ticket_pk, identity_id,
                        operation, requested_by_agent_id, expires_at)
                    VALUES (:tenant_id, :ticket_id, :identity_id, :operation, :agent_id,
                        :expires_at)
                    RETURNING verification_id, ticket_pk, identity_id, operation,
                        requested_by_agent_id, status, expires_at
                    """
                ),
                {
                    "tenant_id": tenant,
                    "ticket_id": verification.ticket_id,
                    "identity_id": verification.identity_id,
                    "operation": verification.operation.value,
                    "agent_id": verification.requested_by_agent_id,
                    "expires_at": verification.expires_at,
                },
            ).one()
        return _verification(row)

    def get(self, ctx: TenantContext, verification_id: UUID) -> Verification:
        """Session by ID. Raises NotFound if absent or in another tenant."""
        tenant = require_context(ctx).tenant_id
        with connect(self._engine, write=False) as conn:
            row = conn.execute(
                text(
                    """
                    SELECT verification_id, ticket_pk, identity_id, operation,
                        requested_by_agent_id, status, expires_at
                    FROM verification_sessions
                    WHERE tenant_id = :tenant_id AND verification_id = :verification_id
                    """
                ),
                {"tenant_id": tenant, "verification_id": verification_id},
            ).one_or_none()
        if row is None:
            raise NotFound("verification not found")
        return _verification(row)

    def update_status(
        self, ctx: TenantContext, verification_id: UUID, status: VerificationStatus
    ) -> Verification:
        """Persist a status change. The database trigger rejects disallowed transitions.

        Raises NotFound (absent or other tenant) or InvalidTransition (state left unchanged).
        """
        tenant = require_context(ctx).tenant_id
        try:
            with connect(self._engine, write=True) as conn:
                row = conn.execute(
                    text(
                        """
                        UPDATE verification_sessions SET status = :status
                        WHERE tenant_id = :tenant_id AND verification_id = :verification_id
                        RETURNING verification_id, ticket_pk, identity_id, operation,
                            requested_by_agent_id, status, expires_at
                        """
                    ),
                    {"tenant_id": tenant, "verification_id": verification_id, "status": status},
                ).one_or_none()
        except DBAPIError as exc:
            if getattr(exc.orig, "sqlstate", None) == _RAISE_EXCEPTION:
                raise InvalidTransition("verification status transition is not allowed") from None
            raise
        if row is None:
            raise NotFound("verification not found")
        return _verification(row)


@dataclass(frozen=True, slots=True)
class InboundRecord:
    """Stored inbound event. duplicate is True when an earlier delivery already created it."""

    receipt_id: UUID
    status: str
    duplicate: bool
    # False only for a duplicate whose stored body hash differs from this delivery's.
    same_payload: bool = True


class PostgresInboundEventRepository:
    """Idempotent store of inbound webhook events (S1-08 AC04, AC06)."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def record(
        self,
        ctx: TenantContext,
        integration_id: UUID,
        event: NormalizedEvent,
        payload: Mapping[str, object],
        payload_hash: bytes,
    ) -> InboundRecord:
        """Insert once per (tenant, integration, external_event_id); a repeat returns the first."""
        tenant = require_context(ctx).tenant_id
        params = {
            "tenant_id": tenant,
            "integration_id": integration_id,
            "vendor": event.source_vendor,
            "external_event_id": event.external_event_id,
            "payload": json.dumps(payload),
            "payload_hash": payload_hash,
        }
        with connect(self._engine, write=True) as conn:
            created = conn.execute(
                text(
                    """
                    INSERT INTO inbound_events (tenant_id, integration_id, source_vendor,
                        external_event_id, payload, payload_hash)
                    VALUES (:tenant_id, :integration_id, :vendor, :external_event_id,
                        CAST(:payload AS jsonb), :payload_hash)
                    ON CONFLICT (tenant_id, integration_id, external_event_id) DO NOTHING
                    RETURNING receipt_id, status
                    """
                ),
                params,
            ).one_or_none()
            if created is not None:
                return InboundRecord(created.receipt_id, created.status, duplicate=False)
            existing = conn.execute(
                text(
                    "SELECT receipt_id, status, payload_hash FROM inbound_events "
                    "WHERE tenant_id = :tenant_id "
                    "AND integration_id = :integration_id "
                    "AND external_event_id = :external_event_id"
                ),
                params,
            ).one()
        stored_hash = existing.payload_hash
        same = stored_hash is None or bytes(stored_hash) == payload_hash
        return InboundRecord(
            existing.receipt_id, existing.status, duplicate=True, same_payload=same
        )

    def claim(self, ctx: TenantContext, integration_id: UUID, external_event_id: str) -> bool:
        """Mark an unfinished event processed; False if it is already processed (or in flight).

        Run inside the processing transaction: the row lock makes a concurrent redelivery wait,
        then see 'processed' and skip; a rollback leaves the event unfinished for a retry.
        """
        tenant = require_context(ctx).tenant_id
        with connect(self._engine, write=True) as conn:
            row = conn.execute(
                text(
                    """
                    UPDATE inbound_events SET status = 'processed', failure_reason = NULL
                    WHERE tenant_id = :tenant_id AND integration_id = :integration_id
                      AND external_event_id = :external_event_id
                      AND status IN ('accepted', 'dead_letter')
                    RETURNING receipt_id
                    """
                ),
                {
                    "tenant_id": tenant,
                    "integration_id": integration_id,
                    "external_event_id": external_event_id,
                },
            ).one_or_none()
        return row is not None

    def mark(
        self,
        ctx: TenantContext,
        integration_id: UUID,
        external_event_id: str,
        status: str,
        failure_reason: str | None = None,
    ) -> None:
        """Set dead_letter (or rejected) with a safe reason, only while the event is unfinished.

        Never overwrites 'processed', so a failed concurrent attempt cannot undo a success.
        """
        tenant = require_context(ctx).tenant_id
        with connect(self._engine, write=True) as conn:
            conn.execute(
                text(
                    """
                    UPDATE inbound_events SET status = :status, failure_reason = :reason
                    WHERE tenant_id = :tenant_id AND integration_id = :integration_id
                      AND external_event_id = :external_event_id
                      AND status IN ('accepted', 'dead_letter')
                    """
                ),
                {
                    "tenant_id": tenant,
                    "integration_id": integration_id,
                    "external_event_id": external_event_id,
                    "status": status,
                    "reason": failure_reason,
                },
            )


class PostgresWebhookCredentialResolver:
    """WebhookCredentialResolver over integration_settings.

    Runs before a TenantContext exists; the database login's RLS binding still limits it to the
    login's own tenant, so a credential of another deployment's tenant is simply not found.
    """

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def resolve(self, credential_id: str) -> WebhookCredential:
        """Exactly one enabled ticketing credential, or NotFound."""
        with connect(self._engine, write=False) as conn:
            rows = conn.execute(
                text(
                    """
                    SELECT credential_id, integration_id, tenant_id, vendor, adapter, secret_ref
                    FROM integration_settings
                    WHERE credential_id = :credential_id AND enabled AND kind = 'ticketing'
                    """
                ),
                {"credential_id": credential_id},
            ).all()
        if len(rows) != 1:
            raise NotFound("webhook credential not found")
        (row,) = rows
        return WebhookCredential(
            credential_id=row.credential_id,
            integration_id=row.integration_id,
            tenant_id=row.tenant_id,
            source_vendor=row.vendor,
            adapter=row.adapter,
            secret_ref=row.secret_ref,
        )


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class PostgresDirectoryProvider:
    """DirectoryProvider over the seeded directory_identities table (Sprint 1 lab directory)."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def search(
        self, ctx: TenantContext, query: str, limit: int = 10
    ) -> Sequence[DirectoryIdentity]:
        """Exact employee ID or display-name substring matches; never auto-selects one."""
        tenant = require_context(ctx).tenant_id
        needle = query.strip()
        if not needle:
            return []
        cap = max(1, min(limit, MAX_DIRECTORY_RESULTS))
        with connect(self._engine, write=False) as conn:
            rows = conn.execute(
                text(
                    """
                    SELECT d.identity_id, d.directory_object_id, d.display_name, d.employee_id,
                        EXISTS (SELECT 1 FROM credentials c WHERE c.tenant_id = d.tenant_id
                                AND c.identity_id = d.identity_id AND c.revoked_at IS NULL)
                            AS enrolled
                    FROM directory_identities d
                    WHERE d.tenant_id = :tenant_id
                      AND (lower(d.employee_id) = lower(:needle)
                           OR d.display_name ILIKE :pattern ESCAPE '\\')
                    ORDER BY d.display_name, d.directory_object_id
                    LIMIT :cap
                    """
                ),
                {
                    "tenant_id": tenant,
                    "needle": needle,
                    "pattern": f"%{_escape_like(needle)}%",
                    "cap": cap,
                },
            ).all()
        return [_identity(r) for r in rows]

    def get(self, ctx: TenantContext, directory_object_id: str) -> DirectoryIdentity:
        """Identity by immutable directory object ID. Raises NotFound."""
        tenant = require_context(ctx).tenant_id
        with connect(self._engine, write=False) as conn:
            row = conn.execute(
                text(
                    """
                    SELECT d.identity_id, d.directory_object_id, d.display_name, d.employee_id,
                        EXISTS (SELECT 1 FROM credentials c WHERE c.tenant_id = d.tenant_id
                                AND c.identity_id = d.identity_id AND c.revoked_at IS NULL)
                            AS enrolled
                    FROM directory_identities d
                    WHERE d.tenant_id = :tenant_id AND d.directory_object_id = :object_id
                    """
                ),
                {"tenant_id": tenant, "object_id": directory_object_id},
            ).one_or_none()
        if row is None:
            raise NotFound("identity not found")
        return _identity(row)


def _identity(row: Any) -> DirectoryIdentity:
    return DirectoryIdentity(
        directory_object_id=row.directory_object_id,
        display_name=row.display_name,
        employee_id=row.employee_id,
        enrolled=bool(row.enrolled),
        identity_id=row.identity_id,
    )


class PostgresAuthMethodReader:
    """Enrolled, unrevoked authentication methods of an identity (GET /v1/users/{id}/methods)."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def list_methods(self, ctx: TenantContext, identity_id: UUID) -> Sequence[AuthMethod]:
        """Passkey credentials only; public keys are never returned."""
        tenant = require_context(ctx).tenant_id
        with connect(self._engine, write=False) as conn:
            rows = conn.execute(
                text(
                    """
                    SELECT coalesce(label, 'passkey') AS label, device_bound FROM credentials
                    WHERE tenant_id = :tenant_id AND identity_id = :identity_id
                      AND revoked_at IS NULL
                    ORDER BY created_at
                    """
                ),
                {"tenant_id": tenant, "identity_id": identity_id},
            ).all()
        return [AuthMethod("webauthn", r.label, r.device_bound) for r in rows]


class PostgresAgentDirectory:
    """Authoritative agent role and status, checked on every authenticated request."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def active_role(self, tenant_id: UUID, agent_id: UUID) -> Role | None:
        """The agent's role if the agent exists in this tenant and is not disabled, else None."""
        with connect(self._engine, write=False) as conn:
            role = conn.execute(
                text(
                    "SELECT role FROM agents WHERE tenant_id = :tenant_id "
                    "AND agent_id = :agent_id AND disabled_at IS NULL"
                ),
                {"tenant_id": tenant_id, "agent_id": agent_id},
            ).scalar_one_or_none()
        return Role(role) if role is not None else None
