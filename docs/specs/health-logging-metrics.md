# Health, logging and metrics

Health checks, structured logs and metrics so administrators can find failures and troubleshoot.

## Source

S1-14 in the Sprint 1 plan (Winter 26-27, shared 2026-12-15). Backlog B-12, B-15, B-16. Depends
on S1-02 (stack) and S1-07 (API). As-built spec of a story that is **mostly not built**: the
health endpoint reports liveness and labels the mock adapter, and nothing else in the story
exists yet.

## Requirements

**Health** (S1-14.1, S1-14.2)
- AC1: The health endpoint reports database health.
- AC2: It reports Redis health.
- AC3: It reports each configured adapter's health and identifies mocked services.
- AC4: When a required service is unavailable, the endpoint identifies it and reports it as unavailable.

**Logging** (S1-14.3, S1-14.4)
- AC5: Log entries during a request follow a structured format and include the correlation ID.
- AC6: Secrets are excluded or redacted from logs, and raw request bodies are never logged.

**Metrics** (S1-14.5)
- AC7: A Prometheus endpoint exposes request counts.
- AC8: It exposes request latency.
- AC9: It exposes event ingestion outcomes.

## Decisions

| Decision | Why |
|----------|-----|
| The health endpoint is unauthenticated and returns component states only | Contract `getHealth`; no tenant data. |
| Existing log lines carry only reason codes, IDs and exception type names | Keeps secrets and bodies out of logs without a redaction filter. |

## Design

### Reused

| Element | Location | Role |
|---------|----------|------|
| Health route | `api/routes.py::get_health` | `{"status": "ok", "components": {"adapter:generic_rest": "mocked"}}`; docstring: "S1-14 adds database and Redis checks" |
| Loggers | `api/problems.py` (`trustdesk.api`), `integrations/ingestion.py` (`trustdesk.ingestion`) | stdlib `logging`, `key=value` messages with `correlation_id` on warnings and errors |
| Redaction | `core/redaction.py` | Available for log detail; not wired into logging |

### New

To be designed when the story is picked up (see the gap tasks).

### Constraints

- No logging configuration exists: uvicorn's defaults apply, so output is plain text, not structured.
- `/v1/metrics` is not in `docs/openapi.yaml`; contract first (ARCH-13) means adding it there before the route.

## Security

- Invariants touched: 5 (no secrets in logs), 2 (an unavailable dependency must show as unavailable, never as OK).
- Security-critical path: yes (app setup, logging of personal data).
- Threat model / ADR: not needed for health; a short ADR for the metrics library and label policy (no tenant IDs or user input as label values) when T4 starts.
- Negative tests: `tests/test_webhook_ingestion.py::test_secret_never_appears_in_logs_audit_or_response` (webhook path only). The gap tasks add the rest.

## Tasks

- [x] **T1 - Adapter health with mock labels**
  - Do: List each configured adapter in the health response, labeled `mocked` when `is_mock`.
  - Touches: `api/routes.py`
  - Verify: `tests/test_api.py::test_health_reports_mocked_adapter`
  - Covers: AC3
- [ ] **T2 - (gap) Database and Redis health, including unavailable**
  - Do: Add bounded-timeout checks for PostgreSQL (`SELECT 1` on the app login) and Redis (`PING`); report `ok` or `unavailable` per component and a non-ok overall status when a required one is down. Test with fakes that raise.
  - Touches: `api/routes.py`, `api/services.py`, `api/schemas.py`, `docs/openapi.yaml`, `tests/test_api.py`
  - Verify: `pytest -q tests/test_api.py -k health`; `python scripts/check_contract.py --strict`
  - Covers: AC1, AC2, AC4
- [ ] **T3 - (gap) Structured logging with correlation ID and redaction**
  - Do: Configure JSON log output at startup, add the request correlation ID to every record from a context variable, run record arguments through `core/redaction.py`, and never log bodies. Test by capturing a request's log records.
  - Touches: `api/main.py`, `api/problems.py`, new `core/logging.py`, `tests/`
  - Verify: a test parses each captured record as JSON, finds the response's correlation ID, and finds no planted secret.
  - Covers: AC5, AC6
- [ ] **T4 - (gap) Prometheus metrics**
  - Do: Add `/v1/metrics` to the contract, then request count and latency by route template and status, and ingestion outcome counts by reason. No tenant or user values as labels.
  - Touches: `docs/openapi.yaml`, `api/`, `integrations/ingestion.py`, `pyproject.toml`
  - Verify: a test scrapes the endpoint after a request and a webhook and finds the three metric families.
  - Covers: AC7, AC8, AC9

## Out of scope

- Dashboards and alerting.

## Open questions

- Should `/v1/metrics` be unauthenticated on an internal port, or require a token?
