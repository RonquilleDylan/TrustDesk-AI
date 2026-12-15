"""Domain errors. The API layer maps these to HTTP Problem responses (S1-07)."""

from __future__ import annotations


class TrustDeskError(Exception):
    """Base class for all domain errors."""


class MissingTenantContext(TrustDeskError):
    """A tenant-owned operation was attempted without a tenant context. Never run unscoped."""


class NotFound(TrustDeskError):
    """Record not in the caller's tenant. Also used for other-tenant records (no leak)."""


class InvalidEvent(TrustDeskError):
    """An inbound event could not be normalized. The message is safe to record and return."""


class SecretNotFound(TrustDeskError):
    """The referenced secret does not exist."""


class InvalidSecretRef(TrustDeskError):
    """The secret reference is malformed or attempts path traversal."""
