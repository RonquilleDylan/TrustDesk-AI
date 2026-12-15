# Review Process

Status: PROPOSED — derived from the research in `docs/research/code-review-research.md`.
`[Rn.m]` cites item n.m in that file. **(derived)** marks our adaptation, not a paper's finding.
Items under "Open decisions" need a team decision before approval.

## Goals
- PROC-1: Review has several goals: finding defects, improving code, spreading knowledge and shared ownership [R2.1, R3.7]. Review is **not** the main defect barrier — only ~14% of review comments concern defects [R2.2]; tools and tests carry that load.
- PROC-2: Security defects are rarely caught by ordinary review (~1% of comments) [R16.1]. Security therefore gets its own tier, tools and checklist (below and in `security-standards.md`).

## Before review (author)
- PROC-3: CI must be green before review is requested: formatter, linter, security scanners and tests [R1.5 derived, R3.6, R2.4].
- PROC-4: The PR description states what changed, why, which tests cover each change, the risk tier, and whether any part was AI-generated [R2.3, R4.4, R22.1 derived]. Use `.github/pull_request_template.md`.
- PROC-5: Authors annotate non-obvious parts of their own diff before requesting review [R4.4].
- PROC-6: Keep changes small. Aim for under 200 changed lines; over 400 lines is a hard flag that needs splitting or an explicit justification [R3.2, R4.1].
- PROC-7: Avoid changes that span many directories; the number of directories touched was the strongest predictor of missed security defects [R15.3]. Split cross-cutting changes.
- PROC-8: Design-level debate belongs in a design review or ADR before the code, not in the code review [R3.8].

## Risk tiers
Every PR is assigned a tier by the author and confirmed by `/code-review` (Stage 0).

| | Standard | Security-critical |
|---|---|---|
| Applies to | Everything else | Any change touching a path in "Security-critical paths" below, **or** any AI-generated change touching authentication, authorization, input validation, secrets, crypto or logging of personal data [R15.7] |
| Human approvals | 1, preferably someone who knows the files [R3.1, R2.5] | 2, including a code owner; all reviewers must sign off [R3.9, R16.3 initial evidence] |
| Process | Lightweight tool-assisted review | Inspection-style: checklist preparation, defects logged by type/severity, author fixes, a second person verifies every fix [R1.2, R1.3, R1.6, R1.7, R1.9] |
| Review time | — | Explicitly allotted; no rushed same-hour approvals [R15.4] |
| AI review | `/code-review` | `/code-review` + mandatory `/security-review` sign-off section |
| Extra testing | — | Mutation testing on changed lines (TEST-9) [R23.6] |

### Security-critical paths (derived — edit to match the real code)
- Authentication, agent/session tokens, passkey (WebAuthn) challenge and assertion handling, enrollment
- Tenancy (`core/tenancy.py`), repositories and anything that builds queries, cache keys or queue messages
- Policy engine, verification state machine, operation gateway and authorization grants (`gateway/`) [R19.1]
- Audit sink, hash chain, redaction (`audit/`, `core/redaction.py`)
- Webhook ingestion and adapters (`integrations/`), directory provider, secret provider
- AI detectors and anything that turns AI output into a decision input (`detection/`, `ai/`)
- Database migrations, role grants and schema checks (`database/`)
- App setup: middleware, CORS, exception handlers, settings and secrets loading, `api/main.py`
- CI workflows, Dockerfiles, compose files and infrastructure
- Dependency manifests (`pyproject.toml`, `requirements*.txt`, lockfiles)

## During review (reviewer)
- PROC-9: Read the PR description and tests first; reviewing tests first is allowed, not required [R21.1, R21.2].
- PROC-10: Review every file, including tests [R21.4].
- PROC-11: Limit pace and session length: under ~300 lines per hour and sessions of ~60 minutes (max 2 hours) [R4.2, R4.3, R1.4].
- PROC-12: Do not comment on anything the formatter or linter enforces; style comments displace substantive review [R2.4, R11.5].
- PROC-13: For security-critical PRs, use the checklist in `security-standards.md` (hard categories first), and log findings as major/minor and missing/wrong/extra [R1.6, R15.8].
- PROC-14: If a change is hard to understand, switch to a synchronous walkthrough instead of long comment threads [R2.6]. Watch tone [R3.8].

## Merge rules
- PROC-15: A PR may not merge while any thread labelled `security` is unresolved; every security concern needs a recorded response [R17.4, R17.5].
- PROC-16: An AI review never counts as an approval and never replaces the human review [R25.2, R26.3].
- PROC-17: A PR that changes an architectural decision must add or supersede an ADR (see `historical-decisions.md`) [R8.4].

## Turnaround and load
- PROC-18: Target first response within 1 business day; aim for hours on small PRs [R3.3 adapted].
- PROC-19: Balance review load; suggest the smallest reviewer set that satisfies ownership, favoring recent editors of the files [R3.5, R15.5]. Encourage mutual reviewing [R15.6].

## Measurement
- PROC-20: For security-critical reviews, record defects by type, severity and module, and time spent [R1.8]. Track in `evals/review-metrics.md`.
- PROC-21: When a defect escapes to production, record it, find the root cause, look for similar defects, and update the relevant standard or checklist [R18.12, R17.2].

## Open decisions (team to ratify)
- Reviewer count: 1 by default, 2 for security-critical (proposed above).
- Review size: aim small, 400 lines as a hard flag (proposed above).
- Review order: test-first allowed, not required (proposed above).
- Process weight: lightweight by default, inspection-style for security-critical (proposed above).
- Line length: 80 (readability evidence) vs 100 (current Ruff setting) — see `coding-conventions.md`.
