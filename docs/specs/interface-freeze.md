# Interface freeze

Frozen shared interfaces, fakes and contract tests so every Sprint 1 story builds against the same seams.

## Source

S1-00, a story the team added to the Sprint 1 plan (not in the plan document; "pending team
ratification" in `GETTING_STARTED.md` section 4). Its only stated requirement is the "Done when"
line in `GETTING_STARTED.md` section 3. Depends on nothing outstanding. As-built spec.

## Requirements

**Interfaces and contracts**
- AC1: The shared interfaces are defined in one module, and each tenant-owned operation takes a tenant context first.
- AC2: Every interface has an in-memory fake and a shared contract test suite the fake passes.
- AC3: Every real implementation of an interface passes the same contract tests as its fake.

AC3 is not in the "Done when" line; it is the project rule in `AGENTS.md` ("new implementations
must pass the shared contract tests in `tests/contracts/`") and TEST-12.

## Decisions

| Decision | Why |
|----------|-----|
| Interfaces are `typing.Protocol` classes in `core/interfaces.py` | Structural typing lets fakes and real implementations stay independent of each other. |
| Changing a signature needs a PR reviewed by every dependent story owner | Stated in the module docstring; keeps parallel stories from breaking each other. |
| Cross-tenant records surface as `NotFound`, exactly like missing ones | Invariant 4; decided once at the interface so every implementation inherits it. |

## Design

### Reused

| Element | Location | Role |
|---------|----------|------|
| Interfaces | `core/interfaces.py` | `TicketRepository`, `VerificationRepository`, `AuditSink`, `TicketingAdapter`, `DirectoryProvider`, `PolicyEngine`, `SecretProvider`, `WebhookCredentialResolver` |
| Fakes | `tests/fakes.py` | In-memory implementations used by unit and API tests |
| Contract suites | `tests/contracts/*.py` | One `*Contract` class per interface; a subclass supplies `make()` |
| Contract runner | `tests/test_interface_contracts.py` | Subclasses binding each contract to a fake (and `FileSecretProvider`) |

### New

Nothing; as-built.

### Constraints

- `MAX_DIRECTORY_RESULTS = 25` is part of the frozen interface.

## Security

- Invariants touched: 2 (policy engine deny-by-default contract), 3 and 4 (tenant context first, cross-tenant is `NotFound`), 5 (`SecretProvider`).
- Security-critical path: yes (tenancy, repositories, policy engine, secret provider).
- Threat model / ADR: ADR-0001 (tenant model). No threat model yet (S1-15 not started).
- Negative tests: cross-tenant `NotFound` in `TicketRepositoryContract` / `VerificationRepositoryContract` (TEST-13); deny-by-default point checks in `PolicyEngineContract` (the exhaustive all-inputs loop is only in `TestAlwaysBlockedPolicyEngine`, and `Sprint1PolicyEngine` runs no contract; TEST-15 is not met); invalid and escaping secret refs in `SecretProviderContract`. These run only against the fakes until T3 is done.

## Tasks

- [x] **T1 - Freeze the interfaces** (partial: five more Protocols live outside `core/interfaces.py`; see the review report)
  - Do: Define every shared interface with its tenant-context and `NotFound` rules in docstrings.
  - Touches: `core/interfaces.py`, `core/models.py`, `core/tenancy.py`
  - Verify: `mypy` (strict) passes; `tests/test_core_units.py::test_tenant_context_requires_correlation_id`
  - Covers: AC1
- [x] **T2 - Fakes and contract suites** (partial: `WebhookCredentialResolver` and the extra Protocols have fakes but no contract suite)
  - Do: Write an in-memory fake and a contract suite per interface, and bind each fake to its suite.
  - Touches: `tests/fakes.py`, `tests/contracts/`, `tests/test_interface_contracts.py`
  - Verify: `pytest -q tests/test_interface_contracts.py`
  - Covers: AC2
- [ ] **T3 - (gap) Run the contracts against the real implementations**
  - Do: Add contract subclasses for `MockTicketingAdapter` and `Sprint1PolicyEngine` (unit), and for the PostgreSQL repositories, `PostgresAuditSink` and `PostgresDirectoryProvider` under `tests/integration/` (skipped without a database, like the other integration tests).
  - Touches: `tests/test_interface_contracts.py`, `tests/integration/`
  - Verify: `pytest -q tests/test_interface_contracts.py`; CI `database` job runs the integration subclasses.
  - Covers: AC3

## Out of scope

- New interfaces for Sprint 2 (WebAuthn, gateway, detectors).

## Open questions

- S1-00 and its criteria still need team ratification (`GETTING_STARTED.md` section 4).
