"""Verification sessions: create, read, cancel (S1-07 endpoints; S1-11 extends the state machine).

A session binds tenant, ticket, resolved employee identity, requested operation and requesting
agent, and expires. Ticket claims are claims: a mismatch with the employee or operation requested
by the agent is a 409 that needs explicit confirmation (S1-11 AC04), never a silent override.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from contextlib import AbstractContextManager, nullcontext
from datetime import datetime, timedelta
from typing import Protocol
from uuid import UUID, uuid4

from core.clock import Clock
from core.errors import Conflict, InvalidTransition, NotFound
from core.interfaces import (
    MAX_DIRECTORY_RESULTS,
    AuditSink,
    DirectoryProvider,
    TicketRepository,
    VerificationRepository,
)
from core.models import DirectoryIdentity, OperationType, Ticket, Verification, VerificationStatus
from core.tenancy import TenantContext

DEFAULT_SESSION_TTL = timedelta(minutes=15)
# Opens one transaction shared by repositories and the audit sink; a no-op for in-memory stores.
TransactionFactory = Callable[[], AbstractContextManager[object]]
OPEN_STATUSES = frozenset({VerificationStatus.CREATED, VerificationStatus.PENDING})


class TicketLookup(Protocol):
    """Lookup of a ticket by its vendor ticket ID; implemented by the ticket repositories."""

    def find_by_external_id(
        self, ctx: TenantContext, external_ticket_id: str
    ) -> Sequence[Ticket]: ...


def effective_status(verification: Verification, now: datetime) -> VerificationStatus:
    """An open session past its expiry is EXPIRED even before that is persisted (S1-11 AC05)."""
    if verification.status in OPEN_STATUSES and now >= verification.expires_at:
        return VerificationStatus.EXPIRED
    return verification.status


class VerificationService:
    """Business rules for verification sessions; the API layer only maps HTTP to these calls."""

    def __init__(
        self,
        tickets: TicketRepository,
        ticket_lookup: TicketLookup,
        verifications: VerificationRepository,
        directory: DirectoryProvider,
        audit: AuditSink,
        clock: Clock,
        ttl: timedelta = DEFAULT_SESSION_TTL,
        transaction: TransactionFactory = nullcontext,
    ) -> None:
        self._transaction = transaction
        self._tickets = tickets
        self._ticket_lookup = ticket_lookup
        self._verifications = verifications
        self._directory = directory
        self._audit = audit
        self._clock = clock
        self._ttl = ttl

    def create(
        self, ctx: TenantContext, ticket_ref: str, employee_id: str, operation: OperationType
    ) -> Verification:
        """Create a session. Raises NotFound (ticket or employee) or Conflict (mismatch)."""
        ticket = self._resolve_ticket(ctx, ticket_ref)
        identity = self._resolve_employee(ctx, employee_id)
        mismatch = _mismatch(ticket, employee_id, operation)
        if mismatch is not None:
            self._audit.record(
                ctx,
                event_type="verification.create_rejected",
                outcome="rejected",
                target=f"ticket:{ticket.ticket_id}",
                detail={"reason": mismatch, "operation": operation},
            )
            raise Conflict(f"{mismatch}; explicit confirmation is required")
        if identity.identity_id is None:
            raise NotFound("employee not found")
        with self._transaction():
            created = self._verifications.add(
                ctx,
                Verification(
                    verification_id=uuid4(),
                    ticket_id=ticket.ticket_id,
                    identity_id=identity.identity_id,
                    operation=operation,
                    requested_by_agent_id=ctx.agent_id,
                    status=VerificationStatus.CREATED,
                    expires_at=self._clock.now() + self._ttl,
                ),
            )
            self._audit.record(
                ctx,
                event_type="verification.created",
                outcome="success",
                target=f"verification:{created.verification_id}",
                detail={
                    "ticket_id": str(ticket.ticket_id),
                    "directory_id": identity.directory_object_id,
                    "operation": operation,
                    "expires_at": created.expires_at,
                },
            )
        return created

    def get(self, ctx: TenantContext, verification_id: UUID) -> Verification:
        """Session by ID. Raises NotFound for unknown or other-tenant IDs alike."""
        return self._verifications.get(ctx, verification_id)

    def cancel(self, ctx: TenantContext, verification_id: UUID) -> Verification:
        """Cancel an open session. A closed or expired session raises InvalidTransition."""
        current = self._verifications.get(ctx, verification_id)
        status = effective_status(current, self._clock.now())
        target = f"verification:{verification_id}"
        if status not in OPEN_STATUSES:
            self._audit.record(
                ctx,
                event_type="verification.cancel_rejected",
                outcome="rejected",
                target=target,
                detail={"status": status},
            )
            raise InvalidTransition(f"a {status.value} verification cannot be cancelled")
        with self._transaction():
            updated = self._verifications.update_status(
                ctx, verification_id, VerificationStatus.CANCELLED
            )
            self._audit.record(
                ctx,
                event_type="verification.cancelled",
                outcome="success",
                target=target,
                detail={"previous_status": status},
            )
        return updated

    def now(self) -> datetime:
        """Current time from the service clock (for expires_in in responses)."""
        return self._clock.now()

    def _resolve_ticket(self, ctx: TenantContext, ticket_ref: str) -> Ticket:
        try:
            return self._tickets.get(ctx, UUID(ticket_ref))
        except ValueError:
            pass
        matches = self._ticket_lookup.find_by_external_id(ctx, ticket_ref)
        if not matches:
            raise NotFound("ticket not found")
        if len(matches) > 1:
            raise Conflict("ticket ID is ambiguous across vendors; use the TrustDesk ticket ID")
        return matches[0]

    def _resolve_employee(self, ctx: TenantContext, employee_id: str) -> DirectoryIdentity:
        candidates = [
            identity
            for identity in self._directory.search(ctx, employee_id, MAX_DIRECTORY_RESULTS)
            if identity.employee_id == employee_id
        ]
        if not candidates:
            raise NotFound("employee not found")
        if len(candidates) > 1:
            raise Conflict("employee ID matches several directory identities")
        return candidates[0]


def _mismatch(ticket: Ticket, employee_id: str, operation: OperationType) -> str | None:
    if ticket.claimed_employee_id and ticket.claimed_employee_id != employee_id:
        return "ticket identifies a different employee"
    if ticket.requested_operation and ticket.requested_operation is not operation:
        return "ticket requests a different operation"
    return None
