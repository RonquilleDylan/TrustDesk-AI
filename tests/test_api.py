"""S1-07 (API skeleton) and S1-05 AC02/AC03 through the HTTP layer, over in-memory services."""

from __future__ import annotations

from typing import Any
from uuid import uuid4

import pytest

from api.auth import issue_token
from audit.chain import verify_chain
from core.models import DecisionKind, PolicyDecision, PolicyInput
from core.tenancy import Role, TenantContext
from tests.api_harness import TOKEN_KEY, Harness, ticket_event


@pytest.fixture
def h() -> Harness:
    return Harness()


def _ingest(h: Harness, **kwargs: Any) -> None:
    response = h.signed_post(ticket_event(**kwargs))
    assert response.status_code == 202, response.text  # type: ignore[attr-defined]


def _create(h: Harness, key: str = "idem-create-1", **body: object) -> Any:
    payload: dict[str, object] = {
        "ticket_id": "T-100",
        "employee_id": "EMP-1001",
        "operation": "password_reset",
    }
    payload.update(body)
    return h.client.post(
        "/v1/verifications", json=payload, headers=h.headers(h.a, idempotency_key=key)
    )


def _assert_problem(response: Any, status: int) -> dict[str, Any]:
    assert response.status_code == status, response.text
    assert response.headers["content-type"].startswith("application/problem+json")
    body: dict[str, Any] = response.json()
    assert {"type", "title", "status", "detail", "correlation_id"} <= body.keys()
    assert body["status"] == status
    assert body["correlation_id"] == response.headers["X-Correlation-Id"]
    return body


