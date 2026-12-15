# Architecture and Best Practices

Status: PROPOSED — TrustDesk AI is a FastAPI (Python 3.12) help-desk identity verification platform
with PostgreSQL, Redis, pluggable adapters (ticketing, directory, communication, authenticator, SIEM)
and AI detectors. Confirm against the real code and the project's ADRs in `docs/adr/`.
Design changes are agreed in a design review or ADR before the code review [R3.8, ADR-R2].

## Structure
- ARCH-1: Route functions (on an `APIRouter`) receive validated Pydantic models, call a service layer, and return a response model. No business logic in route functions.
- ARCH-2: Every integration and replaceable component (ticketing adapters, directory provider, detectors, policy engine, secret provider, repositories, audit sink) sits behind a Protocol in `core/interfaces.py` and is provided through `Depends(...)`, so tests can replace it with `app.dependency_overrides`.
- ARCH-3: Settings are loaded once (e.g. a cached `pydantic-settings` `BaseSettings`) and injected; never read `os.environ` inside request handling.
- ARCH-13: Contract first: `docs/openapi.yaml` changes before the code, and CI fails on drift between the contract and the generated spec.
- ARCH-14: Every implementation of an interface (fake or real) passes the shared contract tests in `tests/contracts/`; contract tests obtain parent records through fixture hooks so database-backed implementations can run them unchanged.
- ARCH-15: A state change and its audit event commit or roll back together (one unit of work / transaction per request), and the interfaces must make that expressible.

## Reliability
- ARCH-4: Calls to external services have explicit timeouts and bounded retries.
- ARCH-5: Operations that create external records or change state are idempotent or guarded against duplicates (idempotency keys, unique constraints, compare-and-set).
- ARCH-6: Errors are raised as typed exceptions (`core/errors.py`, including a conflict type for 409s) and mapped to one RFC 7807 Problem shape by registered exception handlers (see CONV-E3, SEC-E2).
- ARCH-16: Session, operation and grant status changes are compare-and-set transitions defined by an explicit state machine (see SEC-O5).

## Performance and maintainability
- ARCH-7: Reuse network clients: create one `httpx.AsyncClient` (or DB pool) in the app's `lifespan` and inject it; do not create a client per request.
- ARCH-8: Avoid unbounded work: list endpoints and interface methods are paginated with a maximum page size; request and upload sizes are bounded.
- ARCH-9: Keep functions small and single-purpose; flag functions over ~60 lines or deep nesting as maintainability risks (Low).
- ARCH-10: Keep changes within one component where possible; cross-directory changes hide defects from reviewers and should be split [R15.3, PROC-7].
- ARCH-11: One execution model, recorded in an ADR: either async interfaces with `async def` routes, or sync interfaces with `def` routes. Never call blocking I/O (`requests`, `time.sleep`, sync DB drivers, `subprocess`) inside `async def` routes or dependencies.
- ARCH-12: Long-running work (media analysis, deepfake detection, bulk directory sync) runs in a worker or task queue, not inline in the request; workers carry the tenant context in every message.
- ARCH-17: Adapters are tenant-scoped (they take a `TenantContext` or are created per tenant) and report `is_mock` and health.
