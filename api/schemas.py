"""Request and response bodies, mirroring components/schemas in docs/openapi.yaml.

Request models forbid unknown fields, so a client-supplied tenant_id, risk score or
allowed-methods list is rejected instead of silently carried along (S1-12 AC06).
"""

from __future__ import annotations

from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

from core.models import OperationType


def _reject_unsafe_characters(value: str) -> str:
    """Reject NUL and other control characters and lone surrogates (review FR-04).

    PostgreSQL text and jsonb cannot store NUL; rejecting them here gives a 422 instead of a 500.
    """
    if any(ch < " " or ch == "\x7f" or "\ud800" <= ch <= "\udfff" for ch in value):
        raise ValueError("must not contain control or invalid characters")
    return value


# Every client string that can reach the database is declared with this type.
SafeStr = Annotated[str, AfterValidator(_reject_unsafe_characters)]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class VerificationCreate(StrictModel):
    ticket_id: SafeStr = Field(min_length=1, max_length=128)
    employee_id: SafeStr = Field(min_length=1, max_length=64)
    operation: OperationType
    communication_session: SafeStr | None = Field(default=None, max_length=128)


class AuthorizationRequest(StrictModel):
    verification_id: SafeStr = Field(min_length=1, max_length=64)
    operation_id: SafeStr = Field(min_length=1, max_length=64)


class RiskState(BaseModel):
    media: str
    social_engineering: str
    requires_step_up: bool


class VerificationOut(BaseModel):
    verification_id: str
    status: str
    expires_in: int
    available_methods: list[str]
    authorization: str
    risk_state: RiskState


class AuthorizationDecisionOut(BaseModel):
    decision: str
    reasons: list[str]
    policy_version: int


class DirectoryIdentityOut(BaseModel):
    directory_id: str
    display_name: str
    employee_id: str | None
    enrolled: bool


class DirectoryPage(BaseModel):
    items: list[DirectoryIdentityOut]


class AuthMethodOut(BaseModel):
    method: str
    credential_label: str
    device_bound: bool | None


class AuthMethodPage(BaseModel):
    items: list[AuthMethodOut]


class AuditEventOut(BaseModel):
    event_id: str
    occurred_at: str
    event_type: str
    correlation_id: str
    actor: str | None
    target: str | None
    outcome: str | None
    prev_hash: str | None
    hash: str | None


class AuditPage(BaseModel):
    items: list[AuditEventOut]
    next_cursor: str | None


class EventReceiptOut(BaseModel):
    receipt_id: str
    status: str


class HealthOut(BaseModel):
    status: str
    components: dict[str, str]
