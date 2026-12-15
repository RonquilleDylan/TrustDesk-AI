"""Contract tests for TicketingAdapter (S1-09) and DirectoryProvider (S1-10)."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from uuid import UUID, uuid4

import pytest

from core.errors import InvalidEvent, MissingTenantContext, NotFound
from core.interfaces import MAX_DIRECTORY_RESULTS, DirectoryProvider, TicketingAdapter
from core.models import DirectoryIdentity, EventType
from tests.factories import make_ctx

VALID_RAW: dict[str, object] = {
    "external_event_id": "evt-1",
    "source_vendor": "generic_rest",
    "event_type": "ticket_created",
    "occurred_at": "2026-12-14T12:00:00+00:00",
    "ticket_id": "T-100",
    "claimed_employee_id": "EMP-1001",
    "requested_operation": "password_reset",
}


class TicketingAdapterContract:
    def make(self) -> TicketingAdapter:
        raise NotImplementedError

    def test_normalizes_a_valid_event(self) -> None:
        event = self.make().normalize(VALID_RAW)
        assert event.external_event_id == "evt-1"
        assert event.event_type is EventType.TICKET_CREATED
        assert event.ticket_id == "T-100"

    @pytest.mark.parametrize("missing", ["external_event_id", "event_type", "occurred_at"])
    def test_missing_required_field_is_rejected_with_reason(self, missing: str) -> None:
        raw = {k: v for k, v in VALID_RAW.items() if k != missing}
        with pytest.raises(InvalidEvent, match=missing):
            self.make().normalize(raw)

    def test_unmapped_operation_is_rejected(self) -> None:
        with pytest.raises(InvalidEvent, match="requested_operation"):
            self.make().normalize({**VALID_RAW, "requested_operation": "delete_everything"})

    def test_naive_timestamp_is_rejected(self) -> None:
        with pytest.raises(InvalidEvent, match="timezone"):
            self.make().normalize({**VALID_RAW, "occurred_at": "2026-12-14T12:00:00"})

    def test_unknown_ticket_is_not_found(self) -> None:
        adapter = self.make()
        with pytest.raises(NotFound):
            adapter.fetch_ticket("nope")
        with pytest.raises(NotFound):
            adapter.update_status("nope", "closed")

    def test_health_reports_mock_flag(self) -> None:
        adapter = self.make()
        assert adapter.health().is_mock is adapter.is_mock


class DirectoryProviderContract:
    def make(self, identities: Mapping[UUID, Sequence[DirectoryIdentity]]) -> DirectoryProvider:
        raise NotImplementedError

    @staticmethod
    def _people(count: int, name: str = "Alex Landry") -> list[DirectoryIdentity]:
        return [
            DirectoryIdentity(f"dir-{i:05d}", name, employee_id=f"EMP-{1000 + i}")
            for i in range(count)
        ]

    def test_ambiguous_matches_return_all_candidates(self) -> None:
        ctx = make_ctx()
        provider = self.make({ctx.tenant_id: self._people(2)})
        results = provider.search(ctx, "alex landry")
        assert {r.directory_object_id for r in results} == {"dir-00000", "dir-00001"}

    def test_result_count_is_capped(self) -> None:
        ctx = make_ctx()
        provider = self.make({ctx.tenant_id: self._people(MAX_DIRECTORY_RESULTS + 15)})
        assert len(provider.search(ctx, "alex", limit=1000)) == MAX_DIRECTORY_RESULTS
        assert len(provider.search(ctx, "alex", limit=3)) == 3

    def test_lookup_uses_immutable_directory_id(self) -> None:
        ctx = make_ctx()
        people = self._people(1)
        provider = self.make({ctx.tenant_id: people})
        assert provider.get(ctx, "dir-00000") == people[0]
        with pytest.raises(NotFound):
            provider.get(ctx, "alex.landry")  # a username-style key must not resolve

    def test_other_tenant_cannot_see_identities(self) -> None:
        owner, other = make_ctx(), make_ctx()
        provider = self.make({owner.tenant_id: self._people(1)})
        assert list(provider.search(other, "alex")) == []
        with pytest.raises(NotFound):
            provider.get(other, "dir-00000")

    def test_blank_query_returns_nothing(self) -> None:
        ctx = make_ctx()
        provider = self.make({ctx.tenant_id: self._people(3)})
        assert list(provider.search(ctx, "   ")) == []

    def test_missing_context_is_rejected(self) -> None:
        provider = self.make({uuid4(): []})
        with pytest.raises(MissingTenantContext):
            provider.search(None, "alex")  # type: ignore[arg-type]
