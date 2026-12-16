"""S1-08: secure webhook ingestion, end to end through POST /v1/integrations/{adapter}/events."""

from __future__ import annotations

import json
import logging
from typing import Any

import pytest

from core.models import NormalizedEvent, Ticket, WebhookCredential
from core.tenancy import TenantContext
from integrations.webhook import (
    WebhookAuthenticator,
    WebhookRejected,
    WebhookRequest,
    canonical_message,
    sign,
)
from tests.api_harness import WEBHOOK_SECRET, Harness, ticket_event
from tests.fakes import (
    FailingTicketRepository,
    FixedClock,
    InMemorySecretProvider,
    InMemoryTicketRepository,
)


@pytest.fixture
def h() -> Harness:
    return Harness()


def _rejections(h: Harness) -> list[Any]:
    return [e for e in h.audit.chain(h.ctx(h.a)) if e.event_type == "webhook.rejected"]


def _tickets(h: Harness) -> list[Any]:
    return list(h.tickets.find_by_external_id(h.ctx(h.a), "T-100"))  # type: ignore[attr-defined]


# AC01
def test_valid_signed_event_creates_ticket_receipt_and_audit(h: Harness) -> None:
    response: Any = h.signed_post(ticket_event())
    assert response.status_code == 202
    body = response.json()
    assert body["status"] == "accepted" and body["receipt_id"]
    (ticket,) = _tickets(h)
    assert ticket.claimed_employee_id == "EMP-1001"
    stored = next(iter(h.inbound.events.values()))
    assert stored["status"] == "processed"
    types = [e.event_type for e in h.audit.chain(h.ctx(h.a))]
    assert types == ["webhook.accepted", "ticket.upserted"]


def test_signature_header_may_carry_sha256_prefix(h: Harness) -> None:
    body = json.dumps(ticket_event()).encode()
    ts = str(int(h.clock.now().timestamp()))
    cred = h.a.credential.credential_id
    sig = "sha256=" + sign(
        WEBHOOK_SECRET, cred, ts, "POST", "/v1/integrations/generic_rest/events", body
    )
    response: Any = h.signed_post(body, signature=sig)
    assert response.status_code == 202


# AC02
@pytest.mark.parametrize(
    "signature",
    ["0" * 64, "", "not-hex", "ab" * 31],
)
def test_invalid_signature_is_rejected_without_ticket_and_audited(
    h: Harness, signature: str
) -> None:
    response: Any = h.signed_post(ticket_event(), signature=signature)
    assert response.status_code == 401
    assert response.json()["detail"] == "invalid credentials"
    assert _tickets(h) == [] and h.inbound.events == {}
    (rejection,) = _rejections(h)
    assert rejection.outcome == "rejected"
    assert rejection.detail["reason"] in {"invalid_signature", "missing_or_malformed_signature"}


def test_signature_from_another_tenants_secret_is_rejected(h: Harness) -> None:
    response: Any = h.signed_post(ticket_event(), secret=b"other-tenant-secret-0987654321")
    assert response.status_code == 401 and _tickets(h) == []


def test_body_changed_after_signing_is_rejected(h: Harness) -> None:
    body = json.dumps(ticket_event()).encode()
    ts = str(int(h.clock.now().timestamp()))
    cred = h.a.credential.credential_id
    sig = sign(WEBHOOK_SECRET, cred, ts, "POST", "/v1/integrations/generic_rest/events", body)
    tampered = body.replace(b"EMP-1001", b"EMP-1002")
    response: Any = h.signed_post(tampered, signature=sig)
    assert response.status_code == 401 and _tickets(h) == []


def test_unknown_credential_is_rejected_and_logged_without_tenant(
    h: Harness, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.WARNING, logger="trustdesk.ingestion")
    response: Any = h.signed_post(ticket_event(), credential_id="whc-does-not-exist")
    assert response.status_code == 401
    assert "unknown_credential" in caplog.text
    assert h.audit.chain(h.ctx(h.a)) == [] and h.audit.chain(h.ctx(h.b)) == []


def test_path_adapter_must_match_credential_binding(h: Harness) -> None:
    response: Any = h.signed_post(ticket_event(), adapter="servicenow")
    assert response.status_code == 401
    assert _rejections(h)[0].detail["reason"] == "adapter_mismatch"


def test_body_vendor_must_match_credential_binding(h: Harness) -> None:
    response: Any = h.signed_post(ticket_event(source_vendor="jira"))
    assert response.status_code == 401
    assert _rejections(h)[0].detail["reason"] == "vendor_mismatch"
    assert _tickets(h) == []


# AC03
@pytest.mark.parametrize("offset", [301, -301, 86_400])
def test_stale_or_future_timestamp_is_rejected(h: Harness, offset: int) -> None:
    ts = int(h.clock.now().timestamp()) - offset
    response: Any = h.signed_post(ticket_event(), timestamp=ts)
    assert response.status_code == 401 and _tickets(h) == []
    assert _rejections(h)[0].detail["reason"] == "stale_timestamp"


