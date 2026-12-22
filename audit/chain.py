"""Audit hash chain: canonical form, hashing and verification (S1-06 AC02, AC03).

The canonical form reproduces audit_events_set_hash() in migration 0001 byte for byte:

    hash = SHA-256( prev_hash_bytes || UTF-8( jsonb_build_array(
        tenant_id, chain_pos, event_id, occurred_at_epoch_microseconds, event_type,
        correlation_id, actor, target, outcome, detail, hex(prev_hash) )::text ) )

PostgreSQL renders jsonb text with ", " and ": " separators, keys ordered by byte length and then
bytewise, non-ASCII characters verbatim and control characters escaped the way json.dumps does.
Detail values are normalized first (normalize_detail) so floats, which jsonb would re-render
differently, never reach the hash.
"""

from __future__ import annotations

import enum
import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
_MICROSECOND = timedelta(microseconds=1)
_MAX_DEPTH = 8


@dataclass(frozen=True, slots=True)
class ChainRecord:
    """The hashed fields of one audit event, as stored."""

    tenant_id: UUID
    chain_pos: int
    event_id: UUID
    occurred_at: datetime
    event_type: str
    correlation_id: str
    actor: str | None
    target: str | None
    outcome: str | None
    detail: Mapping[str, object]
    prev_hash: bytes | None
    hash: bytes


@dataclass(frozen=True, slots=True)
class ChainVerification:
    """Outcome of verify_chain. first_bad_pos is the chain position where integrity first fails."""

    valid: bool
    checked: int
    first_bad_pos: int | None = None
    reason: str | None = None


def normalize_detail(value: object, _depth: int = 0) -> object:
    """Convert detail to JSON types that hash identically in Python and PostgreSQL.

    Strings, ints, bools and None pass through (NUL characters, which jsonb rejects, are removed).
    Floats, UUIDs, datetimes and enums become strings. Mappings and sequences are copied.
    Raises ValueError for nesting deeper than 8 levels.
    """
    if _depth > _MAX_DEPTH:
        raise ValueError("audit detail is nested too deeply")
    if value is None or isinstance(value, bool | int):
        return value
    if isinstance(value, str):
        return value.replace("\x00", "")
    if isinstance(value, enum.Enum):
        return normalize_detail(value.value, _depth)
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, float | UUID):
        return str(value)
    if isinstance(value, Mapping):
        return {
            str(k).replace("\x00", ""): normalize_detail(v, _depth + 1) for k, v in value.items()
        }
    if isinstance(value, list | tuple):
        return [normalize_detail(v, _depth + 1) for v in value]
    return str(value).replace("\x00", "")


def _jsonb_order(value: object) -> object:
    if isinstance(value, Mapping):
        keys = sorted(value, key=lambda k: (len(k.encode("utf-8")), k.encode("utf-8")))
        return {k: _jsonb_order(value[k]) for k in keys}
    if isinstance(value, list):
        return [_jsonb_order(v) for v in value]
    return value


def epoch_microseconds(moment: datetime) -> int:
    """Integer microseconds since the Unix epoch, as the trigger computes it."""
    if moment.tzinfo is None:
        raise ValueError("audit timestamps must be timezone-aware")
    return (moment - _EPOCH) // _MICROSECOND


def canonical_bytes(record: ChainRecord) -> bytes:
    """The exact byte string the database hashes (after prev_hash)."""
    payload = [
        str(record.tenant_id),
        record.chain_pos,
        str(record.event_id),
        epoch_microseconds(record.occurred_at),
        record.event_type,
        record.correlation_id,
        record.actor,
        record.target,
        record.outcome,
        _jsonb_order(dict(record.detail)),
        record.prev_hash.hex() if record.prev_hash is not None else None,
    ]
    text = json.dumps(payload, ensure_ascii=False, separators=(", ", ": "))
    return text.encode("utf-8")


def compute_hash(record: ChainRecord) -> bytes:
    """SHA-256 over prev_hash bytes followed by the canonical form."""
    digest = hashlib.sha256()
    digest.update(record.prev_hash or b"")
    digest.update(canonical_bytes(record))
    return digest.digest()


def verify_chain(
    records: Sequence[ChainRecord],
    *,
    expected_start_pos: int = 1,
    expected_prev_hash: bytes | None = None,
) -> ChainVerification:
    """Verify one tenant's chain in the order given (S1-06 AC03).

    Detects a modified event (hash mismatch), a removed event (position gap or broken link), a
    reordered event (position out of sequence) and events from another tenant. By default the
    chain must start at position 1; pass expected_start_pos and expected_prev_hash to verify a
    later segment. Removing events from the END of a chain cannot be detected from the rows alone;
    compare the head against a separately stored checkpoint for that.
    """
    tenant: UUID | None = None
    prev = expected_prev_hash
    for index, record in enumerate(records):
        expected_pos = expected_start_pos + index
        if tenant is None:
            tenant = record.tenant_id
        elif record.tenant_id != tenant:
            return _bad(index, record.chain_pos, "event belongs to another tenant")
        if record.chain_pos != expected_pos:
            return _bad(
                index,
                record.chain_pos,
                f"expected chain position {expected_pos}, found {record.chain_pos} "
                "(event removed or reordered)",
            )
        if record.prev_hash != prev:
            return _bad(index, record.chain_pos, "previous-hash link is broken")
        if compute_hash(record) != record.hash:
            return _bad(index, record.chain_pos, "event content does not match its hash")
        prev = record.hash
    return ChainVerification(valid=True, checked=len(records))


def _bad(checked: int, pos: int, reason: str) -> ChainVerification:
    return ChainVerification(valid=False, checked=checked, first_bad_pos=pos, reason=reason)
