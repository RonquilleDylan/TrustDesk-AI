# AI Code Review System

A local, read-only review workflow built from Claude Code skills and subagents. It checks code
against organization conventions, security standards, architecture, approved historical
decisions and testing standards, validates findings, and writes one consolidated report.

```
Review request (/code-review)
  → Gather context (git diff/log, standards, optional static analysis)
  → Specialist subagents in parallel (security, standards, architecture, historical, testing)
  → Validate: verify files/lines, drop unsupported findings, merge duplicates, rank severity
  → Report in reports/  → developer fixes → re-review → human approves the merge
```

## Team priorities: secure code and AI-generated code

The standards are grounded in the research summarized in `docs/research/code-review-research.md`
(rules cite it as `[Rn.m]`). The key ideas behind the workflow:

- **Ordinary review is a weak security barrier.** Security issues are ~1% of review comments [R16.1],
  and reviews miss defects that need context beyond the diff: input validation, access control,
  data authenticity, type conversion and resource lifetime [R15.1]. So every review runs a
  **hard-category checklist** (SEC-H1..H6), backed by scanners [R15.2].
- **Risk tiers.** Changes to security-critical paths (auth and passkeys, tenancy, policy engine and
  grants, audit, webhooks, detectors, database roles, secrets, CI, dependencies) need 2 human approvals, inspection-style review and
  mutation testing on changed lines (`standards/review-process.md`) [R1.9, R16.3, R23.6].
- **AI-generated code is held to the same gates, plus more.** Authors disclose AI use, own every
  line, verify every new dependency, and prove generated tests can fail. AI-generated changes to
  sensitive areas are automatically security-critical (`standards/ai-generated-code.md`).
- **The AI reviewer is tuned for precision.** It flags, then filters; reports only actionable
  findings with rule IDs; re-reviews incrementally; and is measured so noisy rules get retired
  (`standards/ai-review-policy.md`) [R27.2, R27.3, R25.5, R27.4]. It never approves [R25.2].
- **Style is the formatter's job.** Reviewers do not comment on spacing or layout [R11.5, R2.4].

## Workflow at a glance

```
Story S1-xx → spec-creation: one-file spec with a Security section          docs/specs/, SEC-T1
  → code-changes: each task as a vertical slice, tests in the same task      TEST-12..17
Author opens PR (template: rationale, tests, risk tier, AI disclosure)       PROC-4, AIGEN-2
  → CI: ruff format/check, scanners, tests (+ mutation tests if security-critical)   PROC-3, TEST-9
  → /code-review: triage (size, spread, tier, AI-generated)                   Stage 0
      → specialists (security hard-category checklist, AIGEN checks, …)       Stage 2
      → validate + filter for precision                                       Stage 3
      → independent finding-verifier (real? in scope? severity?)              Stage 3b, AIREV-16
      → report in reports/ (security threads marked)                          Stage 4
  → Human review: 1 approval (standard) / 2 incl. code owner (security-critical)
  → Author fixes → /code-review re-review (delta only, finding statuses)      Stage 5
  → Merge only when all security threads are resolved                         PROC-15
  → Log outcomes in evals/review-metrics.md; retire noisy rules               AIREV-12, AIREV-14
```

## Layout

| Path | Purpose |
|------|---------|
| `CLAUDE.md` / `AGENTS.md` | Repository-level review rules (Claude Code / Codex) |
| `.claude/skills/code-review/` | Orchestrator — user-invoked only (`/code-review`) |
| `.claude/skills/{security,convention,architecture,historical,testing}-review/` | Review procedures (how) |
| `.claude/agents/*-reviewer.md` | Read-only specialist subagents (Read, Grep, Glob) |
| `.claude/agents/finding-verifier.md` | Read-only verifier that re-checks every finding before the report is final (AIREV-16) |
| `.claude/skills/spec-creation/`, `.claude/skills/code-changes/` | Workflow skills for writing specs and code, adapted from the team's portable skills (TrustDesk sections at the top of each) |
| `standards/` | What code is evaluated against — all currently **PROPOSED** |
| `templates/review-report.md` | Report format |
| `.github/pull_request_template.md` | Author context, risk tier, AI disclosure checklist |
| `docs/research/code-review-research.md` | Research the standards cite as `[Rn.m]` |
| `evals/review-metrics.md` | Per-review outcomes and per-rule noise tracking |
| `reports/` | Review output (`tool-output/` is git-ignored) |
| `scripts/run_static_analysis.sh` | Runs Bandit, Ruff, pip-audit (pinned files only), Trivy or Grype (lockfiles, Dockerfiles, `SCAN_IMAGES`), Checkov, Semgrep, Gitleaks, optional pytest |
| `evals/` | Seeded-defect fixtures and expected findings to measure accuracy |
| `tests/test_review_system.py` | Structural checks for skills, agents, standards and template |
| `.claude/settings.json` | Permissions: Git read-only allowed, writes only to `reports/`, tools/tests require approval |

