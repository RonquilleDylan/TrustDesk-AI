# Deny-by-default authorization engine

A deterministic policy engine that blocks every sensitive operation unless valid verification evidence exists.

## Source

S1-12 in the Sprint 1 plan (Winter 26-27, shared 2026-12-15). Backlog B-05, B-06, B-07, B-13.
Depends on S1-11 (sessions). As-built spec.

## Requirements

**Blocking** (S1-12.1, S1-12.2)
- AC1: A request for a sensitive operation whose session has no valid identity evidence is blocked, and the reason is recorded.
- AC2: While real authentication and gateway execution are not implemented, no evaluation returns granted and no grant is issued.

**Policy version** (S1-12.3)
- AC3: Each decision references the evaluated policy version, whose content is kept in `policy_versions`.

**Detector states** (S1-12.4, S1-12.5)
- AC4: An unavailable deepfake detector is represented explicitly and not treated as a clean result.
- AC5: An uncertain media result is treated as non-clean, and mandatory identity verification still applies.

**Untrusted input** (S1-12.6)
- AC6: Client-submitted risk scores, tenant identifiers or verification evidence cannot produce a grant.

**Seam** (S1-12.7)
- AC7: Other components evaluate policy through the `PolicyEngine` interface, not the implementation.

## Decisions

| Decision | Why |
|----------|-----|
| Policy input is built only from server-side state; detector states are `unavailable` and evidence is invalid in Sprint 1 | AC6 by construction: the request carries only `verification_id` and `operation_id`. |
| The authorization service converts any GRANTED decision to BLOCKED | ADR-0003: a faulty or swapped engine still cannot grant in Sprint 1 (AC2). |
| Every applicable reason is listed, plus "grants are disabled in Sprint 1" | Reasons are audited, so investigators see all causes, not the first. |
| Policy version 1 is a constant in code and a seeded `policy_versions` row | The engine does not read rule content from the table yet. |

## Design

### Reused

| Element | Location | Role |
|---------|----------|------|
| Engine | `core/policy.py::Sprint1PolicyEngine` | Always BLOCKED, with reasons |
| Service | `core/authorizations.py` | Builds `PolicyInput`, guards against GRANTED, audits `authorization.decided` with reasons and version |
| Route | `api/routes.py::request_authorization` | Idempotent; returns decision, reasons, `policy_version` |
| Policy table | `policy_versions` (`0001_initial.sql`), `database/seed/seed.sql` | Version 1 content `{"mode": "deny_by_default", "sprint": 1}` |
| Exhaustive input set | `tests/fakes.py::all_policy_inputs` | All 1,152 enumeration combinations |

### New

Nothing; as-built.

### Constraints

- No grant table writes exist in Sprint 1; the gateway is not built.

## Security

- Invariants touched: 1 (detector output never counts as evidence), 2 (deny by default), 7 (no grant issued).
- Security-critical path: yes (policy engine, authorization).
- Threat model / ADR: ADR-0003, ADR-0004. No threat model yet (S1-15).
- Negative tests: `tests/test_api.py::test_falsified_risk_and_evidence_fields_are_rejected`, `test_a_granting_engine_still_cannot_produce_a_grant`, `test_other_tenant_cannot_cancel_or_authorize`; `tests/test_interface_contracts.py::TestAlwaysBlockedPolicyEngine::test_nothing_is_ever_granted_in_sprint_1`. **That exhaustive test runs against the fake `AlwaysBlockedPolicyEngine`, not `Sprint1PolicyEngine`** (TEST-15); see T4.

## Tasks

- [x] **T1 - Blocked decision with audited reasons**
  - Do: Evaluate from server state, return BLOCKED with every reason, and audit the decision.
  - Touches: `core/policy.py`, `core/authorizations.py`, `api/routes.py`
  - Verify: `tests/test_api.py::test_vertical_slice_ticket_to_blocked_authorization`
  - Covers: AC1
- [x] **T2 - No grant in Sprint 1**
  - Do: Convert any GRANTED decision to BLOCKED in the service; issue no grant.
  - Touches: `core/authorizations.py`
  - Verify: `tests/test_api.py::test_a_granting_engine_still_cannot_produce_a_grant`
  - Covers: AC2
- [x] **T3 - Policy version on every decision**
  - Do: Return and audit `policy_version`; seed version 1 in `policy_versions`.
  - Touches: `core/policy.py`, `core/authorizations.py`, `database/seed/seed.sql`
  - Verify: `test_vertical_slice_ticket_to_blocked_authorization` checks `policy_version`; `scripts/verify_seed.sh` counts policies.
  - Covers: AC3
- [x] **T4a - Client values cannot grant; interface seam**
  - Do: Accept only IDs in the request (extra fields rejected) and depend on `PolicyEngine` in the service.
  - Touches: `api/schemas.py`, `core/authorizations.py`, `api/services.py`
  - Verify: `test_falsified_risk_and_evidence_fields_are_rejected`; `test_a_granting_engine_still_cannot_produce_a_grant` (injects another engine through the interface).
  - Covers: AC6, AC7
- [ ] **T4 - (gap) Exhaustive and detector-state tests on the real engine**
  - Do: Bind `PolicyEngineContract` and the exhaustive all-inputs test to `Sprint1PolicyEngine`, and add explicit cases that `unavailable` and `uncertain` media produce a "not clean" reason and a BLOCKED decision.
  - Touches: `tests/test_interface_contracts.py`
  - Verify: `pytest -q tests/test_interface_contracts.py -k Sprint1`
  - Covers: AC4, AC5

## Out of scope

- Reading rule content from `policy_versions` (needed once rules change per tenant).

## Open questions

- Should the engine read its version from `policy_versions` rather than a constant, so the two cannot drift?
