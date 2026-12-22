"""Audit services shared by every sink (S1-06).

AuditReader is the read side used by GET /v1/audit/events. InMemoryHashChainAuditSink is a
complete hash-chained sink for tests and the in-process demo; PostgresAuditSink (audit/postgres.py)
leaves hashing to the database trigger and returns the stored hashes.
"""

from __future__ import annotations

import threading
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID, uuid4

from audit.chain import ChainRecord, compute_hash, normalize_detail
from core.clock import Clock, SystemClock
from core.models import AuditEvent
from core.redaction import redact_mapping
from core.tenancy import TenantContext, require_context

MAX_AUDIT_PAGE = 200


@dataclass(frozen=True, slots=True)
class AuditQuery:
    """Filters for AuditReader.list_events. after_pos is the exclusive cursor (chain position)."""

    correlation_id: str | None = None
    target: str | None = None
    since: datetime | None = None
    after_pos: int = 0
    limit: int = 50


class AuditReader(Protocol):
    def list_events(self, ctx: TenantContext, query: AuditQuery) -> Sequence[AuditEvent]:
        """Events of ctx's tenant matching query, in chain order, at most query.limit."""
        ...


def prepare_detail(detail: Mapping[str, object] | None) -> dict[str, object]:
    """Redact, then normalize detail so it hashes the same in Python and PostgreSQL (AC05)."""
    normalized = normalize_detail(redact_mapping(detail or {}))
    assert isinstance(normalized, dict)  # noqa: S101 - normalize_detail preserves mappings
    return normalized


class InMemoryHashChainAuditSink:
    """Thread-safe hash-chained AuditSink and AuditReader. One lock per tenant (AC04)."""

    def __init__(self, clock: Clock | None = None) -> None:
        self._clock = clock or SystemClock()
        self._chains: dict[UUID, list[ChainRecord]] = defaultdict(list)
        self._locks: dict[UUID, threading.Lock] = defaultdict(threading.Lock)
        self._registry_lock = threading.Lock()

    def record(
        self,
        ctx: TenantContext,
        *,
        event_type: str,
        outcome: str,
        target: str | None = None,
        detail: Mapping[str, object] | None = None,
    ) -> AuditEvent:
        """Append an event to ctx's tenant chain and return it with its hash."""
        checked = require_context(ctx)
        prepared = prepare_detail(detail)
        with self._registry_lock:
            lock = self._locks[checked.tenant_id]
        with lock:
            chain = self._chains[checked.tenant_id]
            prev = chain[-1].hash if chain else None
            unhashed = ChainRecord(
                tenant_id=checked.tenant_id,
                chain_pos=len(chain) + 1,
                event_id=uuid4(),
                occurred_at=self._clock.now(),
                event_type=event_type,
                correlation_id=checked.correlation_id,
                actor=str(checked.agent_id),
                target=target,
                outcome=outcome,
                detail=prepared,
                prev_hash=prev,
                hash=b"",
            )
            stored = _with_hash(unhashed)
            chain.append(stored)
        return to_audit_event(stored)

    def list_by_correlation(self, ctx: TenantContext, correlation_id: str) -> Sequence[AuditEvent]:
        """Events for this tenant and correlation ID, in recorded order."""
        return self._matching(ctx, AuditQuery(correlation_id=correlation_id))

    def list_events(self, ctx: TenantContext, query: AuditQuery) -> Sequence[AuditEvent]:
        """Filtered page of ctx's tenant chain."""
        return self._matching(ctx, query)[: query.limit]

    def _matching(self, ctx: TenantContext, query: AuditQuery) -> list[AuditEvent]:
        return [
            to_audit_event(r)
            for r in self._snapshot(ctx)
            if r.chain_pos > query.after_pos
            and (query.correlation_id is None or r.correlation_id == query.correlation_id)
            and (query.target is None or r.target == query.target)
            and (query.since is None or r.occurred_at >= query.since)
        ]

    def chain(self, ctx: TenantContext) -> Sequence[ChainRecord]:
        """The full stored chain of ctx's tenant, for verification."""
        return self._snapshot(ctx)

    def _snapshot(self, ctx: TenantContext) -> list[ChainRecord]:
        tenant = require_context(ctx).tenant_id
        with self._registry_lock:
            lock = self._locks[tenant]
        with lock:
            return list(self._chains.get(tenant, []))


def _with_hash(record: ChainRecord) -> ChainRecord:
    return ChainRecord(
        tenant_id=record.tenant_id,
        chain_pos=record.chain_pos,
        event_id=record.event_id,
        occurred_at=record.occurred_at,
        event_type=record.event_type,
        correlation_id=record.correlation_id,
        actor=record.actor,
        target=record.target,
        outcome=record.outcome,
        detail=record.detail,
        prev_hash=record.prev_hash,
        hash=compute_hash(record),
    )


def to_audit_event(record: ChainRecord) -> AuditEvent:
    """API-facing view of a stored chain record."""
    return AuditEvent(
        event_id=record.event_id,
        occurred_at=record.occurred_at,
        event_type=record.event_type,
        correlation_id=record.correlation_id,
        outcome=record.outcome or "",
        actor=record.actor,
        target=record.target,
        detail=dict(record.detail),
        chain_pos=record.chain_pos,
        prev_hash=record.prev_hash.hex() if record.prev_hash is not None else None,
        hash=record.hash.hex(),
    )
