"""Redaction of sensitive values before they reach audit events or logs (S1-06 AC05, S1-14 AC04)."""

from __future__ import annotations

import json
import re
from collections.abc import Mapping

REDACTED = "[REDACTED]"

# Key names are split into snake_case tokens (camelCase and hyphens are normalized first) and
# matched by whole token, so forensic fields such as "authorization", "credential_id",
# "communication_session" and "auth_mode" survive while "api_key" or "X-API-Key" do not.
_SENSITIVE_TOKENS = frozenset(
    {
        "password",
        "passwd",
        "passphrase",
        "pwd",
        "secret",
        "token",
        "apikey",
        "bearer",
        "jwt",
        "dsn",
        "cookie",
        "oauth",
    }
)
_SENSITIVE_KEYS = frozenset(
    {
        "credentials",
        "private",
        "client_id",
        "db_pass",
        "db_url",
        "database_url",
        "redis_url",
        "connection_string",
        "conn_str",
        "account_sid",
        "service_account",
        "service_role",
        "session_id",
        "session_key",
    }
)
# Keys ending in "_key" (or equal to "key") are secret unless listed here.
_NON_SECRET_KEYS = frozenset({"public_key", "idempotency_key"})

# Secret formats recognized inside string values. Case-sensitive on purpose: vendor prefixes
# such as AKIA or AIza are only meaningful in their exact case.
_VALUE_PATTERNS = re.compile(
    "|".join(
        (
            r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----",
            r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b",
            r"(?<![A-Za-z0-9])(?:sk-|sk_live_|sk_test_|pk_live_|rk_live_|gh[pousr]_|xox[abprs]-"
            r"|dop_v1_|sntryu_|NRAK-|CCIPAT_|npm_|AIza|SG\.)[A-Za-z0-9_\-.]+",
            r"\beyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+",
            r"(?i:\bbearer)\s+[A-Za-z0-9\-._~+/]+=*",
            r"(?<=://)[^/\s:@]+:[^/\s@]+(?=@)",
        )
    )
)


def _key_tokens(key: str) -> list[str]:
    snake = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", key)
    return [t for t in re.split(r"[^a-z0-9]+", snake.lower()) if t]


def _is_sensitive(key: str) -> bool:
    tokens = _key_tokens(key)
    normalized = "_".join(tokens)
    if normalized in _SENSITIVE_KEYS or any(t in _SENSITIVE_TOKENS for t in tokens):
        return True
    return bool(tokens) and tokens[-1] == "key" and normalized not in _NON_SECRET_KEYS


def _redact_text(text: str) -> str:
    stripped = text.strip()
    if stripped[:1] in ("{", "["):
        try:
            parsed = json.loads(stripped)
        except ValueError:
            pass
        else:
            return json.dumps(redact(parsed))
    return _VALUE_PATTERNS.sub(REDACTED, text)


def redact_mapping(data: Mapping[str, object]) -> dict[str, object]:
    """Return a copy of data with sensitive values replaced. The input is never modified."""
    return {k: REDACTED if _is_sensitive(k) else redact(v) for k, v in data.items()}


def redact(value: object) -> object:
    """Return a copy of value with sensitive keys and recognizable secret values replaced."""
    if isinstance(value, Mapping):
        return redact_mapping({str(k): v for k, v in value.items()})
    if isinstance(value, list | tuple):
        return [redact(v) for v in value]
    if isinstance(value, str):
        return _redact_text(value)
    return value
