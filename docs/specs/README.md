# Sprint 1 specs

One spec per story, written with the `spec-creation` skill (`.claude/skills/spec-creation/`).

The specs for stories built before that workflow existed are **as-built**: they state the
story's acceptance criteria and map each one to the code and tests that satisfy it. A ticked
task is implemented and verified by the named check. An unticked task marked **(gap)** is work
the story still needs; it is a proposal for the team, not a commitment, and none of it was
implemented while writing these specs.

Source for every spec: *Sprint 1 Plan, Winter 26-27* (the team's Word document, as shared on
2026-12-15). Criteria are quoted from it with obvious copy errors noted under Open questions.
The team-added story S1-00 has no criteria in the plan; its spec uses the "Done when" line in
`GETTING_STARTED.md`.

| Story | Spec | Criteria met | Gaps |
|---|---|---|---|
| S1-00 Interface freeze | [interface-freeze.md](interface-freeze.md) | 2 of 3 | Real implementations do not run the shared contract tests |
| S1-01 Repository scaffold | [repository-scaffold.md](repository-scaffold.md) | 2 of 3 | Branch protection not in force (private repo on the Free plan) |
| S1-02 Local environment | [local-environment.md](local-environment.md) | 3 of 3 | None |
| S1-03 CI and security gates | [ci-security-gates.md](ci-security-gates.md) | 2 of 3 | Red checks do not block merges; no Trivy (deliberate); no secret-scanner test; `tests/` not secret-scanned |
| S1-04 Schema and migrations | [database-schema-migrations.md](database-schema-migrations.md) | 4 of 5 | Deviations from the approved draft not documented |
| S1-05 Tenant-scoped data access | [tenant-scoped-data-access.md](tenant-scoped-data-access.md) | 5 of 5 | None |
| S1-06 Audit hash chain | [audit-hash-chain.md](audit-hash-chain.md) | 5 of 5 | Tail truncation undetectable (known, checkpoint pending); audit login can write unallowlisted events |
| S1-07 API skeleton | [api-skeleton.md](api-skeleton.md) | unknown | Criteria not available; please paste them |
| S1-08 Secure webhook ingestion | [secure-webhook-ingestion.md](secure-webhook-ingestion.md) | 7 of 7 | None |
| S1-09 Mock ticketing adapter | [mock-ticketing-adapter.md](mock-ticketing-adapter.md) | 3 of 5 | fetch/update are stubs; simulation script has no scenario presets |
| S1-10 Directory lookup | [directory-identity-lookup.md](directory-identity-lookup.md) | 3 of 5 | No permission-denied test; Keycloak vs. AD not documented |
| S1-11 Verification sessions | [verification-sessions.md](verification-sessions.md) | unknown | Criteria not available; please paste them |
| S1-12 Deny-by-default authorization | [deny-by-default-authorization.md](deny-by-default-authorization.md) | 5 of 7 | Exhaustive and detector-state tests run on the fake engine, not the real one |
| S1-14 Health, logging, metrics | [health-logging-metrics.md](health-logging-metrics.md) | 1 of 5 | No DB/Redis health, structured logging or metrics |

Each group of stories was then reviewed with `/code-review` (with the independent verification
step) at `main` f8d6029. The reports list the findings that go beyond the gaps above:

- S1-00 to S1-03: [reports/review-2026-12-22-f8d6029-s1-00-03.md](../../reports/review-2026-12-22-f8d6029-s1-00-03.md)
- S1-04 to S1-06: [reports/review-2026-12-22-f8d6029-s1-04-06.md](../../reports/review-2026-12-22-f8d6029-s1-04-06.md)
- S1-07 to S1-09: [reports/review-2026-12-22-f8d6029-s1-07-09.md](../../reports/review-2026-12-22-f8d6029-s1-07-09.md)
- S1-10 to S1-12 and S1-14: [reports/review-2026-12-22-f8d6029-s1-10-14.md](../../reports/review-2026-12-22-f8d6029-s1-10-14.md)

Not started, so no as-built spec: S1-13 (dashboard; `frontend/` is empty), S1-15 (threat
model), S1-16 (demo company and scenario pack; only the seed exists), S1-17 (deepfake
evaluation plan). Write those specs with the `spec-creation` skill before the work starts.
