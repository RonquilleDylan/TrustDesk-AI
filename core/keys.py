"""Tenant-scoped cache keys and queue messages (S1-05 AC04, product invariant 3).

Every key written to Redis and every queued message carries the tenant from the authenticated
TenantContext. Two tenants that use the same resource identifier therefore never share a key.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Protocol

from core.tenancy import TenantContext, require_context

KEY_PREFIX = "trustdesk"
# Namespaces and identifiers are restricted so a value can never inject a separator and address
# another tenant's key (for example an identifier of "x:tenant:<other>").
_NAMESPACE = re.compile(r"^[a-z][a-z0-9_]{0,63}$")
_FORBIDDEN_IN_ID = re.compile(r"[:\s]")


def tenant_key(ctx: TenantContext, namespace: str, resource_id: str) -> str:
    """Build `trustdesk:<tenant_id>:<namespace>:<resource_id>`.

    Raises MissingTenantContext without a context and ValueError for an unsafe namespace or id.
    """
    tenant = require_context(ctx).tenant_id
    if not _NAMESPACE.fullmatch(namespace):
        raise ValueError("cache namespace must be lowercase snake_case")
    if not resource_id or len(resource_id) > 256 or _FORBIDDEN_IN_ID.search(resource_id):
        raise ValueError("cache resource id must be 1-256 characters without ':' or whitespace")
    return f"{KEY_PREFIX}:{tenant}:{namespace}:{resource_id}"


@dataclass(frozen=True, slots=True)
class QueueMessage:
    """A unit of background work. tenant_id is taken from the context, never from the payload."""

    tenant_id: str
    correlation_id: str
    kind: str
    payload: Mapping[str, object] = field(default_factory=dict)


def queue_message(ctx: TenantContext, kind: str, payload: Mapping[str, object]) -> QueueMessage:
    """Create a queue message bound to ctx's tenant. A payload 'tenant_id' is rejected."""
    checked = require_context(ctx)
    if "tenant_id" in payload:
        raise ValueError("queue payloads must not carry tenant_id; it comes from the context")
    return QueueMessage(str(checked.tenant_id), checked.correlation_id, kind, dict(payload))


def queue_name(ctx: TenantContext, queue: str) -> str:
    """Per-tenant queue name, so workers can never pop another tenant's work by mistake."""
    return tenant_key(ctx, "queue", queue)


class KeyValueStore(Protocol):
    """The subset of the Redis client the tenant cache needs (redis.Redis satisfies it)."""

    def get(self, name: str) -> bytes | None: ...

    def set(
        self, name: str, value: bytes, ex: int | None = None, nx: bool = False
    ) -> bool | None: ...

    def delete(self, *names: str) -> int: ...


class TenantCache:
    """Key-value cache whose every key is namespaced by the caller's tenant."""

    def __init__(self, store: KeyValueStore, namespace: str, ttl_seconds: int) -> None:
        self._store = store
        self._namespace = namespace
        self._ttl = ttl_seconds

    def get(self, ctx: TenantContext, resource_id: str) -> bytes | None:
        """Value for resource_id in ctx's tenant, or None."""
        return self._store.get(tenant_key(ctx, self._namespace, resource_id))

    def set(self, ctx: TenantContext, resource_id: str, value: bytes) -> None:
        """Store value for resource_id in ctx's tenant with the configured TTL."""
        self._store.set(tenant_key(ctx, self._namespace, resource_id), value, ex=self._ttl)

    def delete(self, ctx: TenantContext, resource_id: str) -> None:
        """Remove resource_id from ctx's tenant only."""
        self._store.delete(tenant_key(ctx, self._namespace, resource_id))


class InMemoryKeyValueStore:
    """Dict-backed KeyValueStore for tests and single-process development. TTL is not enforced."""

    def __init__(self) -> None:
        self.data: dict[str, bytes] = {}

    def get(self, name: str) -> bytes | None:
        return self.data.get(name)

    def set(self, name: str, value: bytes, ex: int | None = None, nx: bool = False) -> bool | None:
        if nx and name in self.data:
            return None
        self.data[name] = value
        return True

    def delete(self, *names: str) -> int:
        return sum(1 for n in names if self.data.pop(n, None) is not None)
