"""Tenant context. Derived from the authenticated credential, never from request data."""

from __future__ import annotations

import enum
from dataclasses import dataclass
from uuid import UUID

from core.errors import MissingTenantContext


class Role(enum.StrEnum):
    HELP_DESK_AGENT = "help_desk_agent"
    SECURITY_APPROVER = "security_approver"
    TENANT_ADMIN = "tenant_admin"
    AUDITOR = "auditor"
    # In-process only: the actor of webhook processing. agent_id then holds the integration_id.
    # Never stored in agents.role and never granted any agent permission.
    INTEGRATION = "integration"


@dataclass(frozen=True, slots=True)
class TenantContext:
    tenant_id: UUID
    agent_id: UUID
    role: Role
    correlation_id: str

    def __post_init__(self) -> None:
        if not self.correlation_id:
            raise ValueError("correlation_id must not be empty")


def require_context(ctx: TenantContext | None) -> TenantContext:
    """Fail safe: reject any tenant-owned operation that has no valid tenant context."""
    if not isinstance(ctx, TenantContext):
        raise MissingTenantContext("tenant context is required for tenant-owned data")
    return ctx
