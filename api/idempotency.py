"""Idempotency-Key handling for create endpoints (S1-07 AC04, AC05).

Keys are scoped by tenant (core.keys.tenant_key) and operation, so two tenants or two endpoints
never share a key. The first request reserves the key atomically (SET NX); a repeat with the
same request fingerprint replays the stored response, a different fingerprint is a 409, and a
repeat while the first is still running is also a 409. A failed first attempt releases the key.
"""

from __future__ import annotations

import enum
import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass

from core.errors import IdempotencyConflict
from core.keys import KeyValueStore, tenant_key
from core.tenancy import TenantContext

DEFAULT_TTL_SECONDS = 24 * 3600
PENDING_TTL_SECONDS = 60


class Outcome(enum.Enum):
    NEW = "new"
    REPLAY = "replay"


@dataclass(frozen=True, slots=True)
class StoredResponse:
    status_code: int
    body: Mapping[str, object]


@dataclass(frozen=True, slots=True)
class Reservation:
    outcome: Outcome
    key: str
    fingerprint: str
    response: StoredResponse | None = None


def fingerprint(body: Mapping[str, object]) -> str:
    """Stable hash of the parsed request body."""
    canonical = json.dumps(body, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class IdempotencyStore:
    """Reserve, complete and release idempotency keys in a KeyValueStore (Redis in compose)."""

    def __init__(self, store: KeyValueStore, ttl_seconds: int = DEFAULT_TTL_SECONDS) -> None:
        self._store = store
        self._ttl = ttl_seconds

    def reserve(
        self, ctx: TenantContext, operation: str, idempotency_key: str, request_fingerprint: str
    ) -> Reservation:
        """NEW (caller must complete or release) or REPLAY. Raises IdempotencyConflict."""
        key_hash = hashlib.sha256(idempotency_key.encode("utf-8")).hexdigest()
        # Scoped to the agent too: another agent's key never replays someone else's response.
        key = tenant_key(ctx, "idempotency", f"{operation}.{ctx.agent_id}.{key_hash}")
        pending = json.dumps({"state": "pending", "fingerprint": request_fingerprint}).encode()
        if self._store.set(key, pending, ex=PENDING_TTL_SECONDS, nx=True):
            return Reservation(Outcome.NEW, key, request_fingerprint)
        raw = self._store.get(key)
        if raw is None:
            # Expired between SET NX and GET: treat as in flight rather than run twice.
            raise IdempotencyConflict("a request with this Idempotency-Key is in progress")
        stored = json.loads(raw)
        if stored.get("fingerprint") != request_fingerprint:
            raise IdempotencyConflict("Idempotency-Key was already used with a different request")
        if stored.get("state") != "done":
            raise IdempotencyConflict("a request with this Idempotency-Key is in progress")
        response = StoredResponse(int(stored["status_code"]), stored["body"])
        return Reservation(Outcome.REPLAY, key, request_fingerprint, response)

    def complete(self, reservation: Reservation, response: StoredResponse) -> None:
        """Store the response for replay."""
        value = {
            "state": "done",
            "fingerprint": reservation.fingerprint,
            "status_code": response.status_code,
            "body": dict(response.body),
        }
        self._store.set(reservation.key, json.dumps(value).encode(), ex=self._ttl)

    def release(self, reservation: Reservation) -> None:
        """Forget a NEW reservation whose request failed, so the client may retry."""
        self._store.delete(reservation.key)
