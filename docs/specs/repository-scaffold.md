# Repository scaffold and engineering rules

A standard repository layout and written rules so developers and AI coding agents produce consistent, secure code.

## Source

S1-01 in the Sprint 1 plan (Winter 26-27, shared 2026-12-15). Backlog B-16, B-17. Depends on
nothing outstanding. As-built spec.

## Requirements

**Structure** (S1-01.1)
- AC1: A fresh clone contains the approved directory structure.
- AC2: The architecture decision records are available, including ADR-0001.

**Rules** (S1-01.2)
- AC3: `AGENTS.md` states the coding and security requirements.
- AC4: `AGENTS.md` states that real organizational data must not enter AI tools.
- AC5: `AGENTS.md` states that third-party skills require review.
- AC6: `AGENTS.md` states that every API endpoint requires tests.
- AC7: `AGENTS.md` states that AI is never proof of identity.

**Pull requests** (S1-01.3)
- AC8: The pull request template asks for testing and security information.
- AC9: At least one independent reviewer is required to merge.
- AC10: All CI checks must pass before merging.
- AC11: Direct unauthorized changes to the protected branch are prevented.

## Decisions

| Decision | Why |
|----------|-----|
| The structure is enforced by `scripts/check_structure.py` in CI | A written layout drifts; a check fails the build instead. |
| Branch protection is defined as code in `docs/branch-protection.json` | Applied with one `gh api` call; reviewable in a PR. |

## Design

### Reused

| Element | Location | Role |
|---------|----------|------|
| Structure check | `scripts/check_structure.py`, `tests/test_repo_and_contract.py` | Fails when a required path is missing |
| ADRs | `docs/adr/ADR-0001..0004` | Recorded decisions |
| Rules | `AGENTS.md` | Security, data and engineering rules |
| PR template | `.github/pull_request_template.md` | Tests, risk tier, AI assistance, checklist |
| Protection settings | `docs/branch-protection.json` | 3 required checks, 1 approval, stale-review dismissal, `enforce_admins` |

### New

Nothing; as-built.

### Constraints

- GitHub refuses branch protection on a private repository on the Free plan (HTTP 403 "Upgrade to GitHub Pro or make this repository public"). `docs/branch-protection.json` is therefore **not in force** on `main`.

## Security

- Invariants touched: none directly; AC7 restates invariant 1 and AC10 and AC11 are the gate that keeps every invariant's tests meaningful.
- Security-critical path: yes (CI workflows and repository settings).
- Threat model / ADR: not needed for the scaffold itself.
- Negative tests: `tests/test_repo_and_contract.py::test_empty_directory_reports_every_requirement` (structure check fails on a missing layout). No automated check exists for AC9 to AC11; they depend on repository settings.

## Tasks

- [x] **T1 - Directory structure and its check**
  - Do: Lay out the approved directories and fail CI when one is missing.
  - Touches: repository root, `scripts/check_structure.py`, `.github/workflows/ci.yml`
  - Verify: `python scripts/check_structure.py`; `pytest -q tests/test_repo_and_contract.py`
  - Covers: AC1
- [x] **T2 - ADRs**
  - Do: Commit ADR-0001 (tenant model and Sprint 1 slice) and later ADRs.
  - Touches: `docs/adr/`
  - Verify: files present; ADR-0001 status line reads ACCEPTED by delegation.
  - Covers: AC2
- [x] **T3 - Engineering rules**
  - Do: Write `AGENTS.md` with the seven security rules, data rules and engineering rules.
  - Touches: `AGENTS.md`
  - Verify: `AGENTS.md` security rule 1 (AI never identity proof), data rules (no real data in AI tools), engineering rules (endpoint tests, unreviewed skills and plugins).
  - Covers: AC3, AC4, AC5, AC6, AC7
- [x] **T4 - Pull request template**
  - Do: Template with Tests, Risk tier, AI assistance and a checklist naming CI and security threads.
  - Touches: `.github/pull_request_template.md`
  - Verify: open a PR and read the pre-filled body.
  - Covers: AC8
- [ ] **T5 - (gap) Enforce branch protection on `main`**
  - Do: Make the repository public or move it to a plan that supports protection, then apply `docs/branch-protection.json`. Until then, merging with red CI and direct pushes to `main` are possible (PR #33 merged with failing checks).
  - Touches: GitHub repository settings
  - Verify: `gh api repos/cosmicfate/TrustDesk-AI/branches/main/protection` returns the three contexts, 1 approval and `enforce_admins: true`.
  - Covers: AC9, AC10, AC11

## Out of scope

- CODEOWNERS (needed for "2 approvals incl. a code owner" on security-critical PRs; see Open questions).

## Open questions

- S1-01.3 asks for one reviewer; `standards/review-process.md` (PROPOSED) asks for two, including a code owner, on security-critical changes. Decide which the protection settings encode.
- Plan or visibility change needed for T5: the team's call.
