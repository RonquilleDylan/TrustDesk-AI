# Historical Architecture Decisions

Record **approved** decisions here so reviewers can detect regressions against intentionally
implemented behavior. Use actual approved decisions and relevant Git history — do not invent policies.

Reviewers: only entries with `Status: APPROVED` are authoritative. `PROPOSED` entries may be
cited as context but not as a violated standard above Medium severity.

## Template

```
## ADR-NNN: <Title>
Status: PROPOSED | APPROVED (name, YYYY-MM-DD) | SUPERSEDED by ADR-MMM
Decision:
Reason:
Approved implementation: <file / function / commit SHA>
Review requirements:
- ...
```

---

## ADR-001: Ticket Creation Confirmation
Status: PROPOSED — example from the implementation guide; confirm with the team before approving.

Decision:
Require explicit user confirmation before creating a helpdesk ticket.

Reason:
Prevent accidental or unauthorized ticket creation.

Approved implementation:
To be filled in with the ticket creation Lambda once it exists in this repository.

Review requirements:
- Confirmation must be verified server-side.
- Tickets must not be created without confirmation.
- Existing behavior must not regress.