# AC01: every contract operation is routed.
def test_health_reports_mocked_adapter(h: Harness) -> None:
    response = h.client.get("/v1/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "components": {"adapter:generic_rest": "mocked"}}


def test_vertical_slice_ticket_to_blocked_authorization(h: Harness) -> None:
    _ingest(h)
    created = _create(h)
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["status"] == "created"
    assert body["authorization"] == "blocked"
    assert body["expires_in"] == 900
    assert body["risk_state"]["media"] == "unavailable"
    vid = body["verification_id"]

    fetched = h.client.get(f"/v1/verifications/{vid}", headers=h.headers(h.a))
    assert fetched.status_code == 200 and fetched.json()["verification_id"] == vid

    decision = h.client.post(
        "/v1/authorizations",
        json={"verification_id": vid, "operation_id": str(uuid4())},
        headers=h.headers(h.a, idempotency_key="idem-authz-1"),
    )
    assert decision.status_code == 200
    assert decision.json()["decision"] == "blocked"
    assert "no valid verified evidence" in decision.json()["reasons"]
    assert decision.json()["policy_version"] == 1

    cancelled = h.client.post(f"/v1/verifications/{vid}/cancel", headers=h.headers(h.a))
    assert cancelled.status_code == 200 and cancelled.json()["status"] == "cancelled"

    events = h.audit.chain(h.ctx(h.a))
    types = [e.event_type for e in events]
    assert types == [
        "webhook.accepted",
        "ticket.upserted",
        "verification.created",
        "authorization.decided",
        "verification.cancelled",
    ]
    assert verify_chain(events).valid


def test_directory_lookup_returns_minimized_fields_and_is_audited(h: Harness) -> None:
    response = h.client.get("/v1/users", params={"query": "Blake"}, headers=h.headers(h.a))
    assert response.status_code == 200
    items = response.json()["items"]
    assert len(items) == 2, "ambiguous matches are all returned, none auto-selected"
    assert set(items[0]) == {"directory_id", "display_name", "employee_id", "enrolled"}
    assert h.audit.chain(h.ctx(h.a))[-1].event_type == "directory.searched"


def test_list_methods_unknown_user_is_404(h: Harness) -> None:
    ok = h.client.get("/v1/users/dir-00001/methods", headers=h.headers(h.a))
    assert ok.status_code == 200 and ok.json() == {"items": []}
    _assert_problem(h.client.get("/v1/users/dir-99999/methods", headers=h.headers(h.a)), 404)


def test_audit_listing_by_correlation_id(h: Harness) -> None:
    posted: Any = h.signed_post(ticket_event())
    response = h.client.get(
        "/v1/audit/events",
        params={"correlation_id": posted.headers["X-Correlation-Id"]},
        headers=h.headers(h.a, Role.AUDITOR),
    )
    assert response.status_code == 200
    items = response.json()["items"]
    assert [i["event_type"] for i in items] == ["webhook.accepted", "ticket.upserted"]
    assert items[1]["prev_hash"] == items[0]["hash"]


def test_audit_listing_pages_with_cursor(h: Harness) -> None:
    for n in range(5):
        h.audit.record(h.ctx(h.a), event_type=f"e{n}", outcome="success")
    first = h.client.get(
        "/v1/audit/events", params={"limit": 3}, headers=h.headers(h.a, Role.AUDITOR)
    ).json()
    assert len(first["items"]) == 3 and first["next_cursor"] == "3"
    second = h.client.get(
        "/v1/audit/events",
        params={"limit": 3, "cursor": first["next_cursor"]},
        headers=h.headers(h.a, Role.AUDITOR),
    ).json()
    assert [i["event_type"] for i in second["items"]] == ["e3", "e4"]
    assert second["next_cursor"] is None


# AC02: unbuilt endpoints return 501 Problems, never success.
@pytest.mark.parametrize(
    "path",
    [
        "/v1/verifications/{vid}/challenge",
        "/v1/verifications/{vid}/assertion",
        "/v1/operations/{vid}/execute",
    ],
)
def test_unbuilt_endpoints_return_501_problem(h: Harness, path: str) -> None:
    response = h.client.post(
        path.format(vid=uuid4()), json={"method": "webauthn"}, headers=h.headers(h.a)
    )
    body = _assert_problem(response, 501)
    assert "not implemented" in body["detail"]


def test_challenge_still_requires_authentication(h: Harness) -> None:
    _assert_problem(h.client.post(f"/v1/verifications/{uuid4()}/challenge"), 401)


# AC03: invalid requests get Problem responses with a correlation ID.
@pytest.mark.parametrize(
    "body",
    [
        {"ticket_id": "T-100", "employee_id": "EMP-1001"},
        {"ticket_id": "T-100", "employee_id": "EMP-1001", "operation": "delete_everything"},
        {"ticket_id": "", "employee_id": "EMP-1001", "operation": "password_reset"},
    ],
)
def test_invalid_create_is_422_problem(h: Harness, body: dict[str, object]) -> None:
    response = h.client.post(
        "/v1/verifications", json=body, headers=h.headers(h.a, idempotency_key="idem-x-1")
    )
    problem = _assert_problem(response, 422)
    assert "delete_everything" not in problem["detail"], "input values are never echoed"


def test_missing_idempotency_key_is_422(h: Harness) -> None:
    response = h.client.post(
        "/v1/verifications",
        json={"ticket_id": "T-100", "employee_id": "EMP-1001", "operation": "password_reset"},
        headers=h.headers(h.a),
    )
    _assert_problem(response, 422)


def test_client_correlation_id_is_only_an_untrusted_trace_field(h: Harness) -> None:
    good = h.client.get("/v1/health", headers={"X-Correlation-Id": "corr-client-12345"})
    assert good.headers["X-Correlation-Id"] != "corr-client-12345"
    assert good.headers["X-Correlation-Id"].startswith("corr-")
    assert good.headers["X-Client-Trace-Id"] == "corr-client-12345"
    bad = h.client.get("/v1/health", headers={"X-Correlation-Id": "bad id\nInjected: x"})
    assert bad.headers["X-Correlation-Id"].startswith("corr-")
    assert "X-Client-Trace-Id" not in bad.headers


def test_client_cannot_audit_into_another_requests_correlation_id(h: Harness) -> None:
    victim: Any = h.signed_post(ticket_event())
    victim_corr = victim.headers["X-Correlation-Id"]
    h.signed_post(ticket_event("T-200", "evt-2"), correlation_id=victim_corr)
    events = h.client.get(
        "/v1/audit/events",
        params={"correlation_id": victim_corr},
        headers=h.headers(h.a, Role.AUDITOR),
    ).json()["items"]
    assert [e["event_type"] for e in events] == ["webhook.accepted", "ticket.upserted"]


def test_idempotency_key_is_scoped_to_the_agent(h: Harness) -> None:
    """Agent B reusing agent A's key with the same body gets its own result, not A's (CR-006)."""
    _ingest(h)
    body = {"ticket_id": "T-100", "employee_id": "EMP-1001", "operation": "password_reset"}
    first = h.client.post(
        "/v1/verifications", json=body, headers=h.headers(h.a, idempotency_key="shared-key-0001")
    )
    other_agent = h.headers(h.a, Role.SECURITY_APPROVER, idempotency_key="shared-key-0001")
    second = h.client.post("/v1/verifications", json=body, headers=other_agent)
    assert first.status_code == 201 and second.status_code == 201
    assert second.json()["verification_id"] != first.json()["verification_id"]


def test_unknown_route_is_problem(h: Harness) -> None:
    _assert_problem(h.client.get("/v1/nope"), 404)


# AC04 / AC05: idempotency.
def test_same_key_same_body_replays_without_duplicate(h: Harness) -> None:
    _ingest(h)
    first = _create(h, key="idem-replay-1")
    second = _create(h, key="idem-replay-1")
    assert first.status_code == second.status_code == 201
    assert first.json() == second.json()
    assert second.headers.get("Idempotent-Replayed") == "true"
    created = [e for e in h.audit.chain(h.ctx(h.a)) if e.event_type == "verification.created"]
    assert len(created) == 1


def test_same_key_different_body_is_409_and_original_unchanged(h: Harness) -> None:
    _ingest(h)
    first = _create(h, key="idem-conflict-1")
    conflict = _create(h, key="idem-conflict-1", operation="account_unlock")
    _assert_problem(conflict, 409)
    vid = first.json()["verification_id"]
    again = h.client.get(f"/v1/verifications/{vid}", headers=h.headers(h.a))
    assert again.json() == first.json()


def test_idempotency_keys_are_tenant_scoped(h: Harness) -> None:
    _ingest(h)
    h.signed_post(ticket_event(), tenant=h.b, secret=b"other-tenant-secret-0987654321")
    a = _create(h, key="idem-shared-1")
    b = h.client.post(
        "/v1/verifications",
        json={"ticket_id": "T-100", "employee_id": "EMP-1001", "operation": "password_reset"},
        headers=h.headers(h.b, idempotency_key="idem-shared-1"),
    )
    assert a.status_code == b.status_code == 201
    assert a.json()["verification_id"] != b.json()["verification_id"]


def test_failed_request_releases_its_idempotency_key(h: Harness) -> None:
    missing = _create(h, key="idem-retry-1")
    _assert_problem(missing, 404)
    _ingest(h)
    assert _create(h, key="idem-retry-1").status_code == 201


# S1-05 AC02 / AC03 and SEC-M2: tenant isolation through the API.
def test_other_tenant_verification_is_404_like_unknown(h: Harness) -> None:
    _ingest(h)
    vid = _create(h).json()["verification_id"]
    cross = h.client.get(f"/v1/verifications/{vid}", headers=h.headers(h.b))
    unknown = h.client.get(f"/v1/verifications/{uuid4()}", headers=h.headers(h.b))
    malformed = h.client.get("/v1/verifications/not-a-uuid", headers=h.headers(h.b))
    bodies = [_assert_problem(r, 404) for r in (cross, unknown, malformed)]
    assert {b["detail"] for b in bodies} == {"resource not found"}
    assert vid not in cross.text


def test_other_tenant_cannot_cancel_or_authorize(h: Harness) -> None:
    _ingest(h)
    vid = _create(h).json()["verification_id"]
    _assert_problem(h.client.post(f"/v1/verifications/{vid}/cancel", headers=h.headers(h.b)), 404)
    _assert_problem(
        h.client.post(
            "/v1/authorizations",
            json={"verification_id": vid, "operation_id": "op-1"},
            headers=h.headers(h.b, idempotency_key="idem-authz-b"),
        ),
        404,
    )
    still = h.client.get(f"/v1/verifications/{vid}", headers=h.headers(h.a))
    assert still.json()["status"] == "created"


def test_other_tenant_audit_events_are_invisible(h: Harness) -> None:
    posted: Any = h.signed_post(ticket_event())
    response = h.client.get(
        "/v1/audit/events",
        params={"correlation_id": posted.headers["X-Correlation-Id"]},
        headers=h.headers(h.b, Role.AUDITOR),
    )
    assert response.status_code == 200 and response.json()["items"] == []


@pytest.mark.parametrize("where", ["header", "query", "body"])
def test_client_supplied_tenant_is_not_trusted(h: Harness, where: str) -> None:
    """Tenant B's agent names tenant A everywhere it can; it still sees only tenant B."""
    _ingest(h)
    vid = _create(h).json()["verification_id"]
    headers = h.headers(h.b, extra={"X-Tenant-Id": str(h.a.tenant_id)})
    if where == "header":
        response = h.client.get(f"/v1/verifications/{vid}", headers=headers)
        _assert_problem(response, 404)
    elif where == "query":
        response = h.client.get(
            f"/v1/verifications/{vid}", params={"tenant_id": str(h.a.tenant_id)}, headers=headers
        )
        _assert_problem(response, 404)
    else:
        response = h.client.post(
            "/v1/verifications",
            json={
                "ticket_id": "T-100",
                "employee_id": "EMP-1001",
                "operation": "password_reset",
                "tenant_id": str(h.a.tenant_id),
            },
            headers={**headers, "Idempotency-Key": "idem-tenant-body"},
        )
        _assert_problem(response, 422)


def test_falsified_risk_and_evidence_fields_are_rejected(h: Harness) -> None:
    _ingest(h)
    vid = _create(h).json()["verification_id"]
    response = h.client.post(
        "/v1/authorizations",
        json={
            "verification_id": vid,
            "operation_id": "op-1",
            "evidence_valid": True,
            "risk_score": 0,
            "media": "clean_signal",
        },
        headers=h.headers(h.a, idempotency_key="idem-falsified"),
    )
    _assert_problem(response, 422)


def test_a_granting_engine_still_cannot_produce_a_grant() -> None:
    class Rogue:
        version = 7

        def evaluate(self, ctx: TenantContext, policy_input: PolicyInput) -> PolicyDecision:
            return PolicyDecision(DecisionKind.GRANTED, ("rogue",), self.version)

    h = Harness(policy=Rogue())
    _ingest(h)
    vid = _create(h).json()["verification_id"]
    response = h.client.post(
        "/v1/authorizations",
        json={"verification_id": vid, "operation_id": "op-1"},
        headers=h.headers(h.a, idempotency_key="idem-rogue-1"),
    )
    assert response.json()["decision"] == "blocked"
    assert "grant issuance is not implemented" in response.json()["reasons"]


# Authentication and roles.
@pytest.mark.parametrize(
    "authorization",
    [
        None,
        "Basic abc",
        "Bearer not-a-token",
        "Bearer tdv1.e30.AAAA",
    ],
)
def test_bad_credentials_are_401(h: Harness, authorization: str | None) -> None:
    headers = {"Authorization": authorization} if authorization else {}
    _assert_problem(h.client.get(f"/v1/verifications/{uuid4()}", headers=headers), 401)


def test_expired_wrong_key_and_unknown_agent_tokens_are_401(h: Harness) -> None:
    now = int(h.clock.now().timestamp())
    agent = h.a.agents[Role.HELP_DESK_AGENT]
    expired = issue_token(TOKEN_KEY, h.a.tenant_id, agent, now - 7200, 3600)
    wrong_key = issue_token(b"another-key-entirely-123456", h.a.tenant_id, agent, now, 3600)
    stranger = issue_token(TOKEN_KEY, h.a.tenant_id, uuid4(), now, 3600)
    swapped_tenant = issue_token(TOKEN_KEY, h.b.tenant_id, agent, now, 3600)
    for token in (expired, wrong_key, stranger, swapped_tenant):
        response = h.client.get(
            f"/v1/verifications/{uuid4()}", headers={"Authorization": f"Bearer {token}"}
        )
        _assert_problem(response, 401)


def test_tampered_token_claims_are_401(h: Harness) -> None:
    token = h.token(h.a)
    prefix, claims, mac = token.split(".")
    import base64
    import json

    raw = json.loads(base64.urlsafe_b64decode(claims + "=" * (-len(claims) % 4)))
    raw["tid"] = str(h.b.tenant_id)
    forged = base64.urlsafe_b64encode(json.dumps(raw).encode()).rstrip(b"=").decode()
    response = h.client.get(
        f"/v1/verifications/{uuid4()}",
        headers={"Authorization": f"Bearer {prefix}.{forged}.{mac}"},
    )
    _assert_problem(response, 401)


def test_auditor_cannot_create_and_agent_cannot_read_audit(h: Harness) -> None:
    _ingest(h)
    response = h.client.post(
        "/v1/verifications",
        json={"ticket_id": "T-100", "employee_id": "EMP-1001", "operation": "password_reset"},
        headers=h.headers(h.a, Role.AUDITOR, idempotency_key="idem-auditor"),
    )
    _assert_problem(response, 403)
    _assert_problem(h.client.get("/v1/audit/events", headers=h.headers(h.a)), 403)


# Verification rules exercised by the endpoints (S1-11 AC04, AC05, AC06).
def test_ticket_employee_mismatch_is_409_and_audited(h: Harness) -> None:
    _ingest(h)
    response = _create(h, employee_id="EMP-1002")
    body = _assert_problem(response, 409)
    assert "explicit confirmation" in body["detail"]
    last = h.audit.chain(h.ctx(h.a))[-1]
    assert last.event_type == "verification.create_rejected" and last.outcome == "rejected"


def test_ticket_operation_mismatch_is_409(h: Harness) -> None:
    _ingest(h)
    _assert_problem(_create(h, operation="privileged_recovery"), 409)


def test_cancelled_session_cannot_be_cancelled_again(h: Harness) -> None:
    _ingest(h)
    vid = _create(h).json()["verification_id"]
    h.client.post(f"/v1/verifications/{vid}/cancel", headers=h.headers(h.a))
    again = h.client.post(f"/v1/verifications/{vid}/cancel", headers=h.headers(h.a))
    _assert_problem(again, 409)


def test_expired_session_reports_expired_and_cannot_be_cancelled(h: Harness) -> None:
    _ingest(h)
    vid = _create(h).json()["verification_id"]
    h.advance(901)
    fetched = h.client.get(f"/v1/verifications/{vid}", headers=h.headers(h.a)).json()
    assert fetched["status"] == "expired" and fetched["expires_in"] == 0
    _assert_problem(h.client.post(f"/v1/verifications/{vid}/cancel", headers=h.headers(h.a)), 409)


def test_unknown_ticket_or_employee_is_404(h: Harness) -> None:
    _assert_problem(_create(h, key="idem-noticket"), 404)
    _ingest(h, employee=None, operation=None)
    _assert_problem(_create(h, key="idem-noemp", employee_id="EMP-9999"), 404)


# FR-03 (ADR-0004): request bodies are capped before authentication and before parsing.
def test_oversized_unauthenticated_body_is_413_with_correlation_id(h: Harness) -> None:
    response = h.client.post(
        "/v1/verifications",
        content=b"{" + b" " * (1024 * 1024) + b"}",
        headers={"Content-Type": "application/json"},
    )
    _assert_problem(response, 413)
    assert h.audit.chain(h.ctx(h.a)) == []


def test_oversized_chunked_body_is_rejected(h: Harness) -> None:
    def chunks() -> Any:
        for _ in range(100):
            yield b" " * 1024

    response = h.client.post(
        "/v1/verifications",
        content=chunks(),
        headers={
            **h.headers(h.a, idempotency_key="idem-chunked"),
            "Content-Type": "application/json",
        },
    )
    _assert_problem(response, 413)


def test_malformed_content_length_is_400(h: Harness) -> None:
    response = h.client.post(
        "/v1/verifications",
        content=b"{}",
        headers={**h.headers(h.a, idempotency_key="idem-cl"), "Content-Length": "12abc"},
    )
    _assert_problem(response, 400)


def test_body_at_the_limit_is_not_rejected_for_size(h: Harness) -> None:
    _ingest(h)
    response = _create(h, communication_session="s" * 100)
    assert response.status_code == 201, response.text


# FR-04 (ADR-0004): control characters in agent API text inputs are a 422, not a 500.
@pytest.mark.parametrize("bad", ["\\u0000", "\\u001b[2J", "\\u007f", "\\ud800"])
def test_control_characters_in_verification_input_are_422(h: Harness, bad: str) -> None:
    _ingest(h)
    # Sent as raw JSON escapes: a lone surrogate cannot be encoded by the client otherwise.
    body = (
        '{"ticket_id": "T-1' + bad + '", "employee_id": "EMP-1001", "operation": "password_reset"}'
    ).encode()
    response = h.client.post(
        "/v1/verifications",
        content=body,
        headers={**h.headers(h.a, idempotency_key="idem-ctl"), "Content-Type": "application/json"},
    )
    _assert_problem(response, 422)
    assert h.verification_repo._items == {}


def test_nul_in_operation_id_is_422(h: Harness) -> None:
    _ingest(h)
    vid = _create(h).json()["verification_id"]
    response = h.client.post(
        "/v1/authorizations",
        json={"verification_id": vid, "operation_id": "op\x00-1"},
        headers=h.headers(h.a, idempotency_key="idem-authz-nul"),
    )
    _assert_problem(response, 422)


def test_nul_in_directory_query_and_path_is_422(h: Harness) -> None:
    query = h.client.get("/v1/users", params={"query": "Bla\x00ke"}, headers=h.headers(h.a))
    _assert_problem(query, 422)
    path = h.client.get("/v1/users/dir-0000%001/methods", headers=h.headers(h.a))
    _assert_problem(path, 422)
    audit = h.client.get(
        "/v1/audit/events",
        params={"correlation_id": "corr\x00x"},
        headers=h.headers(h.a, Role.AUDITOR),
    )
    _assert_problem(audit, 422)