def test_timestamp_at_the_window_edge_is_accepted(h: Harness) -> None:
    ts = int(h.clock.now().timestamp()) - 300
    response: Any = h.signed_post(ticket_event(), timestamp=ts)
    assert response.status_code == 202


@pytest.mark.parametrize("timestamp", ["", "12.5", "-1", "1e9", "now"])
def test_missing_or_malformed_timestamp_is_rejected(h: Harness, timestamp: str) -> None:
    body = json.dumps(ticket_event()).encode()
    request = WebhookRequest(
        credential_id=h.a.credential.credential_id,
        timestamp=timestamp or None,
        signature="0" * 64,
        method="POST",
        target="/v1/integrations/generic_rest/events",
        body=body,
    )
    authenticator = WebhookAuthenticator(_resolver(h.a.credential), h.secrets, h.clock)
    with pytest.raises(WebhookRejected) as rejected:
        authenticator.authenticate(request)
    assert rejected.value.reason == "missing_or_malformed_timestamp"


# AC04
def test_duplicate_event_returns_original_receipt_without_duplicate_ticket(h: Harness) -> None:
    first: Any = h.signed_post(ticket_event(external_event_id="evt-dup"))
    second: Any = h.signed_post(ticket_event(external_event_id="evt-dup"))
    assert first.status_code == 202 and second.status_code == 200
    assert second.json() == {"receipt_id": first.json()["receipt_id"], "status": "duplicate"}
    assert len(_tickets(h)) == 1
    assert h.audit.chain(h.ctx(h.a))[-1].event_type == "webhook.duplicate"


def test_same_external_event_id_in_two_tenants_is_not_a_duplicate(h: Harness) -> None:
    a: Any = h.signed_post(ticket_event(external_event_id="evt-same"))
    b: Any = h.signed_post(
        ticket_event(external_event_id="evt-same"),
        tenant=h.b,
        secret=b"other-tenant-secret-0987654321",
    )
    assert a.status_code == b.status_code == 202
    assert a.json()["receipt_id"] != b.json()["receipt_id"]


# AC05 (and S1-09 AC04: descriptive rejection reasons)
@pytest.mark.parametrize(
    "body,reason_fragment",
    [
        (b"not json", "JSON object"),
        (b"[1, 2]", "JSON object"),
        (b"\xff\xfe", "JSON object"),
        (json.dumps({"source_vendor": "generic_rest"}).encode(), "missing required fields"),
        (json.dumps(ticket_event(event_type="ticket_deleted")).encode(), "event_type"),
        (json.dumps(ticket_event(occurred_at="yesterday")).encode(), "occurred_at"),
        (json.dumps(ticket_event(operation="wire_money")).encode(), "requested_operation"),
        (json.dumps(ticket_event(ticket_id={"nested": 1})).encode(), "must be a string"),
        (json.dumps(ticket_event(ticket_id="x" * 300)).encode(), "longer than"),
    ],
)
def test_malformed_event_is_rejected_without_ticket_and_audited(
    h: Harness, body: bytes, reason_fragment: str
) -> None:
    response: Any = h.signed_post(body)
    assert response.status_code == 422
    assert reason_fragment in response.json()["detail"]
    assert _tickets(h) == [] and h.inbound.events == {}
    (rejection,) = _rejections(h)
    assert rejection.detail["reason"] in {"malformed_body", "invalid_event"}


def test_oversized_body_is_413(h: Harness) -> None:
    big = json.dumps(ticket_event(padding="x" * 70_000)).encode()
    response: Any = h.signed_post(big)
    assert response.status_code == 413 and _tickets(h) == []


# AC06
def test_processing_failure_is_dead_lettered_with_reason() -> None:
    h = Harness(tickets=FailingTicketRepository())
    response: Any = h.signed_post(ticket_event())
    assert response.status_code == 202
    stored = next(iter(h.inbound.events.values()))
    assert stored["status"] == "dead_letter"
    assert stored["failure_reason"] == "processing_failed:RuntimeError"
    last = h.audit.chain(h.ctx(h.a))[-1]
    assert last.event_type == "webhook.dead_lettered" and last.outcome == "failure"
    assert "database unavailable" not in json.dumps(dict(last.detail))


