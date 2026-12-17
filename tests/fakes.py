"""In-memory fakes for the frozen interfaces (S1-00).

Use these to build and test your story before the real implementation lands. The contract tests in
tests/contracts run against both the fakes and, later, the real implementations.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from itertools import product
from uuid import UUID, uuid4

from core.errors import (
    InvalidEvent,
    InvalidSecretRef,
    InvalidTransition,
    NotFound,
    SecretNotFound,
)
from core.interfaces import MAX_DIRECTORY_RESULTS
from core.models import (
    AdapterHealth,
    AuditEvent,
    AuthMethod,
    DecisionKind,
    DirectoryIdentity,
    EventType,
    HealthStatus,
    MediaState,
    NormalizedEvent,
    OperationType,
    PolicyDecision,
    PolicyInput,
    Ticket,
    Verification,
    VerificationStatus,
    WebhookCredential,
)
from core.redaction import redact_mapping
from core.tenancy import Role, TenantContext, require_context


class FixedClock:
    def __init__(self, now: datetime | None = None) -> None:
        self._now = now or datetime(2026, 12, 14, 12, 0, tzinfo=UTC)

    def now(self) -> datetime:
        return self._now

    def advance(self, delta: timedelta) -> None:
        self._now += delta


class InMemoryTicketRepository:
    def __init__(self) -> None:
        self._by_id: dict[tuple[UUID, UUID], Ticket] = {}
        self._by_external: dict[tuple[UUID, str, str], UUID] = {}

    def upsert_from_event(self, ctx: TenantContext, event: NormalizedEvent) -> Ticket:
        tenant = require_context(ctx).tenant_id
        if event.ticket_id is None:
            raise InvalidEvent("event has no ticket_id")
        key = (tenant, event.source_vendor, event.ticket_id)
        existing = self._by_external.get(key)
        if existing is not None:
            return self._by_id[(tenant, existing)]
        ticket = Ticket(
            ticket_id=uuid4(),
            source_vendor=event.source_vendor,
            external_ticket_id=event.ticket_id,
            claimed_employee_id=event.claimed_employee_id,
            assigned_agent_ref=event.assigned_agent_id,
            requested_operation=event.requested_operation,
        )
        self._by_id[(tenant, ticket.ticket_id)] = ticket
        self._by_external[key] = ticket.ticket_id
        return ticket

    def get(self, ctx: TenantContext, ticket_id: UUID) -> Ticket:
        tenant = require_context(ctx).tenant_id
        try:
            return self._by_id[(tenant, ticket_id)]
        except KeyError:
            raise NotFound("ticket not found") from None

    def find_by_external_id(self, ctx: TenantContext, external_ticket_id: str) -> list[Ticket]:
        tenant = require_context(ctx).tenant_id
        return [
            self._by_id[(tenant, ticket_id)]
            for (t, _vendor, external), ticket_id in sorted(self._by_external.items())
            if t == tenant and external == external_ticket_id
        ]


class FailingTicketRepository(InMemoryTicketRepository):
    """Simulates an internal processing failure (S1-08 AC06)."""

    def upsert_from_event(self, ctx: TenantContext, event: NormalizedEvent) -> Ticket:
        require_context(ctx)
        raise RuntimeError("database unavailable")


@dataclass(frozen=True, slots=True)
class InMemoryInboundRecord:
    receipt_id: UUID
    status: str
    duplicate: bool
    same_payload: bool = True


class InMemoryInboundEventStore:
    def __init__(self) -> None:
        self.events: dict[tuple[UUID, UUID, str], dict[str, object]] = {}

    @contextmanager
    def transaction(self) -> Iterator[None]:
        """Roll this store back on error, as the PostgreSQL processing transaction would."""
        snapshot = {key: dict(value) for key, value in self.events.items()}
        try:
            yield
        except BaseException:
            self.events = snapshot
            raise

    def record(
        self,
        ctx: TenantContext,
        integration_id: UUID,
        event: NormalizedEvent,
        payload: Mapping[str, object],
        payload_hash: bytes,
    ) -> InMemoryInboundRecord:
        key = (require_context(ctx).tenant_id, integration_id, event.external_event_id)
        existing = self.events.get(key)
        if existing is not None:
            return InMemoryInboundRecord(
                existing["receipt_id"],  # type: ignore[arg-type]
                str(existing["status"]),
                True,
                existing["payload_hash"] == payload_hash,
            )
        receipt = uuid4()
        self.events[key] = {
            "receipt_id": receipt,
            "status": "accepted",
            "payload": dict(payload),
            "payload_hash": payload_hash,
            "failure_reason": None,
        }
        return InMemoryInboundRecord(receipt, "accepted", False)

    def claim(self, ctx: TenantContext, integration_id: UUID, external_event_id: str) -> bool:
        key = (require_context(ctx).tenant_id, integration_id, external_event_id)
        if self.events[key]["status"] not in ("accepted", "dead_letter"):
            return False
        self.events[key]["status"] = "processed"
        self.events[key]["failure_reason"] = None
        return True

    def mark(
        self,
        ctx: TenantContext,
        integration_id: UUID,
        external_event_id: str,
        status: str,
        failure_reason: str | None = None,
    ) -> None:
        key = (require_context(ctx).tenant_id, integration_id, external_event_id)
        if self.events[key]["status"] not in ("accepted", "dead_letter"):
            return  # like PostgreSQL: never overwrite a processed event
        self.events[key]["status"] = status
        self.events[key]["failure_reason"] = failure_reason


class InMemoryWebhookCredentialResolver:
    def __init__(self, credentials: Sequence[WebhookCredential]) -> None:
        self._by_id = {c.credential_id: c for c in credentials}

    def resolve(self, credential_id: str) -> WebhookCredential:
        try:
            return self._by_id[credential_id]
        except KeyError:
            raise NotFound("webhook credential not found") from None


class InMemoryAgentDirectory:
    def __init__(self, agents: Mapping[tuple[UUID, UUID], Role]) -> None:
        self._agents = dict(agents)

    def active_role(self, tenant_id: UUID, agent_id: UUID) -> Role | None:
        return self._agents.get((tenant_id, agent_id))


class InMemoryAuthMethodReader:
    def __init__(self, methods: Mapping[tuple[UUID, UUID], Sequence[AuthMethod]] | None = None):
        self._methods = dict(methods or {})

    def list_methods(self, ctx: TenantContext, identity_id: UUID) -> Sequence[AuthMethod]:
        return list(self._methods.get((require_context(ctx).tenant_id, identity_id), []))


class InMemoryVerificationRepository:
    def __init__(self) -> None:
        self._items: dict[tuple[UUID, UUID], Verification] = {}

    def add(self, ctx: TenantContext, verification: Verification) -> Verification:
        tenant = require_context(ctx).tenant_id
        self._items[(tenant, verification.verification_id)] = verification
        return verification

    def get(self, ctx: TenantContext, verification_id: UUID) -> Verification:
        tenant = require_context(ctx).tenant_id
        try:
            return self._items[(tenant, verification_id)]
        except KeyError:
            raise NotFound("verification not found") from None

    def update_status(
        self, ctx: TenantContext, verification_id: UUID, status: VerificationStatus
    ) -> Verification:
        current = self.get(ctx, verification_id)
        open_statuses = (VerificationStatus.CREATED, VerificationStatus.PENDING)
        if status is not current.status and current.status not in open_statuses:
            raise InvalidTransition("verification status transition is not allowed")
        updated = Verification(
            verification_id=current.verification_id,
            ticket_id=current.ticket_id,
            identity_id=current.identity_id,
            operation=current.operation,
            requested_by_agent_id=current.requested_by_agent_id,
            status=status,
            expires_at=current.expires_at,
        )
        self._items[(require_context(ctx).tenant_id, verification_id)] = updated
        return updated


class InMemoryAuditSink:
    def __init__(self) -> None:
        self._events: list[tuple[UUID, AuditEvent]] = []

    def record(
        self,
        ctx: TenantContext,
        *,
        event_type: str,
        outcome: str,
        target: str | None = None,
        detail: Mapping[str, object] | None = None,
    ) -> AuditEvent:
        checked = require_context(ctx)
        event = AuditEvent(
            event_id=uuid4(),
            occurred_at=datetime.now(UTC),
            event_type=event_type,
            correlation_id=checked.correlation_id,
            outcome=outcome,
            actor=str(checked.agent_id),
            target=target,
            detail=redact_mapping(detail or {}),
        )
        self._events.append((checked.tenant_id, event))
        return event

    def list_by_correlation(self, ctx: TenantContext, correlation_id: str) -> Sequence[AuditEvent]:
        tenant = require_context(ctx).tenant_id
        return [e for t, e in self._events if t == tenant and e.correlation_id == correlation_id]


class FakeTicketingAdapter:
    vendor = "generic_rest"
    is_mock = True
    _REQUIRED = ("external_event_id", "source_vendor", "event_type", "occurred_at")

    def __init__(self) -> None:
        self._tickets: dict[str, NormalizedEvent] = {}

    def normalize(self, raw: Mapping[str, object]) -> NormalizedEvent:
        missing = [k for k in self._REQUIRED if not raw.get(k)]
        if missing:
            raise InvalidEvent(f"missing required fields: {', '.join(missing)}")
        try:
            event_type = EventType(str(raw["event_type"]))
        except ValueError:
            raise InvalidEvent(f"unknown event_type: {raw['event_type']!r}") from None
        try:
            occurred_at = datetime.fromisoformat(str(raw["occurred_at"]))
        except ValueError:
            raise InvalidEvent("occurred_at is not ISO 8601") from None
        if occurred_at.tzinfo is None:
            raise InvalidEvent("occurred_at must include a timezone")
        operation: OperationType | None = None
        if raw.get("requested_operation"):
            try:
                operation = OperationType(str(raw["requested_operation"]))
            except ValueError:
                raise InvalidEvent(
                    f"unmapped requested_operation: {raw['requested_operation']!r}"
                ) from None

        def opt(key: str) -> str | None:
            value = raw.get(key)
            return str(value) if value else None

        event = NormalizedEvent(
            external_event_id=str(raw["external_event_id"]),
            source_vendor=str(raw["source_vendor"]),
            event_type=event_type,
            occurred_at=occurred_at,
            ticket_id=opt("ticket_id"),
            communication_session=opt("communication_session"),
            claimed_employee_id=opt("claimed_employee_id"),
            assigned_agent_id=opt("assigned_agent_id"),
            requested_operation=operation,
        )
        if event.ticket_id:
            self._tickets[event.ticket_id] = event
        return event

    def fetch_ticket(self, external_ticket_id: str) -> NormalizedEvent:
        try:
            return self._tickets[external_ticket_id]
        except KeyError:
            raise NotFound("ticket not found at vendor") from None

    def update_status(self, external_ticket_id: str, status: str) -> None:
        if external_ticket_id not in self._tickets:
            raise NotFound("ticket not found at vendor")

    def health(self) -> AdapterHealth:
        return AdapterHealth(name=self.vendor, status=HealthStatus.OK, is_mock=self.is_mock)


class InMemoryDirectoryProvider:
    def __init__(self, identities: Mapping[UUID, Sequence[DirectoryIdentity]]) -> None:
        self._by_tenant = {tenant: list(items) for tenant, items in identities.items()}

    def search(
        self, ctx: TenantContext, query: str, limit: int = 10
    ) -> Sequence[DirectoryIdentity]:
        tenant = require_context(ctx).tenant_id
        cap = max(1, min(limit, MAX_DIRECTORY_RESULTS))
        needle = query.strip().lower()
        if not needle:
            return []
        matches = [
            i
            for i in self._by_tenant.get(tenant, [])
            if needle in i.display_name.lower() or needle == (i.employee_id or "").lower()
        ]
        return matches[:cap]

    def get(self, ctx: TenantContext, directory_object_id: str) -> DirectoryIdentity:
        tenant = require_context(ctx).tenant_id
        for identity in self._by_tenant.get(tenant, []):
            if identity.directory_object_id == directory_object_id:
                return identity
        raise NotFound("identity not found")


class AlwaysBlockedPolicyEngine:
    """Sprint 1 policy: nothing is ever granted (S1-12 AC02). Replaced in S1-12."""

    version = 1

    def evaluate(self, ctx: TenantContext, policy_input: PolicyInput) -> PolicyDecision:
        require_context(ctx)
        reasons: list[str] = []
        if not policy_input.evidence_valid or policy_input.verification_status not in (
            VerificationStatus.VERIFIED,
        ):
            reasons.append("no valid verified evidence")
        if policy_input.media is not MediaState.CLEAN_SIGNAL:
            reasons.append(f"media evidence is not clean ({policy_input.media.value})")
        reasons.append("grants are disabled in Sprint 1")
        return PolicyDecision(DecisionKind.BLOCKED, tuple(reasons), self.version)


class InMemorySecretProvider:
    def __init__(self, secrets: Mapping[str, bytes]) -> None:
        self._secrets = dict(secrets)

    def get(self, secret_ref: str) -> bytes:
        if not secret_ref or "/" in secret_ref or secret_ref.startswith("."):
            raise InvalidSecretRef("secret reference has an invalid format")
        try:
            return self._secrets[secret_ref]
        except KeyError:
            raise SecretNotFound(f"secret {secret_ref!r} not found") from None


def all_policy_inputs() -> list[PolicyInput]:
    """Every combination of the enumerations, for exhaustive 'never granted' tests."""
    from core.models import SocialEngineeringState

    return [
        PolicyInput(op, status, evidence, media, social)
        for op, status, evidence, media, social in product(
            OperationType,
            VerificationStatus,
            (True, False),
            MediaState,
            SocialEngineeringState,
        )
    ]
