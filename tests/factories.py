"""Test data builders. Everything here is fictional."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID, uuid4

from core.models import EventType, NormalizedEvent, OperationType
from core.tenancy import Role, TenantContext


def make_ctx(
    tenant_id: UUID | None = None,
    role: Role = Role.HELP_DESK_AGENT,
    correlation_id: str = "corr-test-1",
) -> TenantContext:
    return TenantContext(
        tenant_id=tenant_id or uuid4(),
        agent_id=uuid4(),
        role=role,
        correlation_id=correlation_id,
    )


def make_event(
    ticket_id: str = "T-1",
    vendor: str = "generic_rest",
    external_event_id: str | None = None,
) -> NormalizedEvent:
    return NormalizedEvent(
        external_event_id=external_event_id or f"evt-{uuid4()}",
        source_vendor=vendor,
        event_type=EventType.TICKET_CREATED,
        occurred_at=datetime(2026, 12, 14, 12, 0, tzinfo=UTC),
        ticket_id=ticket_id,
        claimed_employee_id="EMP-1001",
        requested_operation=OperationType.PASSWORD_RESET,
    )
