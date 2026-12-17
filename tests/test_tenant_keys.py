"""S1-05 AC04 and AC05: tenant-scoped cache keys and queue messages."""

from __future__ import annotations

import pytest

from core.errors import MissingTenantContext
from core.keys import InMemoryKeyValueStore, TenantCache, queue_message, queue_name, tenant_key
from tests.factories import make_ctx


def test_same_resource_id_in_two_tenants_gets_two_keys() -> None:
    a, b = make_ctx(), make_ctx()
    assert tenant_key(a, "ticket", "T-1") != tenant_key(b, "ticket", "T-1")
    assert str(a.tenant_id) in tenant_key(a, "ticket", "T-1")


def test_tenant_cache_keeps_tenants_separate() -> None:
    store = InMemoryKeyValueStore()
    cache = TenantCache(store, "ticket", ttl_seconds=60)
    a, b = make_ctx(), make_ctx()
    cache.set(a, "T-1", b"tenant-a")
    cache.set(b, "T-1", b"tenant-b")
    assert cache.get(a, "T-1") == b"tenant-a"
    assert cache.get(b, "T-1") == b"tenant-b"
    cache.delete(b, "T-1")
    assert cache.get(a, "T-1") == b"tenant-a"
    assert len(store.data) == 1


@pytest.mark.parametrize("resource_id", ["", "x:trustdesk:other", "has space", "a" * 257])
def test_unsafe_resource_ids_cannot_address_another_key(resource_id: str) -> None:
    with pytest.raises(ValueError):
        tenant_key(make_ctx(), "ticket", resource_id)


@pytest.mark.parametrize("namespace", ["", "Ticket", "a:b", "x y"])
def test_unsafe_namespaces_are_rejected(namespace: str) -> None:
    with pytest.raises(ValueError):
        tenant_key(make_ctx(), namespace, "T-1")


def test_missing_context_is_rejected_before_any_key_is_built() -> None:
    store = InMemoryKeyValueStore()
    cache = TenantCache(store, "ticket", ttl_seconds=60)
    with pytest.raises(MissingTenantContext):
        cache.set(None, "T-1", b"x")  # type: ignore[arg-type]
    with pytest.raises(MissingTenantContext):
        queue_message(None, "ingest", {})  # type: ignore[arg-type]
    assert store.data == {}


def test_queue_messages_carry_the_context_tenant_only() -> None:
    a, b = make_ctx(correlation_id="corr-q"), make_ctx()
    message = queue_message(a, "ingest", {"ticket_id": "T-1"})
    assert message.tenant_id == str(a.tenant_id)
    assert message.correlation_id == "corr-q"
    assert queue_name(a, "events") != queue_name(b, "events")
    with pytest.raises(ValueError, match="tenant_id"):
        queue_message(a, "ingest", {"tenant_id": str(b.tenant_id)})
