"""S1-06: hash-chained audit events, tamper detection, concurrency and redaction."""

from __future__ import annotations

import dataclasses
import threading
from datetime import UTC, datetime
from uuid import uuid4

import pytest

from audit.chain import (
    ChainRecord,
    canonical_bytes,
    compute_hash,
    epoch_microseconds,
    normalize_detail,
    verify_chain,
)
from audit.service import AuditQuery, InMemoryHashChainAuditSink
from core.interfaces import AuditSink
from core.redaction import REDACTED
from tests.contracts.audit_sink import AuditSinkContract
from tests.factories import make_ctx
from tests.fakes import FixedClock


class TestHashChainSinkContract(AuditSinkContract):
    """The hash-chained sink honors the frozen AuditSink contract (AC01, AC05)."""

    def make(self) -> AuditSink:
        return InMemoryHashChainAuditSink(FixedClock())


def _sink_with_events(count: int = 5) -> tuple[InMemoryHashChainAuditSink, list[ChainRecord]]:
    sink = InMemoryHashChainAuditSink(FixedClock())
    ctx = make_ctx(correlation_id="corr-chain")
    for n in range(count):
        sink.record(ctx, event_type=f"event.{n}", outcome="success", target=f"t-{n}")
    return sink, list(sink.chain(ctx))


def test_each_event_hashes_and_links_to_the_previous_one() -> None:
    _, chain = _sink_with_events()
    assert chain[0].prev_hash is None
    for previous, current in zip(chain, chain[1:], strict=False):
        assert current.prev_hash == previous.hash
        assert current.hash == compute_hash(current)
    assert verify_chain(chain).valid


def test_returned_event_exposes_hash_fields() -> None:
    sink = InMemoryHashChainAuditSink(FixedClock())
    ctx = make_ctx()
    first = sink.record(ctx, event_type="a", outcome="success")
    second = sink.record(ctx, event_type="b", outcome="success")
    assert first.chain_pos == 1 and second.chain_pos == 2
    assert second.prev_hash == first.hash
    assert first.hash is not None and len(first.hash) == 64


@pytest.mark.parametrize(
    "field,value",
    [
        ("outcome", "failure"),
        ("actor", "someone-else"),
        ("target", "t-other"),
        ("event_type", "event.forged"),
        ("detail", {"injected": True}),
        ("correlation_id", "corr-other"),
    ],
)
def test_modified_event_is_detected(field: str, value: object) -> None:
    _, chain = _sink_with_events()
    chain[2] = dataclasses.replace(chain[2], **{field: value})  # type: ignore[arg-type]
    result = verify_chain(chain)
    assert not result.valid
    assert result.first_bad_pos == 3
    assert result.reason is not None and "hash" in result.reason


def test_removed_event_is_detected() -> None:
    _, chain = _sink_with_events()
    del chain[1]
    result = verify_chain(chain)
    assert not result.valid and result.first_bad_pos == 3


def test_reordered_events_are_detected() -> None:
    _, chain = _sink_with_events()
    chain[1], chain[2] = chain[2], chain[1]
    result = verify_chain(chain)
    assert not result.valid and result.first_bad_pos == 3


def test_rehashing_a_modified_event_still_breaks_the_next_link() -> None:
    _, chain = _sink_with_events()
    forged = dataclasses.replace(chain[1], outcome="failure")
    chain[1] = dataclasses.replace(forged, hash=compute_hash(forged))
    result = verify_chain(chain)
    assert not result.valid and result.first_bad_pos == 3
    assert result.reason == "previous-hash link is broken"


def test_event_from_another_tenant_is_detected() -> None:
    _, chain = _sink_with_events()
    _, other = _sink_with_events()
    result = verify_chain([*chain[:2], other[2]])
    assert not result.valid and result.reason == "event belongs to another tenant"


def test_segment_verification_with_anchor() -> None:
    _, chain = _sink_with_events()
    assert verify_chain(chain[2:], expected_start_pos=3, expected_prev_hash=chain[1].hash).valid
    assert not verify_chain(chain[2:], expected_start_pos=3, expected_prev_hash=None).valid


