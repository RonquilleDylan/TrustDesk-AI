# API skeleton from the OpenAPI contract

A FastAPI service that routes every operation in the approved OpenAPI contract, with consistent errors, correlation IDs and idempotent creates.

## Source

S1-07 in the Sprint 1 plan (Winter 26-27, shared 2026-12-15). Backlog B-01, B-08. Depends on
S1-00 (interfaces). As-built spec.

**The criteria table for S1-07 did not survive text extraction from the plan document**, so the
requirements below are only what the code itself cites (`S1-07 AC01` to `AC05` in module
docstrings) and the "Done when" line in `GETTING_STARTED.md`. They are labeled as reconstructed
and must be replaced with the plan's wording (Open questions).

## Requirements

**Reconstructed from code citations; not confirmed against the plan**
- AC1 (cited in `api/routes.py`): Every operation in `docs/openapi.yaml` is routed, with no undocumented route.
- AC2 (cited in `api/routes.py`, `api/problems.py`): Operations not built in Sprint 1 answer with a 501 Problem response, and every error is an RFC 9457 Problem.
- AC3 (cited in `api/problems.py`): Every response carries a server-generated correlation ID.
- AC4 (cited in `api/idempotency.py`): Create endpoints require an `Idempotency-Key`; the same key and body replays the stored response without a duplicate.
- AC5 (cited in `api/idempotency.py`): The same key with a different body is rejected with 409 and changes nothing.

## Decisions

| Decision | Why |
|----------|-----|
| Contract first; `scripts/check_contract.py --strict` fails CI on drift | `AGENTS.md` engineering rule; ARCH-13. Compares operations and operation IDs, not schemas. |
| Idempotency keys stored in Redis, scoped by tenant, agent and operation | ADR-0003 decision 4; a failed request releases its key. |
| 64 KiB body cap on every route, before authentication | ADR-0004 decision 4 (FR-03). |
| `SafeStr` rejects control characters with 422 | ADR-0004 decision 5 (FR-04). |
| Client `X-Correlation-Id` echoed only as untrusted `X-Client-Trace-Id` | ADR-0003 (CR-007). |

## Design

### Reused

| Element | Location | Role |
|---------|----------|------|
| Contract | `docs/openapi.yaml` | 12 operations under `/v1` |
| App factory | `api/main.py` | `create_app(services)`; services built from the environment at startup |
| Routes and schemas | `api/routes.py`, `api/schemas.py` | One handler per operation; Pydantic request and response models |
| Problems and middleware | `api/problems.py` | Problem responses, correlation ID, body cap |
| Idempotency | `api/idempotency.py` | Reserve, replay, conflict, release |
| Drift check | `scripts/check_contract.py`, `tests/test_repo_and_contract.py` | Strict operation and ID comparison |

### New

Nothing; as-built.

### Constraints

- The drift check does not compare request or response schemas (`GETTING_STARTED.md` section 7).

## Security

- Invariants touched: 2 (unbuilt operations fail closed with 501), 3 and 4 (tenant from the token; cross-tenant 404), 5 (no secrets in problems or logs).
- Security-critical path: yes (app setup, middleware, exception handlers, `api/main.py`).
- Threat model / ADR: ADR-0003, ADR-0004.
- Negative tests: `tests/test_api.py::test_unbuilt_endpoints_return_501_problem`, `test_unknown_route_is_problem`, `test_bad_credentials_are_401`, `test_tampered_token_claims_are_401`, `test_same_key_different_body_is_409_and_original_unchanged`, `test_idempotency_keys_are_tenant_scoped`, `test_client_correlation_id_is_only_an_untrusted_trace_field`, `test_oversized_unauthenticated_body_is_413_with_correlation_id`, `test_control_characters_in_verification_input_are_422`.

## Tasks

- [x] **T1 - Route every contract operation**
  - Do: One handler per operation ID, unbuilt ones returning a 501 Problem; strict drift check in CI.
  - Touches: `api/routes.py`, `scripts/check_contract.py`
  - Verify: `python scripts/check_contract.py --strict`; `tests/test_api.py::test_unbuilt_endpoints_return_501_problem`
  - Covers: AC1, AC2
- [x] **T2 - Problems and correlation IDs**
  - Do: RFC 9457 Problems for every error with a server correlation ID; body cap and control-character rejection.
  - Touches: `api/problems.py`, `api/schemas.py`
  - Verify: `pytest -q tests/test_api.py -k "problem or correlation or body or control or nul"`
  - Covers: AC2, AC3
- [x] **T3 - Idempotent creates**
  - Do: Require `Idempotency-Key` on creates; replay, conflict and release semantics in Redis.
  - Touches: `api/idempotency.py`, `api/routes.py`
  - Verify: `pytest -q tests/test_api.py -k idempotency` plus `test_same_key_same_body_replays_without_duplicate`
  - Covers: AC4, AC5

## Out of scope

- Schema-level contract drift checks.

## Open questions

- Paste the S1-07 criteria from the plan so this spec can be checked against them. Until then its "met" status is unknown.
