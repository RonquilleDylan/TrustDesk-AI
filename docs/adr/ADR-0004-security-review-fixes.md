# ADR-0004: Security review fixes (FR-01 to FR-06)

Status: Proposed (team ratifies at planning). Responds to the security threads FR-01 to FR-06 in
`reports/review-2026-12-16-0d8bef7.md`. Partly supersedes ADR-0001 (Consequences, audit writes)
and ADR-0002 (Consequences, API role), and amends ADR-0003 decision 2.
Date: 2026-12-16

## Context
The full-repository review found six Medium security threads. Two of them change decisions that
earlier ADRs recorded: the API role can now append audit events (migration 0003), and webhook
reprocessing semantics. This ADR records the decisions and the residual risk.

## Decisions
1. **The API role may append allowlisted audit events (FR-06).** Migration 0003 added the
   SECURITY DEFINER function `append_audit_event()` so a state change and its audit event commit
   in one transaction (CR-001). Migration 0004 restricts it to the event types the API emits and
   to known outcomes; any other value raises. The tenant still comes from
   `trustdesk_current_tenant_id()`, the chain trigger still computes the hashes, and the API role
   still cannot insert, update or delete `audit_events` rows directly. Only `trustdesk_app` may
   execute the function. Residual risk: a compromised API process can write misleading events of
   an allowed type in its own tenant (it could already perform the matching actions). Evidence,
   approvals and grants are never audited through this function; their writers keep their own
   roles. Adding an event type needs a migration and review.
2. **Only a passkey assertion can be valid evidence (FR-01, invariant 1).** Migration 0004 limits
   `evidence.method` to `webauthn` and `federated_oidc`, and `result = 'valid'` requires
   `method = 'webauthn'` (the existing checks also require a credential and a consumed, unexpired
   challenge). Federated sign-in may be recorded but only as not valid. Approver review is not
   evidence: it lives in `approvals`. Detector output never reaches this table.
3. **Unauthenticated webhook rejections are rate-limited in the audit log (FR-02).** A rejection
   before the signature is verified (bad or stale signature, unknown adapter for the credential)
   is always logged, but audited at most once per credential and reason per 60 seconds
   (`SET NX` on a tenant-scoped Redis key). If Redis is unavailable the event is audited (fail
   toward evidence). Rejections after the signature is verified are always audited.
4. **Request bodies are capped at 64 KiB on every route (FR-03).** A pure ASGI middleware inside
   the correlation middleware returns 413 with a correlation ID when `Content-Length` is over the
   limit, 400 when it is malformed, and 413 when a chunked body grows past the limit. The cap runs
   before authentication and before the body is parsed.
5. **Text inputs reject control characters (FR-04).** `SafeStr` rejects characters below U+0020,
   U+007F and lone surrogates with 422 on agent API string inputs (verification create,
   authorization request, user search query and path, audit filter). PostgreSQL cannot store NUL,
   so these previously caused a 500.
6. **Webhook processing is claimed once and bound to the stored body (FR-05).**
   `inbound_events.payload_hash` stores SHA-256 of the raw body. A replay of the same event ID
   with a different body is rejected with 409 and audited (`payload_mismatch`). Processing claims
   the event with a compare-and-set (`accepted` or `dead_letter` to `processed`) inside the same
   transaction as the ticket upsert and its audit events; a concurrent duplicate that loses the
   claim returns the duplicate response and does nothing. `mark()` never overwrites `processed`.
   Rows written before 0004 have no hash and are treated as matching.

## Consequences
- Migration 0004 is irreversible like 0001 to 0003.
- `database/tests/schema_checks.sql` covers the evidence constraints and the function allowlist.
- The webhook contract gains a 409 response.
- Audit trail completeness for unauthenticated rejections is reduced to one event per window;
  the application log keeps every rejection.
