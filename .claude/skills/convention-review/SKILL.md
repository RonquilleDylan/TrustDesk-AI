---
name: convention-review
description: Review code changes against the organization's coding conventions (naming, code quality, error handling, configuration) and maintainability.
---

# Convention Review

## Required Context
Read `standards/coding-conventions.md`.
Inspect the changed code and enough surrounding code to see existing local conventions.
If the orchestrator supplied Ruff output, use it as evidence; do not re-report each lint line
individually — group them by rule.

## Review Procedure
0. Do not comment on anything `ruff format` or `ruff check` enforces (spacing, indentation, blank
   lines, line breaks); report a single summary if tool output shows failures (CONV-T1..T3).
1. Identify changed files and functions.
2. Check naming (CONV-N*) and evidence-backed readability rules (CONV-R*).
3. Check duplication, dependencies, separation of concerns, docstrings on public APIs, member ordering (CONV-Q*).
4. Check error handling and logging (CONV-E*).
5. Check configuration and hardcoded values (CONV-C*).
5a. Check human maintainability (CONV-M1..M4): comment-to-code ratio, proportionality, dead-path code, AI-generated-code signals. Show the trimmed version or a target size in the remediation.
6. Compare against the conventions already used elsewhere in the repository; if the code is
   consistent with an established local pattern not covered by the standards, note it as a
   proposed convention rather than a defect.
7. Validate each finding against the file and line numbers.

## Finding Requirements
Use ID prefix `STD-###`. Provide: title, severity, confidence, category (Conventions),
file, lines, evidence, impact, violated standard (rule ID + status), remediation, acceptance criteria.

## Restrictions
- Pure style issues are Low severity.
- Do not flag code that matches an APPROVED exception in `standards/historical-decisions.md`.
- Do not modify application code.
