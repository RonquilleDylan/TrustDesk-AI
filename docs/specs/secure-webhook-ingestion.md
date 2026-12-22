# Secure webhook ingestion

Authenticated, validated and idempotent intake of ticketing events, so unauthorized systems cannot create support requests.

## Source

S1-08 in the Sprint 1 plan (Winter 26-27, shared 2026-12-15). Backlog B-08, B-09. Depends on
S1-05 (tenant-scoped repositories), S1-06 (audit) and the mock adapter's `normalize()` (S1-09).
As-built spec.

## Requirements

**Accepted** (S1-08.1)
- AC1: A webhook with a valid HMAC-SHA256 signature and a timestamp inside the freshness window is accepted.
- AC2: The ticket is created.
- AC3: An audit event is recorded.

**Rejected** (S1-08.2, S1-08.3, S1-08.5)
- AC4: An invalid signature is rejected, creates no ticket, and the rejection is audited.
- AC5: A missing or stale timestamp is rejected, creates no ticket, and the rejection is recorded.
- AC6: Malformed request data is rejected, creates no ticket, and the rejection is audited.

**Duplicates** (S1-08.4)
- AC7: A repeat of an already processed `external_event_id` returns the original receipt and creates no duplicate ticket.

**Failures** (S1-08.6)
- AC8: An internal processing error stores the event as a dead-letter record with its failure reason.

**Secrets** (S1-08.7)
- AC9: The signing secret is read through the configured secret provider.
- AC10: Signatures are compared in constant time.
- AC11: The secret is never written to logs.

## Decisions

| Decision | Why |
|----------|-----|
| An opaque credential ID resolves tenant, vendor, adapter and `secret_ref` before the request is trusted | ADR-0003 decision 5: the request body never selects the tenant or secret. |
| Rejections before the signature is verified are audited at most once per credential and reason per minute, always logged | ADR-0004 decision 3 (FR-02): stops audit flooding; fails toward auditing if Redis is down. |
| Event processing is claimed with a compare-and-set in the same transaction as the ticket and its audit events; a replay with a different body is 409 | ADR-0004 decision 6 (FR-05). |
| Stale or future timestamps both rejected | Bounds replay of captured requests. |

## Design

### Reused

| Element | Location | Role |
|---------|----------|------|
| Signature check | `integrations/webhook.py` | Canonical message, `sign()`, `hmac.compare_digest`, freshness window |
| Ingestion | `integrations/ingestion.py` | Resolve credential, verify, normalize, store once, claim, upsert ticket, audit, dead-letter |
| Credential resolver and inbound store | `database/repositories.py` | `PostgresWebhookCredentialResolver`, `PostgresInboundEventRepository` |
| Secret provider | `core/secret_file.py` | File-backed `SecretProvider` by `secret_ref` |
| Demo sender | `scripts/send_signed_event.py` | Signs and sends an event to the local stack |

### New

Nothing; as-built.

### Constraints

- The development webhook secret is a file under the git-ignored `secrets/` directory.

## Security

- Invariants touched: 2 (missing or unverifiable input is rejected), 3 (tenant from the credential binding), 5 (secret by `secret_ref` only), 6 (every outcome audited).
- Security-critical path: yes (webhook ingestion, adapters, secret provider).
- Threat model / ADR: ADR-0003, ADR-0004.
- Negative tests: all in `tests/test_webhook_ingestion.py`: `test_invalid_signature_is_rejected_without_ticket_and_audited`, `test_signature_from_another_tenants_secret_is_rejected`, `test_body_changed_after_signing_is_rejected`, `test_stale_or_future_timestamp_is_rejected`, `test_missing_or_malformed_timestamp_is_rejected`, `test_malformed_event_is_rejected_without_ticket_and_audited`, `test_replay_with_a_different_body_is_409_audited_and_changes_nothing`, `test_secret_never_appears_in_logs_audit_or_response`, `test_missing_signing_secret_fails_closed`, `test_delivery_that_loses_the_claim_does_not_process_again`.

## Tasks

- [x] **T1 - Accept a signed, fresh event**
  - Do: Resolve the credential, verify HMAC-SHA256 and freshness, normalize, upsert the ticket and audit it.
  - Touches: `integrations/`, `api/routes.py`
  - Verify: `tests/test_webhook_ingestion.py::test_valid_signed_event_creates_ticket_receipt_and_audit`, `test_timestamp_at_the_window_edge_is_accepted`
  - Covers: AC1, AC2, AC3
- [x] **T2 - Reject and audit bad requests**
  - Do: Reject bad signatures, stale or missing timestamps and malformed data without a ticket, auditing each.
  - Touches: `integrations/webhook.py`, `integrations/ingestion.py`
  - Verify: `pytest -q tests/test_webhook_ingestion.py -k "rejected or stale or missing or malformed"`
  - Covers: AC4, AC5, AC6
- [x] **T3 - Idempotent receipts**
  - Do: Store each `(tenant, integration, external_event_id)` once; a repeat returns the first receipt.
  - Touches: `database/repositories.py`, `integrations/ingestion.py`
  - Verify: `test_duplicate_event_returns_original_receipt_without_duplicate_ticket`, `test_same_external_event_id_in_two_tenants_is_not_a_duplicate`
  - Covers: AC7
- [x] **T4 - Dead-letter on processing failure**
  - Do: Mark the event `dead_letter` with a safe reason when processing fails; a retry can still process it.
  - Touches: `integrations/ingestion.py`, `database/repositories.py`
  - Verify: `test_processing_failure_is_dead_lettered_with_reason`, `test_retry_of_dead_lettered_event_processes_it`
  - Covers: AC8
- [x] **T5 - Secret handling**
  - Do: Read the secret through `SecretProvider` by `secret_ref`, compare in constant time, never log it.
  - Touches: `integrations/webhook.py`, `core/secret_file.py`
  - Verify: `test_secret_is_read_through_secret_provider_by_ref`, `test_signature_comparison_is_constant_time`, `test_secret_never_appears_in_logs_audit_or_response`
  - Covers: AC9, AC10, AC11

## Out of scope

- Real vendor adapters (Sprint 2).

## Open questions

None.
