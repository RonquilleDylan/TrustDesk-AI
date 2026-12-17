"""Agent authentication: the tenant comes only from the verified credential (S1-05 AC03).

Sprint 1 uses short-lived HMAC-signed service tokens (development stand-in until Keycloak in
Sprint 2):

    tdv1.<base64url(JSON claims)>.<base64url(HMAC-SHA256(key, "tdv1." + claims_segment))>

Claims: tid (tenant UUID), sub (agent UUID), iat, exp (Unix seconds). The key is read through
SecretProvider by secret_ref. After the signature and expiry check, the agent must exist in that
tenant and not be disabled; the ROLE comes from the database, not from the token. Tenant
identifiers in headers, query strings or bodies are never read.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from core.clock import Clock
from core.errors import AuthenticationFailed, InvalidSecretRef, SecretNotFound
from core.interfaces import SecretProvider
from core.tenancy import Role, TenantContext

TOKEN_PREFIX = "tdv1"  # noqa: S105 - format version tag, not a credential
MAX_TOKEN_LIFETIME_SECONDS = 8 * 3600
_MAX_TOKEN_LENGTH = 2048


class AgentDirectory(Protocol):
    def active_role(self, tenant_id: UUID, agent_id: UUID) -> Role | None:
        """The agent's role if it exists in the tenant and is not disabled, else None."""
        ...


@dataclass(frozen=True, slots=True)
class TokenClaims:
    tenant_id: UUID
    agent_id: UUID
    issued_at: int
    expires_at: int


def _b64encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64decode(segment: str) -> bytes:
    return base64.urlsafe_b64decode(segment + "=" * (-len(segment) % 4))


def _mac(key: bytes, claims_segment: str) -> bytes:
    return hmac.new(
        key, f"{TOKEN_PREFIX}.{claims_segment}".encode("ascii"), hashlib.sha256
    ).digest()


def issue_token(key: bytes, tenant_id: UUID, agent_id: UUID, issued_at: int, lifetime: int) -> str:
    """Create a token (dev tooling and tests). lifetime is capped at MAX_TOKEN_LIFETIME_SECONDS."""
    if not key:
        raise ValueError("token signing key must not be empty")
    claims = {
        "tid": str(tenant_id),
        "sub": str(agent_id),
        "iat": issued_at,
        "exp": issued_at + min(lifetime, MAX_TOKEN_LIFETIME_SECONDS),
    }
    segment = _b64encode(json.dumps(claims, separators=(",", ":")).encode("utf-8"))
    return f"{TOKEN_PREFIX}.{segment}.{_b64encode(_mac(key, segment))}"


class AgentAuthenticator:
    """Turns an Authorization header into a TenantContext, or raises AuthenticationFailed."""

    def __init__(
        self,
        secrets: SecretProvider,
        key_ref: str,
        agents: AgentDirectory,
        clock: Clock,
    ) -> None:
        self._secrets = secrets
        self._key_ref = key_ref
        self._agents = agents
        self._clock = clock

    def authenticate(self, authorization: str | None, correlation_id: str) -> TenantContext:
        """Verify the bearer token and the agent's current status. Messages are generic."""
        claims = self.verify(authorization)
        role = self._agents.active_role(claims.tenant_id, claims.agent_id)
        if role is None:
            raise AuthenticationFailed("invalid credentials")
        return TenantContext(claims.tenant_id, claims.agent_id, role, correlation_id)

    def verify(self, authorization: str | None) -> TokenClaims:
        """Signature, structure and expiry checks only (no database access)."""
        scheme, _, token = (authorization or "").partition(" ")
        if scheme.lower() != "bearer" or not token or len(token) > _MAX_TOKEN_LENGTH:
            raise AuthenticationFailed("invalid credentials")
        parts = token.strip().split(".")
        if len(parts) != 3 or parts[0] != TOKEN_PREFIX:
            raise AuthenticationFailed("invalid credentials")
        _, segment, signature = parts
        try:
            key = self._secrets.get(self._key_ref)
        except (SecretNotFound, InvalidSecretRef):
            raise AuthenticationFailed("invalid credentials") from None
        try:
            presented = _b64decode(signature)
            if not key or not hmac.compare_digest(_mac(key, segment), presented):
                raise AuthenticationFailed("invalid credentials")
            raw = json.loads(_b64decode(segment))
            claims = TokenClaims(
                tenant_id=UUID(str(raw["tid"])),
                agent_id=UUID(str(raw["sub"])),
                issued_at=int(raw["iat"]),
                expires_at=int(raw["exp"]),
            )
        except (binascii.Error, ValueError, KeyError, TypeError):
            raise AuthenticationFailed("invalid credentials") from None
        now = int(self._clock.now().timestamp())
        if (
            claims.expires_at <= now
            or claims.issued_at > now + 60
            or claims.expires_at - claims.issued_at > MAX_TOKEN_LIFETIME_SECONDS
        ):
            raise AuthenticationFailed("invalid credentials")
        return claims