## Install

1. Install Claude Code: https://code.claude.com/docs/en/setup
2. Optional static analysis tools, in an isolated virtualenv:
   ```bash
   python -m venv .venv && . .venv/bin/activate
   pip install -r requirements-review.txt
   ```
   Gitleaks is a separate binary (see its releases page).
3. Open the repository and start Claude Code:
   ```bash
   cd TrustDesk-AI
   claude
   ```

## Configure

1. **Approve the standards.** Edit each file in `standards/` to match the team's real rules,
   reconcile them with the project's `AGENTS.md` rules and ADRs in `docs/adr/`, then change
   `Status: PROPOSED` to `Status: APPROVED (name, date)`.
2. **Record real decisions** in `standards/historical-decisions.md` (ADR template inside).
   Product decisions live in `docs/adr/` (ADR-0001 tenant model, ADR-0002 migrations); ratify them there.
3. **Review permissions** in `.claude/settings.json`. Instructions are not a security boundary;
   the permission rules are. Personal overrides go in `.claude/settings.local.json`.
4. **Semgrep rules:** set `SEMGREP_CONFIG` to an approved ruleset. The script disables metrics.
   Registry rulesets are downloaded from semgrep.dev; use a local rules file if that is not allowed.

## Run

```
/code-review
/code-review Review the changes between main and HEAD.
/code-review Review only app/routers/tickets.py
/code-review re-review since a1b2c3d
/security-review
/historical-review
```

`/code-review` is user-invoked only (`disable-model-invocation: true`). The single-dimension
skills can also be picked up automatically when you ask Claude for, e.g., "a security review".

Note: Claude Code also ships built-in `/code-review` and `/security-review` commands. Inside this
repository the project skills of the same name are the ones described here; if your Claude Code
version shows both, choose the project (`.claude/skills`) entry.

To include deterministic tool results, approve the prompt when the orchestrator asks to run
`scripts/run_static_analysis.sh`, or run it yourself first:
```bash
scripts/run_static_analysis.sh            # scans src/ (or . if no src/)
scripts/run_static_analysis.sh src --with-tests   # also runs pytest — isolated env only
```

## Test

```bash
pytest -q          # structural checks for the review system
ruff check .
```

Accuracy evaluation (needs a model; run inside Claude Code):
```
/code-review Review only the files in evals/fixtures/. Treat them as AI-generated.
```
Score the report against `evals/expected-findings.md` and log it in `evals/results.md`.
Repeat after changing any skill, agent or standard. Add real, previously resolved bugs from this
repository as new fixtures to measure missed vulnerabilities and false positives.

## Extend

- **New rule:** add it to the relevant `standards/*.md` as `- ID: text` with a new ID (e.g. `SEC-I5`) and a `[Rn.m]` citation or a (derived) / team addition note. No skill change needed; `pytest` checks that IDs are unique, that references resolve and that citations exist.
- **New review dimension:** add `.claude/skills/<name>-review/SKILL.md` (copy an existing one),
  add `.claude/agents/<name>-reviewer.md` with `tools: Read, Grep, Glob` and `skills: [<name>-review]`,
  list the agent in Stage 2 of `.claude/skills/code-review/SKILL.md`, and add it to the
  expected sets in `tests/test_review_system.py`.
- **New tool:** add a `run` line to `scripts/run_static_analysis.sh` and an `ask` rule in
  `.claude/settings.json`.

## CI/CD (later)

Move to CI only after the local workflow's accuracy, permissions and organizational approval
are validated. `docs/ci-example.yml` is an inactive starting point: copy it to
`.github/workflows/` when ready. The AI never approves or merges; a human reviewer does.

`docs/ci-cve-scan-example.yml` is the matching CVE scan for the application repository
(SEC-D5..D10): pip-audit on a hashed lockfile, a Trivy scan of the built image and of
Dockerfiles, compose files and workflows, on dependency-related pull requests and daily.
Locally, `scripts/run_static_analysis.sh` runs pip-audit on pinned files only (it never resolves
unpinned requirements, which would run package code) and Trivy or Grype if installed; set
`SCAN_IMAGES="python:3.12-slim postgres:16-alpine"` to scan images too.

## Before production use

These are starter configurations, not a tested deployment. Confirm the university permits
source code to be processed by the selected AI provider, apply real execution permissions,
restrict write access to report output, validate tool results, and require human approval.
