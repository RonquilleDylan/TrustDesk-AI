"""Frozen shared interfaces (S1-00).

Rules:
  * Every tenant-owned operation takes a TenantContext as its first argument.
  * A record in another tenant is reported as NotFound, exactly like a missing record.
  * Changing a signature here requires a PR reviewed by the owners of every dependent story.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Protocol
from uuid import UUID

from core.models import (
    AdapterHealth,
    AuditEvent,
    DirectoryIdentity,
    NormalizedEvent,
    PolicyDecision,
    PolicyInput,
    Ticket,
    Verification,
    VerificationStatus,
    WebhookCredential,
)
from core.tenancy import TenantContext

MAX_DIRECTORY_RESULTS = 25


class WebhookCredentialResolver(Protocol):
    def resolve(self, credential_id: str) -> WebhookCredential:
        """Resolve the opaque credential ID to its authoritative tenant/vendor/adapter binding.

        This lookup happens before a TenantContext exists. It must return exactly one enabled
        credential or fail closed as NotFound; callers must not supply tenant or vendor values to
        select the record. The returned secret_ref is resolved through SecretProvider, and the
        binding is trusted only after the request signature is verified.
        """
        ...


class TicketRepository(Protocol):
    def upsert_from_event(self, ctx: TenantContext, event: NormalizedEvent) -> Ticket:
        """Create the ticket for (vendor, external ticket id) in this tenant, or return it.

        Idempotent: the same event twice yields the same ticket and no duplicate.
        """
        ...

    def get(self, ctx: TenantContext, ticket_id: UUID) -> Ticket:
        """Raises NotFound if absent or owned by another tenant."""
        ...


class VerificationRepository(Protocol):
    def add(self, ctx: TenantContext, verification: Verification) -> Verification: ...

    def get(self, ctx: TenantContext, verification_id: UUID) -> Verification:
        """Raises NotFound if absent or owned by another tenant."""
        ...

    def update_status(
        self, ctx: TenantContext, verification_id: UUID, status: VerificationStatus
    ) -> Verification:
        """Persist a status change. Transition rules live in the state machine (S1-11), not here."""
        ...


class AuditSink(Protocol):
    def record(
        self,
        ctx: TenantContext,
        *,
        event_type: str,
        outcome: str,
        target: str | None = None,
        detail: Mapping[str, object] | None = None,
    ) -> AuditEvent:
        """Append an event under ctx.correlation_id. Sensitive detail values are redacted."""
        ...

    def list_by_correlation(self, ctx: TenantContext, correlation_id: str) -> Sequence[AuditEvent]:
        """Events for this tenant and correlation ID, in recorded order."""
        ...


class TicketingAdapter(Protocol):
    vendor: str
    is_mock: bool

    def normalize(self, raw: Mapping[str, object]) -> NormalizedEvent:
        """Map a vendor payload to the internal schema. Raises InvalidEvent with a clear reason.

        Webhook ingestion = signature check, then normalize(), then
        TicketRepository.upsert_from_event().
        """
        ...

    def fetch_ticket(self, external_ticket_id: str) -> NormalizedEvent:
        """Raises NotFound if the vendor has no such ticket."""
        ...

    def update_status(self, external_ticket_id: str, status: str) -> None:
        """Raises NotFound if the vendor has no such ticket."""
        ...

    def health(self) -> AdapterHealth: ...


class DirectoryProvider(Protocol):
    def search(
        self, ctx: TenantContext, query: str, limit: int = 10
    ) -> Sequence[DirectoryIdentity]:
        """All matching candidates, at most min(limit, MAX_DIRECTORY_RESULTS).

        Never auto-selects. Ambiguous matches are all returned.
        """
        ...

    def get(self, ctx: TenantContext, directory_object_id: str) -> DirectoryIdentity:
        """Lookup by immutable directory object ID. Raises NotFound."""
        ...


class PolicyEngine(Protocol):
    @property
    def version(self) -> int: ...

    def evaluate(self, ctx: TenantContext, policy_input: PolicyInput) -> PolicyDecision:
        """Deterministic. Deny by default. A decision always has at least one reason."""
        ...


class SecretProvider(Protocol):
    def get(self, secret_ref: str) -> bytes:
        """Resolve a secret reference. Raises InvalidSecretRef or SecretNotFound.

        Callers must never log or audit the returned value.
        """
        ...
