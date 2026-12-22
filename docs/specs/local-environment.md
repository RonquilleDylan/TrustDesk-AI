# One-command local environment

A reproducible Docker Compose stack so any developer can run TrustDesk AI without configuring services by hand.

## Source

S1-02 in the Sprint 1 plan (Winter 26-27, shared 2026-12-15). Backlog B-16. Depends on S1-04
(migrations) for the `migrate` and `seed` services. As-built spec.

## Requirements

**Stack** (S1-02.1)
- AC1: `docker compose up` starts the backend API.
- AC2: `docker compose up` starts PostgreSQL.
- AC3: `docker compose up` starts Redis.
- AC4: `docker compose up` starts the required mock services.

**Seed** (S1-02.2)
- AC5: The seed creates fictional organization records.
- AC6: The seed creates fictional employee and agent identities.
- AC7: Running the seed again creates no duplicate records.

**Onboarding** (S1-02.3)
- AC8: A developer on a clean machine starts the application in fewer than ten documented steps.
- AC9: No production credentials are required.
- AC10: No secrets are committed to the repository.
- AC11: An environment configuration example is available.

## Decisions

| Decision | Why |
|----------|-----|
| The mock ticketing adapter runs inside the API process, not as its own container | It has no vendor to call; a separate service would add a network hop and nothing to test. The health endpoint labels it `mocked`. |
| Development secrets are generated files under `secrets/` (git-ignored) mounted as Compose secrets | No secret in the repository or in environment variables; `scripts/init_secrets.py` creates them. |
| One-shot `migrate` and `seed` services run before `api` | `docker compose up` alone produces a migrated, seeded database. |

## Design

### Reused

| Element | Location | Role |
|---------|----------|------|
| Compose stack | `docker-compose.yml` | Services `db` (PostgreSQL 16), `redis`, `migrate`, `seed`, `api`; secrets `db_owner_password`, `db_app_password`, `db_audit_password`, `redis_password`, `agent_token_key`, `webhook_generic_rest_t1` |
| API image | `infrastructure/docker/api.Dockerfile` | Builds the FastAPI service |
| DB init hook | `infrastructure/postgres/10-app-role.sh` | Creates the tenant-bound login roles on an empty data directory |
| Seed | `database/seed/seed.sql` | Fictional tenant, agents, directory identities, webhook credential, policy version 1; every insert is `ON CONFLICT DO NOTHING` |
| Seed check | `scripts/verify_seed.sh` | Runs the seed twice and compares row counts |
| Secret generator | `scripts/init_secrets.py` | Writes random development secrets |
| Setup guide | `GETTING_STARTED.md` sections 1 and 2 | Clone, venv, install, `init_secrets.py`, `docker compose up -d --build` |

### New

Nothing; as-built.

### Constraints

- The init hook runs only on an empty data directory: changing it needs `docker compose down -v`.
- Development secret files are world-readable so containers can read them (development only).

## Security

- Invariants touched: 5 (no secrets in the repository: generated, git-ignored secret files read through `SecretProvider` by the `api` service; the `migrate` service reads `DB_OWNER_PASSWORD_FILE` directly).
- Security-critical path: yes (compose file, Dockerfile, init hook).
- Threat model / ADR: not needed (development-only stack).
- Negative tests: `tests/test_repo_and_contract.py::test_compose_does_not_configure_a_shared_webhook_secret`; CI `security` job runs `semgrep --config p/secrets` (S1-03).

## Tasks

- [x] **T1 - Compose stack**
  - Do: Compose file starting PostgreSQL, Redis, migrations, seed and the API with the in-process mock adapter.
  - Touches: `docker-compose.yml`, `infrastructure/`
  - Verify: `docker compose up -d --build && docker compose ps`; `curl http://127.0.0.1:8000/v1/health` lists `adapter:generic_rest: mocked`.
  - Covers: AC1, AC2, AC3, AC4
- [x] **T2 - Idempotent fictional seed**
  - Do: Seed a fictional tenant, agents and directory identities with conflict-safe inserts, and check idempotency in CI.
  - Touches: `database/seed/seed.sql`, `scripts/verify_seed.sh`, `.github/workflows/ci.yml`
  - Verify: `sh scripts/verify_seed.sh` (CI `database` job).
  - Covers: AC5, AC6, AC7
- [x] **T3 - Onboarding without production credentials**
  - Do: Document setup in six steps, generate development secrets locally, ignore `secrets/`, ship `.env.example`.
  - Touches: `GETTING_STARTED.md`, `scripts/init_secrets.py`, `.gitignore`, `.env.example`
  - Verify: follow `GETTING_STARTED.md` sections 1 and 2 on a clean clone; `git ls-files secrets` is empty.
  - Covers: AC8, AC9, AC10, AC11

## Out of scope

- Production deployment and secret management (Sprint 2 and later).

## Open questions

- S1-02.3 says "the README setup instructions"; the README now points to `GETTING_STARTED.md` for setup and leads with the review commands. Confirm that is acceptable, or move the six setup steps back into the README.
- The "two machines" check in `GETTING_STARTED.md` ("works on a clean clone on two machines") is a manual step; record who did it.
