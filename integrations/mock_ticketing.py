"""Generic REST ticketing adapter, MOCK (S1-08 uses normalize(); S1-09 owns the rest).

is_mock is True: the health endpoint and dashboard must label it as a mock, never as a
production integration. Vendor tickets are kept in process memory.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime

from core.errors import InvalidEvent, NotFound
from core.models import AdapterHealth, EventType, HealthStatus, NormalizedEvent, OperationType

_MAX_FIELD_LENGTH = 256
_REQUIRED = ("external_event_id", "source_vendor", "event_type", "occurred_at")
_OPTIONAL = (
    "ticket_id",
    "communication_session",
    "claimed_employee_id",
    "assigned_agent_id",
)


class MockTicketingAdapter:
    """TicketingAdapter for the `generic_rest` payload shape (NormalizedEvent in the contract)."""

    vendor = "generic_rest"
    is_mock = True

    def __init__(self) -> None:
        self._tickets: dict[str, NormalizedEvent] = {}

    def normalize(self, raw: Mapping[str, object]) -> NormalizedEvent:
        """Map a payload to NormalizedEvent. Raises InvalidEvent with a reason safe to return."""
        missing = [k for k in _REQUIRED if not raw.get(k)]
        if missing:
            raise InvalidEvent(f"missing required fields: {', '.join(missing)}")
        for key in (*_REQUIRED, *_OPTIONAL, "requested_operation", "schema_version"):
            value = raw.get(key)
            if value is not None and not isinstance(value, str):
                raise InvalidEvent(f"{key} must be a string")
            if isinstance(value, str) and len(value) > _MAX_FIELD_LENGTH:
                raise InvalidEvent(f"{key} is longer than {_MAX_FIELD_LENGTH} characters")
        try:
            event_type = EventType(str(raw["event_type"]))
        except ValueError:
            raise InvalidEvent("unknown event_type") from None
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
                raise InvalidEvent("unmapped requested_operation") from None
        if event_type in (EventType.TICKET_CREATED, EventType.TICKET_UPDATED) and not raw.get(
            "ticket_id"
        ):
            raise InvalidEvent("missing required fields: ticket_id")

        def optional(key: str) -> str | None:
            value = raw.get(key)
            return str(value) if value else None

        event = NormalizedEvent(
            external_event_id=str(raw["external_event_id"]),
            source_vendor=str(raw["source_vendor"]),
            event_type=event_type,
            occurred_at=occurred_at,
            ticket_id=optional("ticket_id"),
            communication_session=optional("communication_session"),
            claimed_employee_id=optional("claimed_employee_id"),
            assigned_agent_id=optional("assigned_agent_id"),
            requested_operation=operation,
            schema_version=optional("schema_version") or "1",
        )
        if event.ticket_id:
            self._tickets[event.ticket_id] = event
        return event

    def fetch_ticket(self, external_ticket_id: str) -> NormalizedEvent:
        """Last event seen for the ticket. Raises NotFound."""
        try:
            return self._tickets[external_ticket_id]
        except KeyError:
            raise NotFound("ticket not found at vendor") from None

    def update_status(self, external_ticket_id: str, status: str) -> None:
        """No-op for known tickets (mock). Raises NotFound."""
        if external_ticket_id not in self._tickets:
            raise NotFound("ticket not found at vendor")

    def health(self) -> AdapterHealth:
        """Always OK and always flagged as a mock."""
        return AdapterHealth(name=self.vendor, status=HealthStatus.OK, is_mock=self.is_mock)
