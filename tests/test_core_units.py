"""Unit tests for small core utilities."""

from __future__ import annotations

from datetime import UTC, timedelta
from uuid import uuid4

import pytest

from core.models import DecisionKind, PolicyDecision
from core.redaction import REDACTED, redact, redact_mapping
from core.tenancy import Role, TenantContext
from tests.fakes import FixedClock


def test_redact_hides_sensitive_keys_case_insensitively() -> None:
    result = redact_mapping(
        {"Password": "p", "X-API-Key": "k", "Authorization": "Bearer t", "ok": 1}
    )
    assert result == {
        "Password": REDACTED,
        "X-API-Key": REDACTED,
        "Authorization": REDACTED,
        "ok": 1,
    }


def test_redact_recurses_into_nested_structures_without_mutating_input() -> None:
    original = {"a": [{"token": "t1"}, {"fine": "x"}], "b": {"client_secret": "s"}}
    result = redact(original)
    assert result == {"a": [{"token": REDACTED}, {"fine": "x"}], "b": {"client_secret": REDACTED}}
    assert original["b"] == {"client_secret": "s"}


def test_tenant_context_requires_correlation_id() -> None:
    with pytest.raises(ValueError, match="correlation_id"):
        TenantContext(uuid4(), uuid4(), Role.HELP_DESK_AGENT, "")


def test_policy_decision_requires_a_reason() -> None:
    with pytest.raises(ValueError, match="reason"):
        PolicyDecision(DecisionKind.BLOCKED, (), 1)


def test_fixed_clock_is_utc_and_advances() -> None:
    clock = FixedClock()
    start = clock.now()
    assert start.tzinfo is UTC
    clock.advance(timedelta(minutes=5))
    assert clock.now() - start == timedelta(minutes=5)


@pytest.mark.parametrize(
    "secret",
    [
        "AKIAABCDEFGHIJKLMNOP",
        "ASIAABCDEFGHIJKLMNOP",
        "ghp_xxx",
        "gho_abc123",
        "sk-abc123",
        "sk_live_abc123",
        "sk_test_abc123",
        "pk_live_abc123",
        "rk_live_abc123",
        "xoxb-123-abc",
        "xoxp-123-abc",
        "dop_v1_abc123",
        "SG.abc.def",
        "sntryu_abc123",
        "NRAK-ABC123",
        "CCIPAT_abc123",
        "AIzaSyAbc123",
        "npm_abc123",
        "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.c2lnbmF0dXJl",
        "Bearer abc.def-ghi",
        "-----BEGIN PRIVATE KEY-----\nMIIabc\n-----END PRIVATE KEY-----",
    ],
)
def test_redact_scans_values_under_ordinary_keys(secret: str) -> None:
    result = redact({"note": f"caller read me {secret} today"})
    assert isinstance(result, dict)
    assert secret not in str(result)
    assert result["note"] == f"caller read me {REDACTED} today"


def test_redact_hides_password_in_connection_string_value() -> None:
    result = redact({"detail": "postgresql://app:hunter2@db/trustdesk"})
    assert result == {"detail": f"postgresql://{REDACTED}@db/trustdesk"}


def test_redact_scans_nested_json_text() -> None:
    result = redact({"raw_body": '{"password": "hunter2", "note": "ghp_abc"}'})
    assert isinstance(result, dict)
    assert "hunter2" not in str(result) and "ghp_abc" not in str(result)


def test_redact_keeps_forensic_audit_fields() -> None:
    detail = {
        "authorization": "granted",
        "credential_id": "Y3JlZA",
        "communication_session": "CALL-2081",
        "auth_mode": "native",
        "author": "agent-7",
        "keyboard": "us",
        "public_key": "pk",
        "verification_id": "v-1",
        "correlation_id": "c-1",
        "risk_state": {"media": "uncertain"},
    }
    assert redact_mapping(detail) == detail


@pytest.mark.parametrize(
    "key",
    [
        "apiKey",
        "clientSecret",
        "access_token",
        "refresh_token",
        "private_key",
        "signing_key",
        "db_password",
        "database_url",
        "session_id",
        "Set-Cookie",
        "credentials",
    ],
)
def test_redact_hides_sensitive_key_names(key: str) -> None:
    assert redact_mapping({key: "v"}) == {key: REDACTED}
