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
  (e.g. university SSO, KACE integration contract) name an owner and link to the central record [R8.2, R8.3].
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

## ADR-001: Ticket Creation Confirmation
Status: PROPOSED — example from the implementation guide; confirm with the team before approving.
Owner: TBD
Scope: this repository

Decision:
Require explicit user confirmation before creating a helpdesk ticket.

Reason:
Prevent accidental or unauthorized ticket creation.

Approved implementation:
To be filled in with the ticket creation route/service once it exists in this repository.

Review requirements:
- Confirmation must be verified server-side.
- Tickets must not be created without confirmation.
- Existing behavior must not regress.
