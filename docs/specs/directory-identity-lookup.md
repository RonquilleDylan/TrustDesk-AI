# Seeded directory and identity lookup

Directory search through a standard interface so verification sessions bind to the right employee.

## Source

S1-10 in the Sprint 1 plan (Winter 26-27, shared 2026-12-15). Backlog B-01, B-10, B-14. Depends
on S1-00 (`DirectoryProvider`), S1-02 (seed) and S1-05. As-built spec.

## Requirements

**Search** (S1-10.1)
- AC1: An agent with directory permission searching for an existing employee gets the matching employee information.
- AC2: Each result contains an immutable directory identifier.
- AC3: The lookup is recorded in the audit log.

**Minimization** (S1-10.2)
- AC4: Only approved identity fields are returned.
- AC5: The number of results is limited.

**Permission** (S1-10.3)
- AC6: A user without directory permission is rejected and receives no employee information.

**Ambiguity** (S1-10.4)
- AC7: Multiple matches are all returned and none is selected automatically.

**Provider** (S1-10.5)
- AC8: Directory access goes through the `DirectoryProvider` interface, so a Keycloak provider can replace the seeded one in Sprint 2.
- AC9: Keycloak's differences from Active Directory are documented.

## Decisions

| Decision | Why |
|----------|-----|
| Results capped at `MAX_DIRECTORY_RESULTS = 25`, part of the frozen interface | AC5; caller limits are clamped to 1..25. |
| Search matches exact employee ID or a display-name substring, with LIKE wildcards escaped | A `%` or `_` query cannot enumerate the directory. |
| Lookup allowed for agent roles only (help desk agent, security approver, tenant admin) | Auditors read audit events, not the directory. |

## Design

### Reused

| Element | Location | Role |
|---------|----------|------|
| Interface | `core/interfaces.py::DirectoryProvider` | `search`, `get` |
| Provider | `database/repositories.py::PostgresDirectoryProvider` | Seeded `directory_identities` with an `enrolled` flag |
| Route | `api/routes.py::lookup_users`, `list_methods` | `require(ctx, AGENT_ROLES)`; audits `directory.searched` and `directory.methods_listed` |
| Methods | `database/repositories.py::PostgresAuthMethodReader` | Passkey labels only; public keys never returned |

### New

Nothing; as-built.

### Constraints

- The seeded directory is the Sprint 1 lab directory: 200 identities for tenant 1 and 5 for tenant 2 (`database/seed/seed.sql`), which meets the ~200 that S1-16.2 asks for.

## Security

- Invariants touched: 3 and 4 (tenant-scoped search; unknown or other-tenant user is 404), 1 (enrolled status is information, not proof).
- Security-critical path: yes (directory provider).
- Threat model / ADR: ADR-0001.
- Negative tests: `tests/test_api.py::test_list_methods_unknown_user_is_404`, `test_nul_in_directory_query_and_path_is_422`; `tests/integration/test_postgres.py::test_directory_search_escapes_wildcards_and_caps_results`. Missing: a role without permission is refused (AC6); see T3. `PostgresDirectoryProvider` does not run `DirectoryProviderContract` (TEST-12).

## Tasks

- [x] **T1 - Audited, minimized search**
  - Do: Search through `DirectoryProvider`, return only the approved fields with an immutable directory object ID, cap results and audit the lookup.
  - Touches: `api/routes.py`, `api/schemas.py`, `database/repositories.py`
  - Verify: `tests/test_api.py::test_directory_lookup_returns_minimized_fields_and_is_audited`; `tests/integration/test_postgres.py::test_directory_search_escapes_wildcards_and_caps_results`
  - Covers: AC1, AC2, AC3, AC4, AC5
- [x] **T2 - Return every candidate**
  - Do: Return all matches up to the cap and never pick one.
  - Touches: `database/repositories.py`, `core/interfaces.py`
  - Verify: `DirectoryProviderContract` (against the fake); `test_directory_search_escapes_wildcards_and_caps_results` (search "a" returns 25 candidates).
  - Covers: AC7
- [x] **T3 - Provider seam**
  - Do: Routes and the verification service depend only on `DirectoryProvider`.
  - Touches: `api/services.py`, `core/verifications.py`
  - Verify: `mypy`; the API harness runs with `InMemoryDirectoryProvider`.
  - Covers: AC8
- [ ] **T4 - (gap) Test the permission check**
  - Do: Add API tests that an auditor token gets 403 on `GET /v1/users` and `GET /v1/users/{id}/methods`, no employee data in the body, and that no token gets 401.
  - Touches: `tests/test_api.py`
  - Verify: `pytest -q tests/test_api.py -k directory`
  - Covers: AC6
- [ ] **T5 - (gap) Document Keycloak vs. Active Directory**
  - Do: Write a short note on the differences that matter to the Sprint 2 provider (immutable ID attribute, group and privilege-tier mapping, account status, search limits).
  - Touches: `docs/`
  - Verify: reviewed in its PR by the S1-10 owner.
  - Covers: AC9

## Out of scope

- The Keycloak provider itself (Sprint 2).

## Open questions

None.
