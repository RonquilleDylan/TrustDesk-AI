"""Reusable contract tests for AuditSink (S1-06 AC01, AC05 at the interface level)."""

from __future__ import annotations

import pytest

from core.errors import MissingTenantContext
from core.interfaces import AuditSink
from core.redaction import REDACTED
from tests.factories import make_ctx


class AuditSinkContract:
    def make(self) -> AuditSink:
        raise NotImplementedError

    def test_records_correlation_actor_target_outcome(self) -> None:
        sink, ctx = self.make(), make_ctx(correlation_id="corr-1")
        event = sink.record(ctx, event_type="verification.created", outcome="success", target="v-1")
        assert event.correlation_id == "corr-1"
        assert event.actor == str(ctx.agent_id)
        assert event.target == "v-1"
        assert event.outcome == "success"

    def test_rejections_are_recorded_too(self) -> None:
        sink, ctx = self.make(), make_ctx(correlation_id="corr-2")
        sink.record(ctx, event_type="webhook.received", outcome="rejected")
        assert [e.outcome for e in sink.list_by_correlation(ctx, "corr-2")] == ["rejected"]

    def test_order_is_preserved(self) -> None:
        sink, ctx = self.make(), make_ctx(correlation_id="corr-3")
        for name in ("a", "b", "c"):
            sink.record(ctx, event_type=name, outcome="success")
        assert [e.event_type for e in sink.list_by_correlation(ctx, "corr-3")] == ["a", "b", "c"]

    def test_other_tenant_sees_nothing(self) -> None:
        sink = self.make()
        owner, other = make_ctx(correlation_id="corr-4"), make_ctx(correlation_id="corr-4")
        sink.record(owner, event_type="x", outcome="success")
        assert list(sink.list_by_correlation(other, "corr-4")) == []

    def test_sensitive_detail_is_redacted(self) -> None:
        sink, ctx = self.make(), make_ctx(correlation_id="corr-5")
        sink.record(
            ctx,
            event_type="x",
            outcome="success",
            detail={"password": "hunter2", "note": "ok", "nested": {"api_key": "k-123"}},
        )
        (event,) = sink.list_by_correlation(ctx, "corr-5")
        assert event.detail["password"] == REDACTED
        assert event.detail["note"] == "ok"
        assert "hunter2" not in str(event) and "k-123" not in str(event)

    def test_missing_context_is_rejected(self) -> None:
        sink = self.make()
        with pytest.raises(MissingTenantContext):
            sink.record(None, event_type="x", outcome="success")  # type: ignore[arg-type]
