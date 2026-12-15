---
name: testing-review
description: Review code changes for missing tests, untested edge cases, missing negative/security tests and regression risk.
---

# Testing Review

## Required Context
Read `standards/testing-standards.md` (and `standards/ai-generated-code.md` if tests were AI-generated).
Locate the tests for each changed module (`tests/`, `test_*.py`, `*_test.py`).
If the orchestrator supplied pytest results or coverage output, use them as evidence.

## Review Procedure
1. List the behaviors added or changed by the diff.
2. For each behavior, find the test(s) that exercise it; record "none found" explicitly.
3. Check validation edge cases: missing, malformed, oversized, wrong-type input (TEST-2).
4. Check negative tests for security-relevant behavior (TEST-3).
5. Check that external services are replaced via `app.dependency_overrides` and no credentials are needed (TEST-4), and that protected routes have 401/403 tests (TEST-11).
6. For bug fixes, check for a regression test (TEST-5).
7. Check determinism (TEST-6).
7a. For security-critical changes, check the invariant tests: contract tests for every implementation (TEST-12), cross-tenant 404 tests (TEST-13), concurrency tests for grants and audit appends (TEST-14), exhaustive deny-by-default policy tests (TEST-15), deliberate-break checks for database invariants (TEST-16), and audit-tamper tests (TEST-17).
8. Check the PR names the tests covering each change (TEST-7).
9. Check each test can actually fail (TEST-10): real assertions, code under test not mocked away,
   expected values not copied from the implementation. Apply strictly to AI-generated tests (AIGEN-14).
10. For the security-critical tier: check whether mutation testing results were supplied (TEST-9).
    If supplied, report surviving mutants in changed, covered lines only (max 7 per file, 1 per line).
    If not supplied, list "mutation testing not run" under Review Limitations and recommend it.

## Finding Requirements
Use ID prefix `TST-###`. Provide: title, severity, confidence, category (Testing), file, lines
(of the untested code), evidence, impact, violated standard, recommended test cases
(concrete inputs and expected results), acceptance criteria.

## Restrictions
- Do not write or modify tests during a review; describe them.
- Do not run tests unless the human approved it for this session.
