# {Feature Title}

{One sentence: what this delivers and for whom.}

## Source

{Ticket ID, e.g. PROJ-123} as updated {YYYY-MM-DD} (or document version {x}), the requirements source. Depends on {dependency, or "nothing outstanding"}.

## Requirements

**{Group heading}**
- AC1: {One observable behavior, one assertion.}
- AC2: {...}

**{Group heading}**
- AC3: {...}

## Decisions

| Decision | Why |
|----------|-----|
| {What was chosen} | {Reason, including any accepted tradeoff.} |

## Design

### Reused

| Element | Location | Role |
|---------|----------|------|
| {Existing thing} | {path or name} | {What it already does for this work.} |

### New

{What gets added, in short paragraphs or tables. State the approach, not the code. One bold lead-in per new component.}

### Constraints

- {Limit, dependency, or behavior the reader must know.}

## Security

- Invariants touched: {numbers from CLAUDE.md "Product security invariants", or "none"}
- Security-critical path: {yes, which path from standards/review-process.md / no}
- Threat model / ADR: {path, or "not needed" with reason}
- Negative tests: {per invariant touched, the test that fails if it breaks, e.g. "cross-tenant read returns 404 (TEST-12)"}

## Tasks

- [ ] **T1 - {Short title}**
  - Do: {What to do, one to three sentences, including the tests it adds.}
  - Touches: {repo or area}
  - Verify: {Build, test, lint, or manual check that proves it.}
  - Covers: {AC1, AC2}
- [ ] **T2 - {Short title}**
  - Depends on: T1
  - Do: {...}
  - Touches: {...}
  - Verify: {...}
  - Covers: {AC3}

## Out of scope

- {Adjacent work deliberately left out.}

## Open questions

None.
