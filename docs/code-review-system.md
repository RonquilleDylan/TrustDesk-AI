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

## Layout

| Path | Purpose |
|------|---------|
| `CLAUDE.md` / `AGENTS.md` | Repository-level review rules (Claude Code / Codex) |
| `.claude/skills/code-review/` | Orchestrator — user-invoked only (`/code-review`) |
| `.claude/skills/{security,convention,architecture,historical,testing}-review/` | Review procedures (how) |
| `.claude/agents/*-reviewer.md` | Read-only specialist subagents (Read, Grep, Glob) |
| `standards/` | What code is evaluated against — all currently **PROPOSED** |
| `templates/review-report.md` | Report format |
| `reports/` | Review output (`tool-output/` is git-ignored) |
| `scripts/run_static_analysis.sh` | Runs Bandit, Ruff, pip-audit, Checkov, Semgrep, Gitleaks, optional pytest |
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
   add university data privacy and KACE-specific requirements, then change
   `Status: PROPOSED` to `Status: APPROVED (name, date)`.
2. **Record real decisions** in `standards/historical-decisions.md` (ADR template inside).
   ADR-001 is an example from the implementation guide and is still PROPOSED.
3. **Review permissions** in `.claude/settings.json`. Instructions are not a security boundary;
   the permission rules are. Personal overrides go in `.claude/settings.local.json`.
4. **Semgrep rules:** set `SEMGREP_CONFIG` to an approved ruleset. The script disables metrics.
   Registry rulesets are downloaded from semgrep.dev; use a local rules file if that is not allowed.

## Run

```
/code-review
/code-review Review the changes between main and HEAD.
/code-review Review only src/handlers/create_ticket.py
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
/code-review Review only the files in evals/fixtures/
```
Score the report against `evals/expected-findings.md` and log it in `evals/results.md`.
Repeat after changing any skill, agent or standard. Add real, previously resolved bugs from this
repository as new fixtures to measure missed vulnerabilities and false positives.

## Extend

- **New rule:** add it to the relevant `standards/*.md` with an ID (e.g. `SEC-I4`). No skill change needed.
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

## Before production use

These are starter configurations, not a tested deployment. Confirm the university permits
source code to be processed by the selected AI provider, apply real execution permissions,
restrict write access to report output, validate tool results, and require human approval.
