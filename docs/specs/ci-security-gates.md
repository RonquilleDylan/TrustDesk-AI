# Continuous integration and security gates

Automated quality, test and security checks so defective or insecure code cannot reach `main` unnoticed.

## Source

S1-03 in the Sprint 1 plan (Winter 26-27, shared 2026-12-15). Backlog B-16, B-17. Depends on
S1-01 (branch protection) for the merge gate. As-built spec.

## Requirements

**Quality** (S1-03.1)
- AC1: Every pull request runs linting.
- AC2: Every pull request runs type checking.
- AC3: Every pull request runs the unit tests.
- AC4: The results are reported on the pull request.

**Security findings** (S1-03.2)
- AC5: A high-severity finding from static analysis, dependency auditing or image scanning fails the pipeline.
- AC6: The finding is reported.
- AC7: Merging requires remediation or a documented exception.

**Secrets** (S1-03.3)
- AC8: A detectable exposed secret in a change is flagged by the secret scanner.
- AC9: The developer is notified through the security tooling.

## Decisions

| Decision | Why |
|----------|-----|
| No Trivy in CI | `aquasecurity/trivy-action` tags were compromised in March 2026 (GHSA-69fq-xp46-6x23). Semgrep and pip-audit cover static and dependency findings. `GETTING_STARTED.md` section 6. Reword S1-03.2 or add Trivy pinned by SHA (Open questions). |
| Semgrep pinned to 1.189.0, `--severity ERROR --error` | Reproducible results; only high-severity rules fail the build. |
| Three jobs: `quality`, `security`, `database` | Matches the required checks in `docs/branch-protection.json`. |

## Design

### Reused

| Element | Location | Role |
|---------|----------|------|
| Workflow | `.github/workflows/ci.yml` | `quality`: ruff, ruff format, mypy (strict), structure and contract checks, OpenAPI validation, pytest. `security`: Semgrep `p/python` + `p/dockerfile` (ERROR), Semgrep `p/secrets`, `pip-audit .`. `database`: migrations twice, seed, integration tests, schema and seed checks |
| Dependabot | `.github/dependabot.yml` | Dependency update PRs and alerts |
| Protection | `docs/branch-protection.json` | Requires the three checks (not in force; see S1-01) |

### New

Nothing; as-built.

### Constraints

- Branch protection is not applied (private repository on the Free plan), so a red check does not block a merge (see `repository-scaffold.md` T5).
- Actions in `ci.yml` are referenced by major-version tag (kept current by Dependabot), not by commit SHA; `AGENTS.md` requires SHA pins only for newly added actions.

## Security

- Invariants touched: 5 (secret scanning).
- Security-critical path: yes (CI workflows, dependency manifests).
- Threat model / ADR: not needed.
- Negative tests: the `security` job failed on PR #31 for 13 real Semgrep `avoid-sqlalchemy-text` findings (fixed by PR #32), which shows AC5 and AC6 working. No committed test proves the secret scanner fires (AC8); see T4. The secret scan does not cover `tests/`: `.semgrepignore` repeats Semgrep's default ignore of `test/` and `tests/`, and Ruff's S105/S106 are off for `tests/**` (see the review report).

## Tasks

- [x] **T1 - Quality job**
  - Do: Run lint, format check, strict mypy and pytest on every push and pull request.
  - Touches: `.github/workflows/ci.yml`
  - Verify: the `quality` check run on any PR.
  - Covers: AC1, AC2, AC3, AC4
- [x] **T2 - Security job**
  - Do: Run Semgrep at ERROR severity and pip-audit; a finding fails the job and is printed in the log.
  - Touches: `.github/workflows/ci.yml`
  - Verify: the `security` check run on PR #31 (fails on the `avoid-sqlalchemy-text` findings and reports each one).
  - Covers: AC5, AC6
- [x] **T3 - Secret scanning** (partial: `tests/` is not scanned)
  - Do: Run Semgrep `p/secrets` with `--error`; the failed check notifies the PR author.
  - Touches: `.github/workflows/ci.yml`
  - Verify: the "secrets" step of the `security` job.
  - Covers: AC8, AC9
- [ ] **T4 - (gap) Prove the secret scanner fires**
  - Do: Add a deliberately fake, scanner-detectable secret under `evals/fixtures/` (excluded from the normal scan by `.semgrepignore` since PR #31) and a CI step or test that runs `semgrep --config p/secrets` on it and expects a finding.
  - Touches: `evals/fixtures/`, `.github/workflows/ci.yml`
  - Verify: the new step passes only when the scanner reports the fixture.
  - Covers: AC8
- [ ] **T5 - (gap) Merge gate and exception record**
  - Do: Enforce the required checks (`repository-scaffold.md` T5) and document how a security exception is recorded for the application (owner, reason, expiry), mirroring SEC-D9 in `standards/security-standards.md`.
  - Touches: repository settings, `docs/`
  - Verify: a PR with a red `security` check cannot be merged; the exception procedure exists in `docs/`.
  - Covers: AC7

## Out of scope

- Container image scanning (see Decisions).
- Pinning existing actions by SHA (tracked under SEC-D10 in the review standards).

## Open questions

- S1-03.2 names Trivy, which is deliberately absent. Reword the criterion, or add Trivy (or Grype) with the action pinned by SHA.
