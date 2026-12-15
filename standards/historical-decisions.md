# Historical Architecture Decisions

Record **approved** decisions here so reviewers can detect regressions against intentionally
implemented behavior. Use actual approved decisions and relevant Git history — do not invent policies.

Reviewers: only entries with `Status: APPROVED` are authoritative. `PROPOSED` entries may be
cited as context but not as a violated standard above Medium severity.

## ADR rules
Status: PROPOSED. `[Rn.m]` cites `docs/research/code-review-research.md`.

- ADR-R1: Architecture decisions are recorded as short Markdown ADRs in this file, written in the PR
  that makes the decision, so capturing them stays cheap [R6.1, R7.1].
- ADR-R2: A PR that changes an architectural decision must add a new ADR or supersede an existing
  one; reviewers block the merge otherwise [R8.4, PROC-17].
- ADR-R3: Decisions that affect only this repository live here. Decisions shared across systems
  (e.g. sponsor SSO, the ticketing-integration contract) name an owner and link to the central record [R8.2, R8.3].
- ADR-R4: Record decisions that are hard to reverse, security-relevant, or that a future reader
  would otherwise "fix" as a mistake. Do not record routine choices — avoid documenting too much
  or too little [R9.1, R8.1].
- ADR-R5: When code changes make an ADR outdated, update or supersede it in the same PR [R9.1].
- ADR-R6: Security-critical features record their threat model and security design decisions as an ADR (SEC-T1) [R18.4].

## Template

```
## ADR-NNN: <Title>
Status: PROPOSED | APPROVED (name, YYYY-MM-DD) | SUPERSEDED by ADR-MMM
Owner: <person or team responsible; required for cross-cutting decisions>
Scope: <this repository | shared — link to central record>
Decision:
Reason:
Approved implementation: <file / function / commit SHA>
Review requirements:
- ...
```

---

## Project ADR register

The product's architecture decisions live in `docs/adr/` (`ADR-NNNN-<slug>.md`), the location the
project scaffold and its CI structure check use. Reviewers read **both** the ADR rules above and every
ADR in `docs/adr/`. An ADR's `Status:` line decides whether it is authoritative (APPROVED/ACCEPTED with
who and when) or context only (Proposed).

Known at the time of writing (from the scaffold, not yet landed in this repository):
- ADR-0001 — Tenant model default and Sprint 1 vertical slice. Status is ambiguous ("ACCEPTED by delegation" vs "Decision (proposed)"); treat as PROPOSED until ratified.
- ADR-0002 — Migration tooling (Alembic running reviewed raw SQL). Proposed.

No decisions are recorded in this file itself; do not add product decisions here.
