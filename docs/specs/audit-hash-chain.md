# Audit event service with hash chain

A tamper-evident, per-tenant audit trail of every security-relevant state change.

## Source

S1-06 in the Sprint 1 plan (Winter 26-27, shared 2026-12-15). Backlog B-15. Depends on S1-04
(audit table and triggers) and S1-05 (tenant context). As-built spec.

## Requirements

**Recording** (S1-06.1)
- AC1: A state-changing operation that completes or is rejected records an audit event.
- AC2: The event carries a correlation ID.
- AC3: The event identifies the actor, target and outcome.

**Chain** (S1-06.2)
- AC4: Each new event contains its own cryptographic hash and the previous event's hash.
- AC5: The resulting chain can be verified.

**Tamper detection** (S1-06.3)
- AC6: The verification tool reports a modified, removed or reordered event as an integrity violation and the chain as invalid.

**Concurrency** (S1-06.4)
- AC7: Concurrent writes for one tenant are all recorded and the chain stays consistent.

**Redaction** (S1-06.5)
- AC8: Credentials, secrets and raw request data are excluded or redacted, and the record holds only permitted details.

## Decisions

| Decision | Why |
|----------|-----|
| Hashes, chain position and previous hash are assigned in the database by trigger under a per-tenant advisory lock | ADR-0003 decision 3: the API cannot forge a hash, and concurrent writers serialize (AC7). |
| State change and its event commit in one transaction through `append_audit_event()` | ADR-0003, ADR-0004: no state change without its event (invariant 6); allowlisted event types only on this path. The audit login's direct INSERT (`audit/postgres.py`) is not allowlisted; see the review report. |
| Correlation ID is always server-generated | ADR-0003 (review CR-007): a client-sent ID is echoed as an untrusted trace field, never audited. |
| Detail is redacted, then normalized before hashing | Python and PostgreSQL hash identical bytes, so `audit/chain.py` can verify offline. |

## Design

### Reused

| Element | Location | Role |
|---------|----------|------|
| Chain model and verifier | `audit/chain.py` | Canonical form, `verify_chain()`, segment verification with an anchor |
| Service layer | `audit/service.py` | `prepare_detail()` (redaction and normalization), `AuditQuery` |
| PostgreSQL sink | `audit/postgres.py` | Appends inside the business transaction or through the audit login; reads by correlation and filters |
| Redaction | `core/redaction.py` | Key- and value-based secret redaction |
| CLI | `scripts/verify_audit_chain.py` | Reports VALID or the first violation for a tenant |

### New

Nothing; as-built.

### Constraints

- Removing events from the end of a chain cannot be detected from the rows alone; the audit-tail checkpoint is pending ratification (ADR-0003, `GETTING_STARTED.md` section 4).

## Security

- Invariants touched: 3 (tenant on every event), 5 (no secrets in audit), 6 (every state change audited, append-only).
- Security-critical path: yes (audit sink, hash chain, redaction).
- Threat model / ADR: ADR-0003, ADR-0004.
- Negative tests: `tests/test_audit_chain.py::test_modified_event_is_detected`, `test_removed_event_is_detected`, `test_reordered_events_are_detected`, `test_rehashing_a_modified_event_still_breaks_the_next_link`, `test_event_from_another_tenant_is_detected` (TEST-17); `test_concurrent_writers_produce_one_consistent_chain` and `tests/integration/test_postgres.py::test_concurrent_audit_writes_keep_one_chain` (TEST-14); `test_secrets_and_raw_request_data_are_redacted_before_hashing`; `tests/integration/test_postgres.py::test_tampering_by_a_privileged_user_is_detected`, `test_verification_and_its_audit_event_commit_together`.

## Tasks

- [x] **T1 - Audit events for state changes and rejections**
  - Do: Record an event with server correlation ID, actor, target and outcome for each create, cancel, authorization decision, webhook outcome and directory lookup.
  - Touches: `audit/`, `core/verifications.py`, `core/authorizations.py`, `integrations/ingestion.py`, `api/routes.py`
  - Verify: `tests/test_api.py::test_vertical_slice_ticket_to_blocked_authorization`, `test_ticket_employee_mismatch_is_409_and_audited`; `tests/test_webhook_ingestion.py::test_invalid_signature_is_rejected_without_ticket_and_audited`
  - Covers: AC1, AC2, AC3
- [x] **T2 - Database hash chain and verifier**
  - Do: Assign hashes by trigger, reproduce the canonical form in Python and verify chains with the CLI.
  - Touches: `database/migrations/`, `audit/chain.py`, `scripts/verify_audit_chain.py`
  - Verify: `tests/test_audit_chain.py`; `tests/integration/test_postgres.py::test_database_hashes_verify_in_python`, `test_verification_cli_reports_valid_chain` (the CLI's INVALID path and an empty chain, which reports VALID, are untested)
  - Covers: AC4, AC5, AC6
- [x] **T3 - Concurrent writers**
  - Do: Serialize appends per tenant with an advisory lock inside the trigger.
  - Touches: `database/migrations/versions/0001_initial.sql`
  - Verify: `tests/integration/test_postgres.py::test_concurrent_audit_writes_keep_one_chain`
  - Covers: AC7
- [x] **T4 - Redact before hashing**
  - Do: Redact secrets and raw request data in `prepare_detail()` before the event leaves the process.
  - Touches: `audit/service.py`, `core/redaction.py`
  - Verify: `tests/test_audit_chain.py::test_secrets_and_raw_request_data_are_redacted_before_hashing`; `tests/test_core_units.py -k redact`
  - Covers: AC8

## Out of scope

- The audit-tail checkpoint (detects truncation at the end of a chain); pending ratification.

## Open questions

- Ratify or reject the audit-tail checkpoint.
