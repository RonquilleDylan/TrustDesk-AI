---
name: testing-review
description: Review code changes for missing tests, untested edge cases, missing negative/security tests and regression risk.
---

# Testing Review

## Required Context
Read `standards/testing-standards.md`.
Locate the tests for each changed module (`tests/`, `test_*.py`, `*_test.py`).
If the orchestrator supplied pytest results or coverage output, use them as evidence.

## Review Procedure
1. List the behaviors added or changed by the diff.
2. For each behavior, find the test(s) that exercise it; record "none found" explicitly.
3. Check validation edge cases: missing, malformed, oversized, wrong-type input (TEST-2).
4. Check negative tests for security-relevant behavior (TEST-3).
5. Check that external services are mocked and no credentials are needed (TEST-4).
6. For bug fixes, check for a regression test (TEST-5).
7. Check determinism (TEST-6).

## Finding Requirements
Use ID prefix `TST-###`. Provide: title, severity, confidence, category (Testing), file, lines
(of the untested code), evidence, impact, violated standard, recommended test cases
(concrete inputs and expected results), acceptance criteria.

## Restrictions
- Do not write or modify tests during a review; describe them.
- Do not run tests unless the human approved it for this session.
