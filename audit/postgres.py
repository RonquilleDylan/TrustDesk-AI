"""PostgreSQL audit sink (S1-06).

Inside a state change's transaction (database.transaction), events are appended on that
transaction's application-login connection through append_audit_event() (migration 0003/0004,
ADR-0004), so the change and its event commit together. Outside a transaction, events are
appended through the dedicated audit-writer login. Either way the BEFORE INSERT trigger
audit_events_set_hash() assigns chain_pos, prev_hash and hash under a per-tenant advisory lock,
so concurrent writers produce one consistent chain (AC04). UPDATE, DELETE and TRUNCATE are
rejected by triggers for every role (S1-04 AC04). Reads use the application login.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from typing import Any
from uuid import UUID

from sqlalchemy import Engine, text

from audit.chain import ChainRecord
from audit.service import AuditQuery, prepare_detail, to_audit_event
from core.models import AuditEvent
from core.tenancy import TenantContext, require_context
from database.transaction import active_connection, connect

# Every query below selects the same columns, in this order, for _record():
# tenant_id, chain_pos, event_id, occurred_at, event_type, correlation_id, actor, target,
# outcome, detail, prev_hash, hash. They are written out in each statement so every SQL string
# is a literal (no interpolation into text()).


def _record(row: Any) -> ChainRecord:
    return ChainRecord(
        tenant_id=row.tenant_id,
        chain_pos=row.chain_pos,
        event_id=row.event_id,
        occurred_at=row.occurred_at,
        event_type=row.event_type,
        correlation_id=row.correlation_id,
        actor=row.actor,
        target=row.target,
        outcome=row.outcome,
        detail=row.detail or {},
        prev_hash=bytes(row.prev_hash) if row.prev_hash is not None else None,
        hash=bytes(row.hash),
    )


class PostgresAuditSink:
    """AuditSink and AuditReader over audit_events."""

    def __init__(self, audit_login_engine: Engine, app_engine: Engine) -> None:
        # app_engine must be the engine the state-changing repositories use: an audit event is
        # written in the same transaction only when that engine has one open.
        self._audit_login = audit_login_engine
        self._app = app_engine

    def record(
        self,
        ctx: TenantContext,
        *,
        event_type: str,
        outcome: str,
        target: str | None = None,
        detail: Mapping[str, object] | None = None,
    ) -> AuditEvent:
        """Append one event; detail is redacted before it leaves the process (AC05)."""
        checked = require_context(ctx)
        params = {
            "tenant_id": checked.tenant_id,
            "event_type": event_type,
            "correlation_id": checked.correlation_id,
            "actor": str(checked.agent_id),
            "target": target,
            "outcome": outcome,
            "detail": json.dumps(prepare_detail(detail), ensure_ascii=False),
        }
        shared = active_connection(self._app)
        if shared is not None:
            # Same transaction as the state change: commits or rolls back with it (invariant 6).
            row = shared.execute(
                text(
                    """
                    SELECT tenant_id, chain_pos, event_id, occurred_at, event_type,
                        correlation_id, actor, target, outcome, detail, prev_hash, hash
                    FROM append_audit_event(:event_type, :correlation_id,
                        :actor, :target, :outcome, CAST(:detail AS jsonb))
                    WHERE tenant_id = :tenant_id
                    """
                ),
                params,
            ).one()
            return to_audit_event(_record(row))
        with self._audit_login.begin() as conn:
            row = conn.execute(
                text(
                    """
                    INSERT INTO audit_events (tenant_id, event_type, correlation_id, actor,
                        target, outcome, detail)
                    VALUES (:tenant_id, :event_type, :correlation_id, :actor, :target, :outcome,
                        CAST(:detail AS jsonb))
                    RETURNING tenant_id, chain_pos, event_id, occurred_at, event_type,
                        correlation_id, actor, target, outcome, detail, prev_hash, hash
                    """
                ),
                params,
            ).one()
        return to_audit_event(_record(row))

    def list_by_correlation(self, ctx: TenantContext, correlation_id: str) -> Sequence[AuditEvent]:
        """Every event of ctx's tenant with this correlation ID, in chain order."""
        tenant = require_context(ctx).tenant_id
        with connect(self._app, write=False) as conn:
            rows = conn.execute(
                text(
                    """
                    SELECT tenant_id, chain_pos, event_id, occurred_at, event_type,
                        correlation_id, actor, target, outcome, detail, prev_hash, hash
                    FROM audit_events
                    WHERE tenant_id = :tenant_id AND correlation_id = :correlation_id
                    ORDER BY chain_pos
                    """
                ),
                {"tenant_id": tenant, "correlation_id": correlation_id},
            ).all()
        return [to_audit_event(_record(r)) for r in rows]

    def list_events(self, ctx: TenantContext, query: AuditQuery) -> Sequence[AuditEvent]:
        """Filtered page of ctx's tenant chain, after query.after_pos."""
        tenant = require_context(ctx).tenant_id
        with connect(self._app, write=False) as conn:
            rows = conn.execute(
                text(
                    """
                    SELECT tenant_id, chain_pos, event_id, occurred_at, event_type,
                        correlation_id, actor, target, outcome, detail, prev_hash, hash
                    FROM audit_events
                    WHERE tenant_id = :tenant_id AND chain_pos > :after_pos
                      AND (CAST(:correlation_id AS text) IS NULL
                           OR correlation_id = :correlation_id)
                      AND (CAST(:target AS text) IS NULL OR target = :target)
                      AND (CAST(:since AS timestamptz) IS NULL OR occurred_at >= :since)
                    ORDER BY chain_pos
                    LIMIT :limit
                    """
                ),
                {
                    "tenant_id": tenant,
                    "after_pos": query.after_pos,
                    "correlation_id": query.correlation_id,
                    "target": query.target,
                    "since": query.since,
                    "limit": query.limit,
                },
            ).all()
        return [to_audit_event(_record(r)) for r in rows]


def read_chain(engine: Engine, tenant_id: UUID) -> list[ChainRecord]:
    """The full stored chain of one tenant in chain order, for verify_chain()."""
    with engine.connect() as conn:
        rows = conn.execute(
            text(
                """
                SELECT tenant_id, chain_pos, event_id, occurred_at, event_type,
                    correlation_id, actor, target, outcome, detail, prev_hash, hash
                FROM audit_events
                WHERE tenant_id = :tenant_id
                ORDER BY chain_pos
                """
            ),
            {"tenant_id": tenant_id},
        ).all()
    return [_record(r) for r in rows]