def test_concurrent_writers_produce_one_consistent_chain() -> None:
    """AC04: many threads, one tenant; every event recorded, chain still verifies."""
    sink = InMemoryHashChainAuditSink()
    ctx = make_ctx(correlation_id="corr-concurrent")
    errors: list[BaseException] = []

    def write(worker: int) -> None:
        try:
            for n in range(25):
                sink.record(ctx, event_type=f"w{worker}.{n}", outcome="success")
        except BaseException as exc:  # pragma: no cover - surfaced by the assert below
            errors.append(exc)

    threads = [threading.Thread(target=write, args=(w,)) for w in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert errors == []
    chain = sink.chain(ctx)
    assert len(chain) == 200
    assert [r.chain_pos for r in chain] == list(range(1, 201))
    assert verify_chain(chain).valid


def test_tenants_have_independent_chains() -> None:
    sink = InMemoryHashChainAuditSink(FixedClock())
    a, b = make_ctx(), make_ctx()
    sink.record(a, event_type="x", outcome="success")
    sink.record(b, event_type="x", outcome="success")
    assert [r.chain_pos for r in sink.chain(a)] == [1]
    assert [r.chain_pos for r in sink.chain(b)] == [1]
    assert sink.list_events(b, AuditQuery()) != sink.list_events(a, AuditQuery())


def test_secrets_and_raw_request_data_are_redacted_before_hashing() -> None:
    """AC05: credentials never reach the stored (and hashed) record."""
    sink = InMemoryHashChainAuditSink(FixedClock())
    ctx = make_ctx()
    sink.record(
        ctx,
        event_type="webhook.rejected",
        outcome="rejected",
        detail={
            "signature_secret": "s3cr3t-value",
            "headers": {"Authorization": "Bearer eyJhbGciOiJIUzI1NiJ9.e30.abc"},
            "note": "connect postgresql://user:hunter2@db/trustdesk",
            "reason": "invalid_signature",
        },
    )
    (record,) = sink.chain(ctx)
    text = canonical_bytes(record).decode()
    assert "s3cr3t-value" not in text and "hunter2" not in text and "eyJhbGci" not in text
    assert record.detail["signature_secret"] == REDACTED
    assert record.detail["reason"] == "invalid_signature"
    assert verify_chain([record]).valid


def test_detail_normalization_matches_postgres_types() -> None:
    moment = datetime(2026, 12, 14, 12, 0, tzinfo=UTC)
    ident = uuid4()
    assert normalize_detail({"f": 1.5, "u": ident, "d": moment, "n": "a\x00b", "l": (1, True)}) == {
        "f": "1.5",
        "u": str(ident),
        "d": moment.isoformat(),
        "n": "ab",
        "l": [1, True],
    }
    with pytest.raises(ValueError):
        nested: dict[str, object] = {}
        cursor = nested
        for _ in range(10):
            cursor["x"] = {}
            cursor = cursor["x"]  # type: ignore[assignment]
        normalize_detail(nested)


def test_canonical_form_orders_keys_like_jsonb() -> None:
    record = ChainRecord(
        tenant_id=uuid4(),
        chain_pos=1,
        event_id=uuid4(),
        occurred_at=datetime(2026, 12, 14, 12, 0, tzinfo=UTC),
        event_type="x",
        correlation_id="c",
        actor=None,
        target=None,
        outcome="success",
        detail={"bb": 1, "a": 2, "ccc": {"z": 1, "y": 2}},
        prev_hash=None,
        hash=b"",
    )
    assert b'{"a": 2, "bb": 1, "ccc": {"y": 2, "z": 1}}' in canonical_bytes(record)


def test_epoch_microseconds_requires_timezone() -> None:
    assert epoch_microseconds(datetime(1970, 1, 1, 0, 0, 1, 5, tzinfo=UTC)) == 1_000_005
    with pytest.raises(ValueError):
        epoch_microseconds(datetime(2026, 1, 1))  # noqa: DTZ001
