# Verification and authorization skeleton

Verification sessions that bind a ticket, an employee identity and an operation to a controlled lifecycle.

## Source

S1-11 in the Sprint 1 plan (Winter 26-27, shared 2026-12-15). Backlog B-01, B-02, B-06. Depends
on S1-05, S1-06, S1-07 and S1-10. As-built spec.

**The criteria table for S1-11 did not survive text extraction from the plan document.** The
requirements below are only what the code cites (`S1-11 AC04`, `AC05`, `AC06`) plus the
behavior ADR-0001's Sprint 1 slice describes. They are labeled as reconstructed and must be
replaced with the plan's wording (Open questions).

## Requirements

**Reconstructed; not confirmed against the plan**
- AC1 (ADR-0001 slice): Creating a session binds tenant, ticket, resolved identity, operation and requesting agent, and the session expires. (As built, the requesting agent is stored but not enforced: any agent in the tenant can cancel or authorize the session; see the review report.)
- AC2 (ADR-0001 slice): A new session reports authorization blocked. The code returns status `created`; ADR-0001's slice says `pending` (Open questions).
- AC3 (ADR-0001 slice): Status changes follow an allowed transition table enforced by the database; a session cannot become verified without evidence.
- AC4 (cited in `core/verifications.py`): A mismatch between the ticket's claimed employee or operation and the agent's request returns 409 and needs explicit confirmation; it is audited.
- AC5 (cited in `core/verifications.py`): An open session past its expiry reports expired and cannot be cancelled.
- AC6 (cited in `tests/test_api.py`): A cancelled session cannot be cancelled again.

## Decisions

| Decision | Why |
|----------|-----|
| Ticket claims are stored verbatim and never override the agent's request | ADR-0003 decision 6; a claim is not identity. |
| Expiry is computed on read (`effective_status`) only; nothing persists `expired` in Sprint 1 | A session cannot be used after expiry even though its row still says `created`; the trigger checks `expires_at` before `verified`. |
| Transition rules enforced by a database trigger | The API role cannot skip states even with a bug in Python. |
| Session TTL 15 minutes | `DEFAULT_SESSION_TTL`. |

## Design

### Reused

| Element | Location | Role |
|---------|----------|------|
| Service | `core/verifications.py` | Create, read, cancel; mismatch and expiry rules |
| Repository | `database/repositories.py::PostgresVerificationRepository` | Maps the trigger's `P0001` to `InvalidTransition` |
| Routes | `api/routes.py` | `createVerification`, `getVerification`, `cancelVerification` (challenge and assertion return 501) |

### New

Nothing; as-built.

### Constraints

- Passkey challenge and assertion are not built (Sprint 2), so no session reaches verified.

## Security

- Invariants touched: 1 (no path to verified without passkey evidence), 2, 4, 6.
- Security-critical path: yes (verification state machine).
- Threat model / ADR: ADR-0001, ADR-0003, ADR-0004.
- Negative tests: `tests/test_api.py::test_ticket_employee_mismatch_is_409_and_audited`, `test_ticket_operation_mismatch_is_409`, `test_cancelled_session_cannot_be_cancelled_again`, `test_expired_session_reports_expired_and_cannot_be_cancelled`, `test_other_tenant_verification_is_404_like_unknown`; `tests/integration/test_postgres.py::test_verification_cannot_jump_to_verified_without_evidence`, `test_verification_lifecycle_and_trigger_enforced_transitions`.

## Tasks

- [x] **T1 - Create and read sessions**
  - Do: Create a session bound to ticket, identity, operation and agent with an expiry; return status `created` and authorization blocked.
  - Touches: `core/verifications.py`, `api/routes.py`, `database/repositories.py`
  - Verify: `tests/test_api.py::test_vertical_slice_ticket_to_blocked_authorization`; `tests/integration/test_postgres.py::test_vertical_slice_over_postgres`
  - Covers: AC1, AC2
- [x] **T2 - Enforced transitions**
  - Do: Database trigger rejects disallowed transitions, including any move to verified without evidence.
  - Touches: `database/migrations/versions/0001_initial.sql`, `database/repositories.py`
  - Verify: `tests/integration/test_postgres.py::test_verification_lifecycle_and_trigger_enforced_transitions`, `test_verification_cannot_jump_to_verified_without_evidence`
  - Covers: AC3
- [x] **T3 - Mismatch, expiry and cancel rules**
  - Do: 409 on ticket mismatch, expired on read after expiry, no cancel of a closed session; audit each.
  - Touches: `core/verifications.py`
  - Verify: `pytest -q tests/test_api.py -k "mismatch or cancel or expired"`
  - Covers: AC4, AC5, AC6

## Out of scope

- Passkey challenge and assertion (Sprint 2).

## Open questions

- ADR-0001's Sprint 1 slice expects `status=pending` for a new session; the code and tests use `created`. Update the ADR or the code.
- Paste the S1-11 criteria from the plan so this spec can be checked against them. Until then its "met" status is unknown.
