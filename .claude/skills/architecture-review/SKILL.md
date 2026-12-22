---
name: architecture-review
description: Review code changes for design patterns, integration boundaries, reliability, performance and maintainability against the documented architecture and industry best practices.
---

# Architecture and Best-Practices Review

## Required Context
Read `standards/architecture.md` and `standards/historical-decisions.md`.
Inspect changed files plus the modules they import and are imported by.

## Review Procedure
1. Map the changed components and their dependencies (router → route → `Depends` → service → client).
2. Check layering and separation of concerns (ARCH-1, ARCH-2).
3. Check external call reliability: timeouts, retries, idempotency (ARCH-4, ARCH-5).
4. Check error-response consistency across routes and registered exception handlers (ARCH-6, CONV-E3).
5. Check performance and setup: shared clients created in `lifespan`, settings loaded once, unbounded work (ARCH-3, ARCH-7, ARCH-8).
5a. Check async correctness: no blocking I/O in `async def` routes or dependencies; long-running work off the request path (ARCH-11, ARCH-12).
6. Check maintainability: function size, complexity, coupling (ARCH-9).
6a. Check change spread: changes across many components should be split (ARCH-10, PROC-7).
6c. Check breaking-change impact: for every renamed, moved or removed route, function, event, config key, column or response field, find every consumer (other modules, scripts, tests, fixtures, `docs/openapi.yaml`, docs) and confirm it is updated (ARCH-13). Check new work on hot paths: unbounded queries, N+1 queries, calls added to request handling or app start.
6d. Check documentation and spec alignment: `docs/openapi.yaml`, any spec in `docs/specs/` and ADRs match the implementation; README, example config and runbooks are updated for changed endpoints and settings.
6b. Design disagreements that need debate are reported once as "needs design review / ADR", not argued line by line [R3.8].
7. Confirm that any design deviation is not covered by an APPROVED ADR.
8. Validate each finding against the file and line numbers.

## Finding Requirements
Use ID prefix `ARC-###`. Provide: title, severity, confidence, category (Architecture / Performance /
Maintainability), file, lines, evidence, impact, violated standard, remediation, acceptance criteria.

## Restrictions
- Prefer concrete, demonstrable risks over stylistic preferences.
- Do not modify application code.
