# Architecture and Best Practices

Status: PROPOSED — derived from the intended TrustDesk-AI design (Lambda + Bedrock + KACE).
Confirm against the real architecture once application code exists.
Design changes are agreed in a design review or ADR before the code review [R3.8, ADR-R2].

## Structure
- ARCH-1: Lambda handlers parse/validate the event, call a service layer, and format the response. No business logic in handlers.
- ARCH-2: External integrations (KACE, Bedrock) are wrapped in a single client module each, so they can be mocked in tests.
- ARCH-3: Configuration is loaded once per cold start, not per invocation.

## Reliability
- ARCH-4: Calls to external services have explicit timeouts and bounded retries.
- ARCH-5: Operations that create external records (tickets) are idempotent or guarded against duplicates.
- ARCH-6: Errors are mapped to a consistent response shape (see CONV-E3).

## Performance and maintainability
- ARCH-7: Reuse SDK clients across invocations (module-level initialization).
- ARCH-8: Avoid unbounded loops/pagination and unbounded payload sizes.
- ARCH-9: Keep functions small and single-purpose; flag functions over ~60 lines or deep nesting as maintainability risks (Low).
- ARCH-10: Keep changes within one component where possible; cross-directory changes hide defects from reviewers and should be split [R15.3, PROC-7].
