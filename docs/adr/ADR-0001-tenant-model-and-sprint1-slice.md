# ADR-0001: Tenant model default, and Sprint 1 vertical slice

Status: ACCEPTED by delegation 2026-12-12 (team ratifies at sprint planning; see DECISIONS.md D-1)
Date: 2026-12-11

## Context
The baseline proposes multi-tenancy for reuse but notes single-tenant may suit a bank pilot. Retrofitting a tenant ID later is expensive and error-prone.

## Decision (proposed)
- Every tenant-owned table, query, cache key, queue message, and audit event carries `tenant_id` from day one.
- Default deployment is single-tenant (one row in `tenants`) for each database login identity.
- Tenant is resolved server-side from the credential. It is never accepted from request bodies.
- PostgreSQL RLS is enabled and forced for every tenant-owned public table. Its tenant context comes from an owner-managed mapping of `session_user` to exactly one tenant; caller-set GUCs and request parameters are not used.
- A database login identity must not be shared across tenants. The development `trustdesk_login` is bound to the first fictional tenant; production requires separate tenant-bound login identities and a trusted provisioning path.
- `tenants.enforcement_mode` (advisory | enforced) exists from Sprint 1 and every demo states which mode it ran in.

## Consequences
- Small ongoing cost: composite keys and an extra parameter everywhere.
- Avoids a late retrofit and keeps the cross-tenant negative tests meaningful.
- Service writer roles are separate from `trustdesk_app`: evidence, approvals, grants, audit events, credentials, and agent roles are not writable by the API role (audit events: see ADR-0004).
- Grant consumption is exposed as a single-use function. Audit hashes and previous-hash links are generated in the database; the API role cannot insert audit rows. *(Amended by ADR-0004: the API role may append allowlisted event types through `append_audit_event()`; it still cannot insert, update or delete rows directly.)*

## Open items this does not settle
- Enrollment bootstrap method (trusted session vs. approved re-proofing) for the lab and for a pilot.
- Whether the sponsor accepts advisory mode.
- Secret store choice for the gateway service account.

---

# Sprint 1 vertical slice

Goal: mock ticket event in, blocked authorization out, with a complete audit trail. No real WebAuthn, detector, or directory writes yet. Mocked components are labeled `is_mock` and shown as such in the health endpoint.

## Flow
1. Signed `ticket_created` event posted to `/v1/integrations/generic_rest/events`.
2. Event stored idempotently, ticket normalized, claimed identity resolved against a seeded lab directory.
3. `POST /v1/verifications` creates a session bound to tenant, ticket, identity, operation.
4. `POST /v1/authorizations` returns `blocked` (no evidence yet), with reasons.
5. Every step writes a hash-chained audit event under one correlation ID.

## Acceptance tests (positive)
- Valid signed event creates ticket and receipt (202).
- Verification session is created with `status=pending` and `authorization=blocked`.
- Audit retrieval by correlation ID returns the full ordered chain and the hash chain validates.

## Acceptance tests (negative)
- Bad signature, stale timestamp, or missing timestamp: 401, nothing stored beyond a rejected-event record.
- Replayed `external_event_id`: 200 with the original receipt, no duplicate ticket.
- Client-supplied tenant or allowed-methods fields are ignored.
- Agent from tenant B cannot read tenant A's verification (404).
- Ticket and employee mismatch returns 409 and requires explicit confirmation.
- Authorization request with no verified evidence is `blocked`, never `granted`.
- UPDATE or DELETE on `audit_events` fails.

## Definition of done
Reproducible with `docker compose up` and a seed script, tests green in CI, OpenAPI validated in CI (contract drift fails the build), threat model skeleton started.
