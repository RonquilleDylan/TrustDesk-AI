"""Domain models and enumerations.

Enum values match docs/openapi.yaml and the CHECK constraints in the database migration.
"""

from __future__ import annotations

import enum
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID


class OperationType(enum.StrEnum):
    GENERAL_SUPPORT = "general_support"
    PASSWORD_RESET = "password_reset"  # noqa: S105 - operation name, not a credential
    ACCOUNT_UNLOCK = "account_unlock"
    MFA_RESET = "mfa_reset"
    PRIVILEGED_RECOVERY = "privileged_recovery"
    SENSITIVE_DISCLOSURE = "sensitive_disclosure"


class VerificationStatus(enum.StrEnum):
    CREATED = "created"
    PENDING = "pending"
    VERIFIED = "verified"
    FAILED = "failed"
    EXPIRED = "expired"
    CANCELLED = "cancelled"


class MediaState(enum.StrEnum):
    """Deepfake detector outcome. UNAVAILABLE and UNCERTAIN are never equivalent to CLEAN_SIGNAL."""

    CLEAN_SIGNAL = "clean_signal"
    SUSPICIOUS = "suspicious"
    UNCERTAIN = "uncertain"
    UNAVAILABLE = "unavailable"


class SocialEngineeringState(enum.StrEnum):
    NONE_OBSERVED = "none_observed"
    OBSERVED = "observed"
    UNCERTAIN = "uncertain"
    UNAVAILABLE = "unavailable"


class DecisionKind(enum.StrEnum):
    GRANTED = "granted"
    BLOCKED = "blocked"
    AWAITING_APPROVAL = "awaiting_approval"
    DENIED = "denied"


class EventType(enum.StrEnum):
    TICKET_CREATED = "ticket_created"
    TICKET_UPDATED = "ticket_updated"
    CALL_STARTED = "call_started"
    CALL_ENDED = "call_ended"


class HealthStatus(enum.StrEnum):
    OK = "ok"
    DEGRADED = "degraded"
    DOWN = "down"


@dataclass(frozen=True, slots=True)
class NormalizedEvent:
    """Vendor-independent inbound event. Claimed identity fields are claims, not proof."""

    external_event_id: str
    source_vendor: str
    event_type: EventType
    occurred_at: datetime
    ticket_id: str | None = None
    communication_session: str | None = None
    claimed_employee_id: str | None = None
    assigned_agent_id: str | None = None
    requested_operation: OperationType | None = None
    schema_version: str = "1"


@dataclass(frozen=True, slots=True)
class WebhookCredential:
    """Server-side binding for a webhook credential; the secret itself is never returned."""

    credential_id: str
    integration_id: UUID
    tenant_id: UUID
    source_vendor: str
    adapter: str
    secret_ref: str


@dataclass(frozen=True, slots=True)
class Ticket:
    ticket_id: UUID
    source_vendor: str
    external_ticket_id: str
    claimed_employee_id: str | None = None
    assigned_agent_ref: str | None = None
    requested_operation: OperationType | None = None
    status: str | None = None


@dataclass(frozen=True, slots=True)
class Verification:
    verification_id: UUID
    ticket_id: UUID
    identity_id: UUID
    operation: OperationType
    requested_by_agent_id: UUID
    status: VerificationStatus
    expires_at: datetime


@dataclass(frozen=True, slots=True)
class DirectoryIdentity:
    directory_object_id: str
    display_name: str
    employee_id: str | None = None
    enrolled: bool = False
    # Internal primary key of the identity row. Never returned by the API (directory_id is).
    identity_id: UUID | None = None


@dataclass(frozen=True, slots=True)
class AuditEvent:
    event_id: UUID
    occurred_at: datetime
    event_type: str
    correlation_id: str
    outcome: str
    actor: str | None = None
    target: str | None = None
    detail: Mapping[str, object] = field(default_factory=dict)
    # Hash-chain fields (S1-06). Hex-encoded SHA-256; None only for sinks that do not chain.
    chain_pos: int | None = None
    prev_hash: str | None = None
    hash: str | None = None


@dataclass(frozen=True, slots=True)
class AdapterHealth:
    name: str
    status: HealthStatus
    is_mock: bool


@dataclass(frozen=True, slots=True)
class PolicyInput:
    """Everything the policy engine may look at. Built ONLY from server-side state.

    Never populate any field from client-supplied request data (risk, tenant, identity).
    """

    operation: OperationType
    verification_status: VerificationStatus
    evidence_valid: bool
    media: MediaState
    social_engineering: SocialEngineeringState


@dataclass(frozen=True, slots=True)
class PolicyDecision:
    kind: DecisionKind
    reasons: tuple[str, ...]
    policy_version: int

    def __post_init__(self) -> None:
        if not self.reasons:
            raise ValueError("a policy decision must carry at least one reason (auditable)")


class ReceiptStatus(enum.StrEnum):
    ACCEPTED = "accepted"
    DUPLICATE = "duplicate"
    REJECTED = "rejected"


@dataclass(frozen=True, slots=True)
class EventReceipt:
    """Result of webhook ingestion. A duplicate returns the receipt_id of the first delivery."""

    receipt_id: UUID
    status: ReceiptStatus


@dataclass(frozen=True, slots=True)
class AuthMethod:
    method: str
    credential_label: str
    device_bound: bool | None = None
