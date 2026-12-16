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


class AuthenticationFailed(TrustDeskError):
    """Missing, malformed, expired or unknown credentials. Mapped to 401; the message is generic."""


class PermissionDenied(TrustDeskError):
    """Authenticated, but the role may not perform this action. Mapped to 403."""


class Conflict(TrustDeskError):
    """The request conflicts with current state (such as an identity mismatch). Mapped to 409."""


class InvalidTransition(Conflict):
    """A state transition that the state machine does not allow. The state is left unchanged."""


class IdempotencyConflict(Conflict):
    """An Idempotency-Key was reused with a different request, or the first use is in flight."""


class NotImplementedYet(TrustDeskError):
    """In the contract but not built this sprint. Mapped to 501, never a simulated success."""
