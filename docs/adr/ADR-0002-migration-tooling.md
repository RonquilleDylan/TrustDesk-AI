# ADR-0002: Migration tooling

Status: Proposed (team ratifies at planning). Satisfies S1-04 AC05.

## Decision
Use Alembic for versioned migrations. The initial migration (`0001`) executes a reviewed raw SQL file, because the schema relies on composite foreign keys, triggers and role grants that an ORM model would obscure. No ORM metadata drives the schema; later migrations may be SQL or Alembic operations.

## Consequences
- Migrations run as the database owner role. The API connects through a tenant-bound login in `trustdesk_app`; it cannot write evidence, approvals, grants, credentials, or agent roles, and it can append audit events only through the allowlisted `append_audit_event()` function (ADR-0004).
- Trusted writer services use separate non-login group roles with tenant-bound login identities. Provisioning must never map one login identity to multiple tenants.
- `0001` is irreversible by design (`downgrade` raises). Recreate the dev database instead.
- Offline SQL generation is not supported.
- CI applies the migration twice and runs `database/tests/schema_checks.sql` to prove it is repeatable and that the invariants hold.

## Alternatives considered
- SQLAlchemy models plus autogenerate: hides triggers and grants, risks drift from the reviewed schema.
- Plain SQL runner: no version tracking out of the box.
