"""Webhook authentication (S1-08 AC01-AC03, AC07).

The canonical message, from docs/openapi.yaml (ingestEvent):

    UTF-8(credential_id) \\n UTF-8(timestamp) \\n METHOD \\n raw request target \\n raw body bytes

signed with HMAC-SHA256 using the integration's secret, read through SecretProvider by secret_ref.
The signature is checked over the exact raw bytes BEFORE the body is parsed. The comparison is
constant-time. The secret is never logged, returned or placed in an exception message.
"""

from __future__ import annotations

import hashlib
import hmac
import re
from dataclasses import dataclass

from core.clock import Clock
from core.errors import (
    AuthenticationFailed,
    InvalidSecretRef,
    NotFound,
    SecretNotFound,
)
from core.interfaces import SecretProvider, WebhookCredentialResolver
from core.models import WebhookCredential

DEFAULT_FRESHNESS_SECONDS = 300
_CREDENTIAL_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{7,127}$")
_TIMESTAMP = re.compile(r"^[0-9]{1,12}$")
_SIGNATURE = re.compile(r"^(?:sha256=)?([0-9a-fA-F]{64})$")


@dataclass(frozen=True, slots=True)
class WebhookRequest:
    """The parts of an HTTP request that are signed. All values are untrusted until verified."""

    credential_id: str | None
    timestamp: str | None
    signature: str | None
    method: str
    target: str
    body: bytes


class WebhookRejected(AuthenticationFailed):
    """Signature check failed. reason is a short, safe code for audit; credential may be None.

    credential is set when the credential ID resolved, so the rejection can be audited in that
    integration's tenant. Its binding is NOT trusted for anything else.
    """

    def __init__(self, reason: str, credential: WebhookCredential | None = None) -> None:
        super().__init__("webhook authentication failed")
        self.reason = reason
        self.credential = credential


def canonical_message(
    credential_id: str, timestamp: str, method: str, target: str, body: bytes
) -> bytes:
    """Bytes that the sender signs and the receiver verifies."""
    head = "\n".join((credential_id, timestamp, method.upper(), target))
    return head.encode("utf-8") + b"\n" + body


def sign(
    secret: bytes, credential_id: str, timestamp: str, method: str, target: str, body: bytes
) -> str:
    """Hex HMAC-SHA256 signature; used by senders, the simulation script and tests."""
    message = canonical_message(credential_id, timestamp, method, target, body)
    return hmac.new(secret, message, hashlib.sha256).hexdigest()


class WebhookAuthenticator:
    """Verifies credential, freshness and signature, and returns the trusted binding."""

    def __init__(
        self,
        resolver: WebhookCredentialResolver,
        secrets: SecretProvider,
        clock: Clock,
        freshness_seconds: int = DEFAULT_FRESHNESS_SECONDS,
    ) -> None:
        self._resolver = resolver
        self._secrets = secrets
        self._clock = clock
        self._freshness = freshness_seconds

    def authenticate(self, request: WebhookRequest) -> WebhookCredential:
        """Return the credential binding, or raise WebhookRejected. Fails closed on any doubt."""
        credential_id = request.credential_id or ""
        if not _CREDENTIAL_ID.fullmatch(credential_id):
            raise WebhookRejected("missing_or_malformed_credential_id")
        try:
            credential = self._resolver.resolve(credential_id)
        except NotFound:
            raise WebhookRejected("unknown_credential") from None

        timestamp = request.timestamp or ""
        if not _TIMESTAMP.fullmatch(timestamp):
            raise WebhookRejected("missing_or_malformed_timestamp", credential)
        skew = abs(self._clock.now().timestamp() - int(timestamp))
        if skew > self._freshness:
            raise WebhookRejected("stale_timestamp", credential)

        match = _SIGNATURE.fullmatch(request.signature or "")
        if match is None:
            raise WebhookRejected("missing_or_malformed_signature", credential)
        try:
            secret = self._secrets.get(credential.secret_ref)
        except (SecretNotFound, InvalidSecretRef):
            raise WebhookRejected("signing_secret_unavailable", credential) from None
        if not secret:
            raise WebhookRejected("signing_secret_unavailable", credential)
        expected = sign(
            secret, credential_id, timestamp, request.method, request.target, request.body
        )
        if not hmac.compare_digest(expected, match.group(1).lower()):
            raise WebhookRejected("invalid_signature", credential)
        return credential
