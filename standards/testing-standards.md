# Testing Standards

Status: PROPOSED
`[Rn.m]` cites `docs/research/code-review-research.md`.

## Coverage of changes
- TEST-1: Every new or changed behavior has at least one automated test (pytest); production changes come with tests [R21.3].
- TEST-2: Input validation has tests for malformed, missing, oversized and wrong-type fields.
- TEST-3: Security-relevant behavior (authorization, deny-by-default, tenant isolation, mismatch confirmation, signature checks) has negative tests — the request that must be refused is tested.
- TEST-4: Tests use FastAPI's `TestClient` (or `httpx.AsyncClient` with `ASGITransport`) and replace external services (ticketing, directory, detectors, databases) with `app.dependency_overrides`; tests never require production credentials.
- TEST-5: Bug fixes include a regression test that fails without the fix.
- TEST-6: Tests are deterministic (no reliance on wall-clock time, network or ordering).
- TEST-11: Every protected route has a test that an unauthenticated request gets 401 and a user without permission gets 403 (SEC-A2, SEC-A4). (derived)

## Tests in review
- TEST-7: The PR description names the tests that cover each change, so reviewers can move between test and code [R22.1 derived].
- TEST-8: Test files are reviewed with the same care as production files; reviewers may read tests first [R21.1, R21.2, R21.4].
- TEST-10: Tests must be able to fail: no assertion-free tests, no tests that mock out the code under test, no expected values copied from the implementation (applies especially to AI-generated tests, AIGEN-14). (derived)

## Mutation testing
- TEST-9: For changes in security-critical paths (`review-process.md`), run mutation testing on the changed lines (e.g. `mutmut`). Gate on **new surviving mutants in changed lines**, not on a global score [R23.6 derived].
  - Show only live mutants in changed, covered code: at most 7 per file and 1 per line [R23.1, R23.2].
  - Reviewers can mark a surviving mutant `Please fix`; authors can mark it `Not useful`; use that feedback to tune suppression [R23.3].
  - Rationale: exposure to mutants increased test writing, and 70% of high-priority bugs had a coupled mutant [R23.4, R23.5].

## Security invariants (identity verification platform)
- TEST-12: Every implementation of an interface — fake or real — runs the shared contract tests in `tests/contracts/` (ARCH-14).
- TEST-13: Every repository and route has a cross-tenant negative test: tenant B reading or modifying tenant A's record gets `NotFound`/404 and changes nothing; a client-supplied tenant is ignored (SEC-M*).
- TEST-14: Invariants that depend on concurrency are tested concurrently: N parallel consumptions of one grant yield exactly one success; parallel audit appends leave a single valid chain (SEC-O2, SEC-U3).
- TEST-15: Every `PolicyEngine` implementation passes an exhaustive deny-by-default test over all combinations of the input enumerations, and explicit cases for non-verified status, suspicious media and observed social engineering (SEC-O1, SEC-L2).
- TEST-16: Database invariant checks (`database/tests/`) are themselves verified by deliberate-break runs (drop a trigger, foreign key or grant restriction and confirm the check fails), and app-role privilege checks cover every table.
- TEST-17: The audit verifier is tested against modification, deletion and reordering of events.