# AC07
def test_secret_is_read_through_secret_provider_by_ref(h: Harness) -> None:
    class Recording(InMemorySecretProvider):
        refs: list[str] = []

        def get(self, secret_ref: str) -> bytes:
            self.refs.append(secret_ref)
            return super().get(secret_ref)

    secrets = Recording({h.a.credential.secret_ref: WEBHOOK_SECRET})
    authenticator = WebhookAuthenticator(_resolver(h.a.credential), secrets, h.clock)
    body = b"{}"
    ts = str(int(h.clock.now().timestamp()))
    target = "/v1/integrations/generic_rest/events"
    cred = h.a.credential.credential_id
    request = WebhookRequest(
        cred, ts, sign(WEBHOOK_SECRET, cred, ts, "POST", target, body), "POST", target, body
    )
    assert authenticator.authenticate(request) == h.a.credential
    assert secrets.refs == [h.a.credential.secret_ref]


def test_signature_comparison_is_constant_time(monkeypatch: pytest.MonkeyPatch) -> None:
    import hmac as hmac_module

    calls: list[tuple[object, object]] = []
    real = hmac_module.compare_digest

    def spy(a: Any, b: Any) -> bool:
        calls.append((a, b))
        return real(a, b)

    monkeypatch.setattr(hmac_module, "compare_digest", spy)
    h = Harness()
    h.signed_post(ticket_event(), signature="0" * 64)
    assert calls, "signature must be compared with hmac.compare_digest"


