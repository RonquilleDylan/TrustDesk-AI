# Mock ticketing adapter

A vendor-neutral mock adapter so TrustDesk AI can process tickets without a real ticketing system.

## Source

S1-09 in the Sprint 1 plan (Winter 26-27, shared 2026-12-15). Backlog B-08, B-09. Depends on
S1-00 (`TicketingAdapter` interface) and S1-08 (ingestion). As-built spec.

## Requirements

**Normalization** (S1-09.1, S1-09.4)
- AC1: A synthetic ticket is converted into the approved internal ticket schema and can be consumed by TrustDesk.
- AC2: A ticket with missing or unmapped required fields is rejected with a descriptive reason that is recorded.

**Interface coverage** (S1-09.2)
- AC3: The adapter supports fetching tickets.
- AC4: The adapter supports normalizing ticket information and ingesting ticket events.
- AC5: The adapter supports updating ticket statuses.
- AC6: The adapter reports its health.

**Simulation** (S1-09.3)
- AC7: An event simulation script can submit a signed legitimate reset request.
- AC8: The script can submit a wrong-employee request.
- AC9: The script can submit a duplicate webhook event.

**Labeling** (S1-09.5)
- AC10: Adapter health and the dashboard identify the adapter as a mock, never as a production integration.

## Decisions

| Decision | Why |
|----------|-----|
| The mock keeps no ticket store, so `fetch_ticket` and `update_status` raise `NotFound` | A process-wide ticket cache would be shared across tenants (`tests/test_webhook_ingestion.py::test_mock_adapter_keeps_no_ticket_cache`). Tickets live in the tenant-scoped `tickets` table. |
| Normalization rejects non-strings, over-long fields, control characters and naive timestamps | Same input rules as the API (ADR-0004 decision 5). |

## Design

### Reused

| Element | Location | Role |
|---------|----------|------|
| Adapter | `integrations/mock_ticketing.py` | `MockTicketingAdapter` (`vendor = "generic_rest"`, `is_mock = True`) |
| Ingestion | `integrations/ingestion.py` | Calls `normalize()` and audits rejections with their reason |
| Sender | `scripts/send_signed_event.py` | `--ticket`, `--employee`, `--operation`, `--event-id` |
| Health | `api/routes.py::get_health` | Reports `adapter:generic_rest: mocked` |

### New

Nothing; as-built.

### Constraints

- The dashboard does not exist yet (S1-13), so AC10 is met for health only.

## Security

- Invariants touched: 2 (unmapped input is rejected), 3 (no cross-tenant cache).
- Security-critical path: yes (adapters).
- Threat model / ADR: ADR-0003.
- Negative tests: `tests/test_webhook_ingestion.py::test_malformed_event_is_rejected_without_ticket_and_audited`, `test_nul_or_lone_surrogate_is_rejected_and_audited` (stopped by ingestion before `normalize()`, so the adapter's own control-character rule is untested), `test_mock_adapter_keeps_no_ticket_cache`. `MockTicketingAdapter` does not run `TicketingAdapterContract` (TEST-12); see `interface-freeze.md` T3.

## Tasks

- [x] **T1 - Normalize and reject**
  - Do: Map the `generic_rest` payload to `NormalizedEvent`; raise `InvalidEvent` with a safe reason that ingestion audits.
  - Touches: `integrations/mock_ticketing.py`, `integrations/ingestion.py`
  - Verify: `pytest -q tests/test_webhook_ingestion.py -k "valid_signed or malformed or nul"`
  - Covers: AC1, AC2, AC4
- [x] **T2 - Health with mock label**
  - Do: `health()` returns OK with `is_mock = True`; the health endpoint shows it as `mocked`.
  - Touches: `integrations/mock_ticketing.py`, `api/routes.py`
  - Verify: `tests/test_api.py::test_health_reports_mocked_adapter`
  - Covers: AC6, AC10
- [ ] **T3 - (gap) Tenant-scoped fetch and status update**
  - Do: Decide whether S1-09.2 needs working `fetch_ticket` and `update_status`. If so, back them with a tenant-scoped store (the interface methods take no tenant context today, so this needs an interface change reviewed by the S1-00 owners); if not, reword AC3 and AC5 to "raises NotFound for an unknown ticket".
  - Touches: `core/interfaces.py`, `integrations/mock_ticketing.py`, `tests/contracts/adapter_directory.py`
  - Verify: `TicketingAdapterContract` run against `MockTicketingAdapter`.
  - Covers: AC3, AC5
- [ ] **T4 - (gap) Scenario presets in the simulation script**
  - Do: Add `--scenario legitimate|wrong-employee|duplicate` to `scripts/send_signed_event.py`, where wrong-employee sends a ticket claiming one employee for a verification requested on another, and duplicate resends the same event ID.
  - Touches: `scripts/send_signed_event.py`
  - Verify: against the local stack, the three scenarios return 202, a 409 on the follow-up verification, and 200 with the original receipt.
  - Covers: AC7, AC8, AC9

## Out of scope

- The dashboard label (S1-13).

## Open questions

- S1-09.1 ends with "And ingesting ticket events", which belongs to S1-09.2. Treated as part of AC4.
- Today AC7 to AC9 are possible with the script's flags (`--employee`, `--event-id`) but not as named scenarios. Confirm whether flags are enough (then T4 is optional).
