# ADR-0003: Sprint 1 agent auth, audit writer, idempotency and webhook binding

Status: Proposed (team ratifies at planning). Supports S1-05, S1-06, S1-07, S1-08.
Date: 2026-12-16

## Context
S1-05 to S1-08 need an authenticated tenant context, a tamper-evident audit trail written by a
role the API cannot misuse, idempotent create endpoints and authenticated webhooks. Keycloak and
real passkeys arrive in Sprint 2.

## Decisions
1. **Agent tokens (development stand-in).** `Authorization: Bearer tdv1.<claims>.<HMAC>`, signed
   with a key read through `SecretProvider` (`agent_token_key`), lifetime at most 8 hours. The token
   carries only tenant and agent IDs; the role and the agent's enabled status are read from
   `agents` on every request. Tenant identifiers in headers, query or body are never read
   (S1-05 AC03). Replaced by Keycloak-issued tokens in Sprint 2.
2. **Two database logins in the API.** Tenant-owned reads and writes use the `trustdesk_app`
   login; audit events are appended only through the `trustdesk_audit_writer` login
   (`trustdesk_audit_login`), so the API role still cannot insert, update or delete audit rows
   (ADR-0001). Both logins are bound to one tenant in `tenant_database_roles`.
   *Amended by ADR-0004:* inside a business transaction the app login appends allowlisted events
   through `append_audit_event()`; the audit login remains the path outside such transactions.
3. **Audit hashing stays in the database.** `audit_events_set_hash()` assigns `chain_pos`,
   `prev_hash` and `hash` under a per-tenant advisory lock. `audit/chain.py` reproduces the exact
   canonical form so the chain can be verified offline (`scripts/verify_audit_chain.py`).
   Audit detail is redacted, then normalized (floats, UUIDs and datetimes become strings) so both
   sides hash identical bytes.
4. **Idempotency keys in Redis**, scoped `trustdesk:<tenant>:idempotency:<operation>.<sha256(key)>`.
   First use reserves the key with `SET NX`; same body replays, different body or in-flight is 409;
   a failed request releases the key. Stored responses live 24 hours.
5. **Webhook credential binding** (migration 0002): `integration_settings.credential_id` (globally
   unique, opaque), `adapter` and `enabled`. The credential resolves the tenant, vendor, adapter and
   `secret_ref` before anything in the request is trusted.
6. **Ticket claims are stored verbatim** (`tickets.claimed_employee_ref`, `assigned_agent_ref`);
   the foreign keys are filled only when the claim resolves to exactly one row.

## Consequences and known gaps
- State changes and their audit events commit in one transaction on the app login (review
  CR-001). Migration 0003 adds the SECURITY DEFINER function `append_audit_event`, the only audit
  write the app role may make: it takes the tenant from `trustdesk_current_tenant_id()`, never
  from the caller, and can only insert (the chain trigger still computes the hash). Migration
  0004 limits it to allowlisted event types and outcomes (ADR-0004). Audit writes outside such a
  transaction still use the dedicated audit login.
- The audited correlation ID is always server-generated (review CR-007); a client-sent
  `X-Correlation-Id` is echoed untrusted as `X-Client-Trace-Id` and never audited.
- Removing events from the end of a chain is not detectable from the rows alone; the audit-tail
  checkpoint proposed for S1-06 is still pending ratification.
- Webhook rejections before the signature is verified are audited at most once per credential and
  reason per minute, and always logged (ADR-0004, review FR-02).
- `POST /v1/authorizations` never issues a grant: evidence is always invalid and detectors are
  `unavailable` in Sprint 1; a GRANTED decision from any engine is converted to BLOCKED.
