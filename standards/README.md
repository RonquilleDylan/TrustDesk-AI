# Organization Standards

These files define **what** code is evaluated against. The skills in `.claude/skills/` define
**how** a review is performed. Update a standard here without touching any skill.

## Approval status

Every rule set starts as **PROPOSED**: a starter derived from the implementation guide and
general industry practice, not from an approved Louisiana Tech / team policy.

To approve a section, a human reviewer replaces `Status: PROPOSED` with
`Status: APPROVED (name, YYYY-MM-DD)`. Reviewers must not raise a finding above Medium when it
rests only on a PROPOSED rule.

| File | Scope | Status |
|------|-------|--------|
| coding-conventions.md | Naming, quality, error handling, configuration | PROPOSED |
| security-standards.md | AuthN/Z, input validation, secrets, AWS, dependencies, privacy | PROPOSED |
| architecture.md | Lambda/Bedrock/KACE design patterns | PROPOSED |
| testing-standards.md | Test coverage and edge cases | PROPOSED |
| historical-decisions.md | Approved architecture decisions (ADRs) | No approved ADRs yet |
