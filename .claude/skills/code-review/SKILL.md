---
name: code-review
description: Perform a comprehensive organizational code review (security, conventions, architecture, history, testing) and generate one consolidated report under reports/.
disable-model-invocation: true
argument-hint: "[scope, e.g. 'changes between main and HEAD' or a path]"
---

# Comprehensive Code Review

Requested scope: $ARGUMENTS
(If empty: uncommitted changes plus commits on this branch not on `main`. If there is no diff, review the whole repository.)

## Stage 1: Gather Context
- Identify the requested review scope.
- Identify changed files using read-only Git: `git status`, `git diff`, `git diff main...HEAD --stat`, `git log --oneline main..HEAD`.
- Record repository, branch, reviewed commit (`git rev-parse --short HEAD`) and date.
- Read the relevant organization standards in `standards/` and note which are PROPOSED vs APPROVED.
- Identify affected components and dependencies.
- Optional: if the human approves, run `scripts/run_static_analysis.sh` and read the outputs in
  `reports/tool-output/`. Treat tool output as evidence to verify, not as final findings.

## Stage 2: Specialized Reviews
Delegate review tasks to the specialist agents in `.claude/agents/`, passing each the scope,
the diff, relevant `git log` excerpts and any tool output (the subagents have read-only file tools and cannot run Git):
- `security-reviewer`
- `standards-reviewer`
- `architecture-reviewer`
- `historical-reviewer`
- `testing-reviewer`

If a specialist is unavailable, perform its procedure directly from `.claude/skills/<name>/SKILL.md`.
Run independent reviews in parallel when supported.

## Stage 3: Validate Findings
For every finding:
- Verify the referenced code exists (open the file).
- Verify file paths and line numbers.
- Validate the reasoning; check it is not approved intentional behavior.
- Remove unsupported or speculative findings (or downgrade confidence to Possible and say so).
- Merge duplicate findings reported by multiple specialists (keep the most specific ID, list the others).
- Assign final severity and confidence:
  - Critical: exploitable now, severe impact (credential leak, auth bypass, data exposure).
  - High: likely exploitable or a regression of an APPROVED decision.
  - Medium: real defect/risk with limited impact, or a violation that rests on a PROPOSED standard.
  - Low: style, minor maintainability.

## Stage 4: Generate Report
Use `templates/review-report.md`.
Include executive summary, review scope, findings by severity, recommended remediation,
test recommendations, historical inconsistencies, review limitations, and approval recommendation
(`Approve with no findings` / `Changes requested` / `Blocked — critical findings`; never "merge").
Save the report as `reports/review-YYYY-MM-DD-<short-sha>.md`.

## Stage 5: Completion
Do not modify application code.
Return the report location and summarize key findings.
State that human approval is required before merging.
