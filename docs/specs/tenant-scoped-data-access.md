# Tenant-scoped data access layer

Repositories and keys that confine every read and write to the authenticated agent's tenant.

## Source

S1-05 in the Sprint 1 plan (Winter 26-27, shared 2026-12-15). Backlog B-14. Depends on S1-04
(schema and RLS). As-built spec.

## Requirements

**Same tenant** (S1-05.1)
- AC1: An agent of tenant A requesting tenant A's ticket through the repository layer gets the ticket.

**Other tenant** (S1-05.2)
- AC2: An agent of tenant B reading or modifying tenant A's ticket, verification session or audit event gets HTTP 403 or 404.
- AC3: No protected information is disclosed.
- AC4: No unauthorized modification occurs.

**Tenant source** (S1-05.3)
- AC5: A tenant identifier in a request header, body or query parameter is not trusted.
- AC6: The tenant context is derived from the authenticated credential, and tenant B's data stays inaccessible.

**Keys** (S1-05.4)
- AC7: Cache keys and queue messages include the tenant, so identical resource IDs in two tenants stay separate.

**Missing context** (S1-05.5)
- AC8: A repository operation without a tenant context is rejected, and no unscoped query runs.

## Decisions

| Decision | Why |
|----------|-----|
| Cross-tenant access returns 404, never 403 | Invariant 4: a 403 would confirm the record exists. The criterion allows either. |
| `require_context()` runs before any SQL or key is built | AC8 holds even if a caller forgets the tenant; proven by counting statements. |
| Application filters plus forced RLS | Two independent layers; a missed `WHERE tenant_id` still cannot cross tenants. |
| Tenant from the signed agent token only (ADR-0003) | No header, query or body tenant is ever read (AC5). |

## Design

### Reused

| Element | Location | Role |
|---------|----------|------|
| Tenant context | `core/tenancy.py` | `TenantContext`, `require_context()` |
| Repositories | `database/repositories.py` | Every statement filters on `tenant_id = :tenant_id` from the context, except the two pre-context lookups `PostgresWebhookCredentialResolver.resolve` and `PostgresAgentDirectory.active_role`, which rely on RLS |
| Keys | `core/keys.py` | Tenant-prefixed cache keys and queue messages; rejects unsafe resource IDs and namespaces |
| Agent auth | `api/auth.py` | Tenant and agent from the token; role and enabled status from `agents` on each request |

### New

Nothing; as-built.

### Constraints

- The login-to-tenant binding is per database login; production needs one login identity per tenant (ADR-0001).

## Security

- Invariants touched: 3, 4.
- Security-critical path: yes (tenancy, repositories, keys, authentication).
- Threat model / ADR: ADR-0001, ADR-0003.
- Negative tests: `tests/test_api.py::test_other_tenant_verification_is_404_like_unknown`, `test_other_tenant_cannot_cancel_or_authorize`, `test_other_tenant_audit_events_are_invisible`, `test_client_supplied_tenant_is_not_trusted`; `tests/integration/test_postgres.py::test_other_tenant_cannot_read_a_ticket` (goes through the repository filter, so it does not prove the RLS layer), `test_other_tenant_cannot_modify_a_verification`, `test_login_cannot_write_into_another_tenant`, `test_missing_context_runs_no_sql`; `tests/test_tenant_keys.py` (all). Real repositories do not run the shared contract suites (TEST-12); see `interface-freeze.md` T3.

## Tasks

- [x] **T1 - Tenant-scoped repositories**
  - Do: Implement the ticket, verification, inbound-event and directory repositories with the context tenant in every statement.
  - Touches: `database/repositories.py`, `core/tenancy.py`
  - Verify: `pytest -q tests/integration` (CI `database` job): `test_ticket_upsert_is_idempotent_and_resolves_unique_claim`, `test_other_tenant_cannot_read_a_ticket`, `test_other_tenant_cannot_modify_a_verification`.
  - Covers: AC1, AC2, AC3, AC4
- [x] **T2 - Tenant only from the credential**
  - Do: Derive the tenant from the signed agent token and ignore any tenant in the request.
  - Touches: `api/auth.py`, `api/routes.py`
  - Verify: `pytest -q tests/test_api.py -k "tenant or other_tenant"`
  - Covers: AC5, AC6
- [x] **T3 - Tenant-scoped keys**
  - Do: Build cache keys and queue messages from the context tenant only.
  - Touches: `core/keys.py`, `api/idempotency.py`
  - Verify: `pytest -q tests/test_tenant_keys.py`; `tests/test_api.py::test_idempotency_keys_are_tenant_scoped`
  - Covers: AC7
- [x] **T4 - Reject missing context before SQL**
  - Do: Call `require_context()` first in every repository method.
  - Touches: `database/repositories.py`, `audit/postgres.py`
  - Verify: `tests/integration/test_postgres.py::test_missing_context_runs_no_sql`; `tests/test_tenant_keys.py::test_missing_context_is_rejected_before_any_key_is_built`
  - Covers: AC8

## Out of scope

- Production login provisioning per tenant.

## Open questions

- S1-05.1's second clause, "And the migration history is recorded", looks copied from S1-04.1. Confirm it can be dropped.
- S1-05.3 repeats "the tenant context is derived from the authenticated credential" twice; treated as one criterion.
