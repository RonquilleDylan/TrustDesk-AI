# Database schema and migrations

A version-controlled PostgreSQL schema with tenant isolation and append-only audit records.

## Source

S1-04 in the Sprint 1 plan (Winter 26-27, shared 2026-12-15). Backlog B-02, B-05, B-13, B-14,
B-15. Depends on nothing outstanding. As-built spec.

## Requirements

**Migrations** (S1-04.1, S1-04.2)
- AC1: Running the migrations on an empty database creates all required tables.
- AC2: It establishes the required relationships and constraints.
- AC3: It records the migration history.
- AC4: A database at a supported schema version advances to the expected version when a later migration runs.
- AC5: Migrations complete successfully in CI.

**Tenant isolation** (S1-04.3)
- AC6: The database rejects a relationship between records of two tenants, and none is created.
- AC7: Every tenant-owned table has a `tenant_id`.

**Audit protection** (S1-04.4)
- AC8: The application role cannot update, delete or truncate audit records, and existing records stay unchanged.

**Review** (S1-04.5)
- AC9: Deviations from the approved schema draft are documented.
- AC10: The migration tooling decision is recorded.

## Decisions

| Decision | Why |
|----------|-----|
| Alembic running reviewed raw SQL files; no ORM metadata | ADR-0002: composite foreign keys, triggers and role grants stay visible and reviewable. |
| Composite `(tenant_id, id)` foreign keys on every tenant-owned relationship | A cross-tenant reference is impossible by construction (AC6), not by application checks. |
| Row-level security enabled and forced; tenant from an owner-managed login-to-tenant mapping | ADR-0001: no caller-set GUCs or request values decide the tenant. |
| Audit rows protected by triggers for every role, including the owner | ADR-0001, ADR-0004: append-only even for privileged users; hashes computed in the database. |
| Migrations are irreversible (`downgrade` raises) | ADR-0002: recreate the development database instead. |

## Design

### Reused

| Element | Location | Role |
|---------|----------|------|
| Migrations | `database/migrations/versions/0001..0004` (`.py` runs the reviewed `.sql`) | Initial schema; webhook credentials; `append_audit_event()`; security review fixes |
| Alembic config | `database/alembic.ini`, `database/migrations/env.py` | Version table `alembic_version` |
| Schema checks | `database/tests/schema_checks.sql`, `scripts/verify_schema.sh` | Tenant-id coverage, cross-tenant FK rejections, audit immutability, grant single use, role limits; rolls back |
| ADR | `docs/adr/ADR-0002-migration-tooling.md` | Tooling decision |

### New

Nothing; as-built.

### Constraints

- The init hook and app passwords apply only to an empty data directory.

## Security

- Invariants touched: 3 (`tenant_id` everywhere, RLS), 4 (cross-tenant FKs rejected), 6 (append-only audit), 7 (single-use grant consumption function).
- Security-critical path: yes (database migrations, role grants, schema checks).
- Threat model / ADR: ADR-0001, ADR-0002, ADR-0004. No threat model yet (S1-15).
- Negative tests: `schema_checks.sql` "tables without tenant_id", "ticket accepted an agent from another tenant" and the other cross-tenant FK checks (AC6, AC7); "application role could UPDATE/DELETE/TRUNCATE audit_events" and "owner could ..." (AC8); "grant was consumed twice (replay)" (invariant 7); `tests/integration/test_postgres.py::test_audit_rows_cannot_be_changed_by_app_or_writer`, `test_app_login_cannot_insert_audit_rows`, `test_login_cannot_write_into_another_tenant`. TEST-16 deliberate-break runs were done once in a sandbox (`GETTING_STARTED.md` section 7) but are not automated.

## Tasks

- [x] **T1 - Initial schema with tenant-scoped keys**
  - Do: Create every table with `tenant_id`, composite tenant foreign keys, RLS and role grants; run it through Alembic.
  - Touches: `database/migrations/versions/0001_initial.*`
  - Verify: CI `database` job (`alembic upgrade head`, then `scripts/verify_schema.sh`).
  - Covers: AC1, AC2, AC3, AC6, AC7
- [x] **T2 - Later migrations advance the version**
  - Do: Add 0002 to 0004 as new revisions and apply the chain twice in CI to prove it is repeatable.
  - Touches: `database/migrations/versions/0002..0004`, `.github/workflows/ci.yml`
  - Verify: CI steps "alembic upgrade head" and "Migration is repeatable".
  - Covers: AC4, AC5
- [x] **T3 - Append-only audit records**
  - Do: Triggers reject UPDATE, DELETE and TRUNCATE on `audit_events` for every role; hashes are assigned by trigger.
  - Touches: `0001_initial.sql`, `0003_audit_append_function.sql`, `0004_security_review_fixes.sql`
  - Verify: `scripts/verify_schema.sh`; `pytest -q tests/integration -k audit` against a migrated database.
  - Covers: AC8
- [x] **T4 - Record the tooling decision**
  - Do: Write ADR-0002.
  - Touches: `docs/adr/ADR-0002-migration-tooling.md`
  - Verify: file present (status: Proposed, team ratifies).
  - Covers: AC10
- [ ] **T5 - (gap) Document deviations from the approved draft**
  - Do: Compare the migrated schema with the approved schema draft and list each difference and its reason (for example the tables and columns added by 0002 and 0004) in `docs/adr/` or a schema note.
  - Touches: `docs/`
  - Verify: a second developer signs off on the document in its PR.
  - Covers: AC9

## Out of scope

- Automating the TEST-16 deliberate-break runs (worth a separate story).

## Open questions

- Where is the "approved draft" the criterion refers to? It is not in the repository.
- ADR-0002 is still Proposed; S1-04 "Done when" requires it ratified.
