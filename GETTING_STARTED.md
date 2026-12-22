# TrustDesk AI: getting started (Stories S1-00 to S1-08)

Everything here is copy-paste. Windows users: use PowerShell where marked, otherwise Git Bash.
Prerequisites: Git, Python 3.12, Docker Desktop (with Compose v2), PostgreSQL client tools (`psql`) only if you want to run the SQL checks outside Docker.

## 0. One person (Person C) does this once: land the scaffold

```bash
git clone https://github.com/cosmicfate/TrustDesk-AI.git
cd TrustDesk-AI
git checkout -b feat/s1-01-scaffold
# unzip trustdesk-scaffold.zip so its contents sit at the repo root (README.md, pyproject.toml, core/, ...)
```

PowerShell unzip: `Expand-Archive -Path $HOME\Downloads\trustdesk-scaffold.zip -DestinationPath . -Force`
Bash unzip: `unzip -o ~/Downloads/trustdesk-scaffold.zip -d .`

Make the Postgres init hook executable in git (needed on Windows):

```bash
git add -A
git update-index --chmod=+x infrastructure/postgres/10-app-role.sh scripts/verify_schema.sh scripts/verify_seed.sh
git commit -m "feat: repository scaffold, interface contracts, initial schema (S1-00, S1-01, S1-04)"
git push -u origin feat/s1-01-scaffold
```

Open a pull request into `main`. Merge it after CI is green (see step 5).

## 1. Every developer: local setup

```bash
python -m venv .venv
source .venv/bin/activate          # PowerShell: .venv\Scripts\Activate.ps1
pip install -e ".[dev]"
ruff check . && ruff format --check . && mypy && pytest -q
python scripts/check_structure.py
openapi-spec-validator docs/openapi.yaml
python scripts/check_contract.py
```

All must pass. `python scripts/check_contract.py --strict` must also pass: every contract operation is implemented (S1-07).

## 2. Run the stack (S1-02)

```bash
python scripts/init_secrets.py
docker compose up -d --build
docker compose ps
curl http://127.0.0.1:8000/v1/health      # {"status":"ok"}
```

Reset everything (also wipes the database): `docker compose down -v`. If you change the init hook or app password, you must do this, because the hook runs only on an empty data directory.

Verify the database inside Docker:

```bash
docker compose exec -T db psql -U trustdesk -d trustdesk -c "select name from tenants"
docker compose exec -T db psql -U trustdesk -d trustdesk -f - < database/tests/schema_checks.sql
```

Prove the seed is idempotent: `docker compose run --rm seed`, then compare counts as in `scripts/verify_seed.sh`.

## 3. Who does what

| Story | Owner | Done when |
|---|---|---|
| S1-00 Interface freeze | C | Interfaces in `core/interfaces.py` plus fakes and contract tests merged; others build against them |
| S1-01 Repo scaffold | C | Step 0 merged; `AGENTS.md` and structure check in CI |
| S1-02 Compose env | B | Step 2 works on a clean clone on two machines |
| S1-03 CI | B | Three required checks green on a PR; branch protection applied |
| S1-04 Migrations | C | CI `database` job green; ADR-0002 ratified |
| S1-05 Tenant-scoped data access | | `database/repositories.py`, `core/keys.py`; RLS integration tests green |
| S1-06 Audit hash chain | | `audit/`; `scripts/verify_audit_chain.py` reports VALID |
| S1-07 API skeleton | | Every operation in `docs/openapi.yaml` routed; strict drift check green |
| S1-08 Secure webhook ingestion | | `integrations/webhook.py`, `integrations/ingestion.py`; signed demo event accepted |

Evidence for each acceptance criterion (screenshot or command output) goes in the PR description.

## 3a. Try the Sprint 1 slice (S1-05 to S1-08)

After `python scripts/init_secrets.py` and `docker compose up -d --build` (re-create secrets and
run `docker compose down -v` first if your stack predates S1-05: the audit login, agent token key
and webhook secret are new):

```bash
python scripts/send_signed_event.py --ticket T-100 --employee EMP-1001
```

```bash
TOKEN="$(python scripts/issue_dev_token.py)"
```

```bash
curl -s -X POST http://127.0.0.1:8000/v1/verifications -H "Authorization: Bearer $TOKEN" -H "Idempotency-Key: demo-create-0001" -H "Content-Type: application/json" -d '{"ticket_id":"T-100","employee_id":"EMP-1001","operation":"password_reset"}'
```

Audit events need the auditor role (`python scripts/issue_dev_token.py --agent 12`). Verify the
chain with the owner login:

```bash
DATABASE_URL="postgresql://trustdesk:$(cat secrets/db_owner_password)@127.0.0.1:5432/trustdesk" python scripts/verify_audit_chain.py --tenant 00000000-0000-4000-8000-000000000001
```

Integration tests run against a migrated and seeded database:

```bash
TRUSTDESK_TEST_DB_OWNER_URL="postgresql://trustdesk:$(cat secrets/db_owner_password)@127.0.0.1:5432/trustdesk" pytest -q tests/integration
```

Decisions behind these stories: `docs/adr/ADR-0003-sprint1-auth-audit-ingestion.md`.

## 4. Pending team ratification (not yet decided)

S1-00 as a new story, the audit-tail checkpoint on S1-06, ADR-0001/0002, and decisions D-1..D-13.

## 5. Branch protection (after the first CI run)

Required check names only exist after a first run. Private repos on GitHub Free cannot use branch protection; make the repo public or upgrade. With `enforce_admins` true you cannot bypass it, so merge the scaffold PR first, then run:

```bash
gh auth login
gh api -X PUT repos/cosmicfate/TrustDesk-AI/branches/main/protection --input docs/branch-protection.json
```

## 6. Security notes

- Trivy is deliberately not in CI: `aquasecurity/trivy-action` tags were compromised in March 2026 (GHSA-69fq-xp46-6x23). Semgrep (pinned 1.189.0) and pip-audit cover S1-03 AC02. If you add Trivy later, pin the action to a full commit SHA.
- `secrets/` is git-ignored. Never commit it. Dev secrets are world-readable files so containers can read them; this is development only.
- The init hook passes the app password through `psql -v`; acceptable for dev, not production.

## 7. Verified vs. not verified

Verified in a sandbox: ruff, ruff format, 71 pytest tests, structure check, migration SQL on real PostgreSQL 16, schema checks (with deliberate-break tests that confirm they fail), seed idempotency, the init hook, compose file parses (`docker compose config`), YAML/JSON validity, shell syntax.

NOT run (tools unavailable offline): Alembic itself, the FastAPI app and OpenAPI drift check, `openapi-spec-validator`, mypy against FastAPI types, `docker compose up`, Semgrep, pip-audit, GitHub Actions. Expect to fix small issues on first run; report the exact error output and it will be fixed. The drift check compares operations and operationIds only, not schemas.
