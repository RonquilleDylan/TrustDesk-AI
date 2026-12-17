# Organization Standards

These files define **what** code is evaluated against. The skills in `.claude/skills/` define
**how** a review is performed. Update a standard here without touching any skill.

Team priorities: **secure code** and a **review workflow that holds up for AI-generated code**.

## Sources
Rules cite `[Rn.m]` = item n.m in `docs/research/code-review-research.md` (summaries of peer-reviewed
studies, NIST SSDF and OWASP ASVS). **(derived)** marks our adaptation; "team addition" marks rules
not taken from the research. Several papers were read as abstract only — see that file.

## Approval status

Every rule set starts as **PROPOSED**. To approve a section, a human replaces `Status: PROPOSED`
with `Status: APPROVED (name, YYYY-MM-DD)`. Reviewers must not raise a finding above Medium when
it rests only on a PROPOSED rule.

| File | Scope | IDs | Status |
|------|-------|-----|--------|
| review-process.md | Risk tiers, PR size, author context, approvals, merge rules, metrics | PROC- | PROPOSED |
| ai-generated-code.md | Accountability, security checks, dependencies and tests for AI-written code | AIGEN- | PROPOSED |
| ai-review-policy.md | How the AI reviewer behaves and is measured | AIREV- | PROPOSED |
| security-standards.md | Hard CWE categories, ASVS targets, tenant isolation, passkeys, grants, audit chain, webhooks, AI signals, FastAPI, secrets, privacy, dependencies | SEC- | PROPOSED |
| coding-conventions.md | Tool-enforced style, naming, readability, quality, error handling, config | CONV- | PROPOSED |
| architecture.md | FastAPI structure, interfaces and contracts, transactions, state machines, execution model | ARCH- | PROPOSED |
| testing-standards.md | Test coverage, test review, mutation testing | TEST- | PROPOSED |
| historical-decisions.md | ADR rules; points to the project ADR register in `docs/adr/` | ADR-R | No approved ADRs yet |

## Open decisions for the team
Listed at the end of `review-process.md`: reviewer count, review size, test-first review,
process weight, and line length (80 vs 100).

CVE scanning (SEC-D5..D10) adds:
- Merge-gate threshold and fix deadlines (proposed: block Critical/High with a fix available;
  Critical 7, High 30, Medium 90 days), and whether unfixed Critical/High vulnerabilities also block.
- Image scanner: Trivy or Grype (the scripts support either).
- Whether `requirements-review.txt` (review tooling, not shipped) also moves to a hashed lockfile.
