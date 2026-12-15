# Architecture and Best Practices

Status: PROPOSED — TrustDesk-AI is a FastAPI application (Python 3.12). Integrations named here
(KACE ticketing, an LLM provider) come from the project brief; confirm against the real code.
Design changes are agreed in a design review or ADR before the code review [R3.8, ADR-R2].

## Structure
- ARCH-1: Route functions (on an `APIRouter`) receive validated Pydantic models, call a service layer, and return a response model. No business logic in route functions.
- ARCH-2: External integrations (KACE, the LLM provider, databases) are wrapped in one client module each and provided through `Depends(...)`, so tests can replace them with `app.dependency_overrides`.
- ARCH-3: Settings are loaded once (e.g. a cached `pydantic-settings` `BaseSettings`) and injected; never read `os.environ` inside request handling.

## Reliability
- ARCH-4: Calls to external services have explicit timeouts and bounded retries.
- ARCH-5: Operations that create external records (tickets) are idempotent or guarded against duplicates (e.g. an idempotency key).
- ARCH-6: Errors are raised as typed exceptions and mapped to one response shape by registered exception handlers (see CONV-E3, SEC-E2).

## Performance and maintainability
- ARCH-7: Reuse network clients: create one `httpx.AsyncClient` (or DB pool) in the app's `lifespan` and inject it; do not create a client per request.
- ARCH-8: Avoid unbounded work: list endpoints are paginated with a maximum page size; request and upload sizes are bounded.
- ARCH-9: Keep functions small and single-purpose; flag functions over ~60 lines or deep nesting as maintainability risks (Low).
- ARCH-10: Keep changes within one component where possible; cross-directory changes hide defects from reviewers and should be split [R15.3, PROC-7].
- ARCH-11: No blocking I/O inside `async def` routes or dependencies (`requests`, `time.sleep`, sync DB drivers, `subprocess`). Use async clients, or declare the route with `def` so FastAPI runs it in a thread pool.
- ARCH-12: Long-running work (LLM calls that may exceed request timeouts, bulk ticket sync) runs in a background worker or task queue, not inline in the request, unless streamed deliberately.