def test_secret_never_appears_in_logs_audit_or_response(
    h: Harness, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    responses: list[Any] = [
        h.signed_post(ticket_event(), signature="0" * 64),
        h.signed_post(ticket_event()),
        h.signed_post(b"not json"),
    ]
    secret = WEBHOOK_SECRET.decode()
    assert secret not in caplog.text
    for response in responses:
        assert secret not in response.text
    for event in h.audit.chain(h.ctx(h.a)):
        assert secret not in json.dumps(dict(event.detail))


def test_missing_signing_secret_fails_closed(h: Harness) -> None:
    authenticator = WebhookAuthenticator(
        _resolver(h.a.credential), InMemorySecretProvider({}), FixedClock()
    )
    body = b"{}"
    ts = str(int(FixedClock().now().timestamp()))
    request = WebhookRequest(
        h.a.credential.credential_id,
        ts,
        "0" * 64,
        "POST",
        "/v1/integrations/generic_rest/events",
        body,
    )
    with pytest.raises(WebhookRejected) as rejected:
        authenticator.authenticate(request)
    assert rejected.value.reason == "signing_secret_unavailable"


def test_canonical_message_layout_matches_contract() -> None:
    message = canonical_message("whc-1234567", "1700000000", "post", "/v1/x?a=1", b'{"k":1}')
    assert message == b'whc-1234567\n1700000000\nPOST\n/v1/x?a=1\n{"k":1}'


def _resolver(credential: WebhookCredential) -> Any:
    from tests.fakes import InMemoryWebhookCredentialResolver

    return InMemoryWebhookCredentialResolver([credential])


# CR-004: content PostgreSQL cannot store takes the audited 422 path, never a 500.
@pytest.mark.parametrize(
    "body",
    [
        json.dumps(ticket_event(external_event_id="evt-\u0000-1")).encode(),
        json.dumps(ticket_event(external_event_id="evt-\ud800-1")).encode(),
        json.dumps(ticket_event(padding={"nested": ["ok", "bad\u0000"]})).encode(),
        json.dumps({**ticket_event(), "k\u0000": 1}).encode(),
    ],
)
def test_nul_or_lone_surrogate_is_rejected_and_audited(h: Harness, body: bytes) -> None:
    response: Any = h.signed_post(body)
    assert response.status_code == 422
    assert _tickets(h) == [] and h.inbound.events == {}
    (rejection,) = _rejections(h)
    assert rejection.detail["reason"] in {"malformed_body", "invalid_event"}


class _FlakyTickets(InMemoryTicketRepository):
    """Fails the first `failures` upserts, then works (a database outage that recovers)."""

    def __init__(self, failures: int) -> None:
        super().__init__()
        self.failures = failures

    def upsert_from_event(self, ctx: TenantContext, event: NormalizedEvent) -> Ticket:
        if self.failures > 0:
            self.failures -= 1
            raise RuntimeError("database unavailable")
        return super().upsert_from_event(ctx, event)


# CR-002: a stored event whose processing never finished is processed on the sender's retry.
def test_retry_of_dead_lettered_event_processes_it() -> None:
    h = Harness(tickets=_FlakyTickets(failures=1))
    first: Any = h.signed_post(ticket_event())
    assert first.status_code == 202
    assert next(iter(h.inbound.events.values()))["status"] == "dead_letter"
    retry: Any = h.signed_post(ticket_event())
    assert retry.status_code == 200 and retry.json()["status"] == "duplicate"
    assert retry.json()["receipt_id"] == first.json()["receipt_id"]
    assert next(iter(h.inbound.events.values()))["status"] == "processed"
    assert len(_tickets(h)) == 1


def test_failed_dead_letter_write_fails_request_and_retry_recovers(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    h = Harness(tickets=_FlakyTickets(failures=1))
    real_mark = h.inbound.mark

    def mark_down(*args: Any, **kwargs: Any) -> None:
        raise RuntimeError("database unavailable")

    monkeypatch.setattr(h.inbound, "mark", mark_down)
    with caplog.at_level(logging.ERROR, logger="trustdesk.ingestion"):
        first: Any = h.signed_post(ticket_event())
    assert first.status_code == 500
    assert "dead-letter write failed" in caplog.text
    assert next(iter(h.inbound.events.values()))["status"] == "accepted"

    monkeypatch.setattr(h.inbound, "mark", real_mark)
    retry: Any = h.signed_post(ticket_event())
    assert retry.status_code == 200
    assert next(iter(h.inbound.events.values()))["status"] == "processed"
    assert len(_tickets(h)) == 1


# CR-003: the shared adapter keeps no cross-tenant, unbounded ticket cache.
def test_mock_adapter_keeps_no_ticket_cache(h: Harness) -> None:
    from core.errors import NotFound
    from integrations.mock_ticketing import MockTicketingAdapter

    adapter = MockTicketingAdapter()
    adapter.normalize(ticket_event())
    assert not vars(adapter)
    with pytest.raises(NotFound):
        adapter.fetch_ticket("T-100")


# FR-02 (ADR-0004): unauthenticated rejections are always logged but audited once per window.
def test_repeated_bad_signatures_are_audited_once_per_window_and_always_logged(
    h: Harness, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.WARNING, logger="trustdesk.ingestion"):
        for _ in range(5):
            response: Any = h.signed_post(ticket_event(), signature="0" * 64)
            assert response.status_code == 401
    assert len(_rejections(h)) == 1
    assert caplog.text.count("webhook rejected reason=invalid_signature") == 5
    # The window key expires after REJECTION_AUDIT_WINDOW_SECONDS (the fake store has no TTL).
    expired = [k for k in h.kv.data if ":webhook_rejection:" in k]
    assert len(expired) == 1 and str(h.a.tenant_id) in expired[0]
    h.kv.delete(*expired)
    h.signed_post(ticket_event(), signature="0" * 64)
    assert len(_rejections(h)) == 2


def test_post_signature_rejections_are_always_audited(h: Harness) -> None:
    for _ in range(3):
        response: Any = h.signed_post(b"not json")
        assert response.status_code == 422
    assert len(_rejections(h)) == 3


def test_rejection_is_audited_when_the_window_store_is_down(
    h: Harness, monkeypatch: pytest.MonkeyPatch
) -> None:
    def down(*args: Any, **kwargs: Any) -> Any:
        raise RuntimeError("redis unavailable")

    monkeypatch.setattr(h.kv, "set", down)
    for _ in range(2):
        h.signed_post(ticket_event(), signature="0" * 64)
    assert len(_rejections(h)) == 2


# FR-05 (ADR-0004): a replay must carry the stored body, and processing is claimed once.
def test_replay_with_a_different_body_is_409_audited_and_changes_nothing(h: Harness) -> None:
    first: Any = h.signed_post(ticket_event(external_event_id="evt-x"))
    assert first.status_code == 202
    (before,) = _tickets(h)
    changed: Any = h.signed_post(ticket_event(external_event_id="evt-x", employee="EMP-1002"))
    assert changed.status_code == 409
    assert changed.headers["content-type"].startswith("application/problem+json")
    (rejection,) = _rejections(h)
    assert rejection.detail["reason"] == "payload_mismatch"
    (after,) = _tickets(h)
    assert after == before


def test_delivery_that_loses_the_claim_does_not_process_again(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    h = Harness(tickets=_FlakyTickets(failures=1))
    assert h.signed_post(ticket_event()).status_code == 202  # type: ignore[attr-defined]
    assert next(iter(h.inbound.events.values()))["status"] == "dead_letter"

    def claimed_elsewhere(*args: Any, **kwargs: Any) -> bool:
        return False  # another worker processed the event between record() and claim()

    monkeypatch.setattr(h.inbound, "claim", claimed_elsewhere)
    retry: Any = h.signed_post(ticket_event())
    assert retry.status_code == 200 and retry.json()["status"] == "duplicate"
    assert _tickets(h) == []
    types = [e.event_type for e in h.audit.chain(h.ctx(h.a))]
    assert "webhook.accepted" not in types and types[-1] == "webhook.duplicate"


def test_late_dead_letter_mark_never_overwrites_processed(h: Harness) -> None:
    h.signed_post(ticket_event())
    stored = next(iter(h.inbound.events.values()))
    assert stored["status"] == "processed"
    h.inbound.mark(h.ctx(h.a), h.a.credential.integration_id, "evt-1", "dead_letter", "late")
    assert stored["status"] == "processed"
