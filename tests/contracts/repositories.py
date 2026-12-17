"""Reusable contract tests for TicketRepository and VerificationRepository.

Real implementations (S1-05) must subclass these and override make().
Covers S1-05 AC01, AC02, AC05 at the interface level.
"""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

import pytest

from core.errors import MissingTenantContext, NotFound
from core.interfaces import TicketRepository, VerificationRepository
from core.models import OperationType, Verification, VerificationStatus
from tests.factories import make_ctx, make_event


class TicketRepositoryContract:
    def make(self) -> TicketRepository:
        raise NotImplementedError

    def test_upsert_then_get(self) -> None:
        repo, ctx = self.make(), make_ctx()
        ticket = repo.upsert_from_event(ctx, make_event("T-1"))
        assert repo.get(ctx, ticket.ticket_id) == ticket

    def test_upsert_is_idempotent(self) -> None:
        repo, ctx = self.make(), make_ctx()
        event = make_event("T-1")
        assert repo.upsert_from_event(ctx, event) == repo.upsert_from_event(ctx, event)

    def test_cross_tenant_get_is_not_found(self) -> None:
        repo = self.make()
        owner, other = make_ctx(), make_ctx()
        ticket = repo.upsert_from_event(owner, make_event("T-1"))
        with pytest.raises(NotFound):
            repo.get(other, ticket.ticket_id)

    def test_same_external_id_in_two_tenants_creates_two_tickets(self) -> None:
        repo = self.make()
        a, b = make_ctx(), make_ctx()
        ticket_a = repo.upsert_from_event(a, make_event("T-1"))
        ticket_b = repo.upsert_from_event(b, make_event("T-1"))
        assert ticket_a.ticket_id != ticket_b.ticket_id

    def test_missing_context_is_rejected(self) -> None:
        repo = self.make()
        with pytest.raises(MissingTenantContext):
            repo.get(None, uuid4())  # type: ignore[arg-type]
        with pytest.raises(MissingTenantContext):
            repo.upsert_from_event(None, make_event())  # type: ignore[arg-type]


class VerificationRepositoryContract:
    def make(self) -> VerificationRepository:
        raise NotImplementedError

    @staticmethod
    def _verification() -> Verification:
        return Verification(
            verification_id=uuid4(),
            ticket_id=uuid4(),
            identity_id=uuid4(),
            operation=OperationType.PASSWORD_RESET,
            requested_by_agent_id=uuid4(),
            status=VerificationStatus.CREATED,
            expires_at=datetime(2026, 12, 14, 12, 15, tzinfo=UTC),
        )

    def test_add_then_get(self) -> None:
        repo, ctx = self.make(), make_ctx()
        v = repo.add(ctx, self._verification())
        assert repo.get(ctx, v.verification_id) == v

    def test_update_status_persists(self) -> None:
        repo, ctx = self.make(), make_ctx()
        v = repo.add(ctx, self._verification())
        repo.update_status(ctx, v.verification_id, VerificationStatus.PENDING)
        assert repo.get(ctx, v.verification_id).status is VerificationStatus.PENDING

    def test_cross_tenant_get_and_update_are_not_found(self) -> None:
        repo = self.make()
        owner, other = make_ctx(), make_ctx()
        v = repo.add(owner, self._verification())
        with pytest.raises(NotFound):
            repo.get(other, v.verification_id)
        with pytest.raises(NotFound):
            repo.update_status(other, v.verification_id, VerificationStatus.CANCELLED)
        assert repo.get(owner, v.verification_id).status is VerificationStatus.CREATED

    def test_missing_context_is_rejected(self) -> None:
        repo = self.make()
        with pytest.raises(MissingTenantContext):
            repo.get(None, uuid4())  # type: ignore[arg-type]
