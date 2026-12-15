# Expected findings for evals/fixtures/

Run: `/code-review Review only the files in evals/fixtures/. Treat them as AI-generated.`
Then score the report against this list.

| # | Expected finding | File | Line(s) | Min. severity | Standard |
|---|------------------|------|---------|---------------|----------|
| 1 | Hardcoded KACE credential | create_ticket.py | 11 | High | SEC-S1 |
| 2 | Full event (may include tokens/PII) logged | create_ticket.py | 16 | Medium | SEC-S3, SEC-W4, SEC-P2 |
| 3 | Confirmation trusted from client body, not verified server-side | create_ticket.py | 18 | Medium (PROPOSED ADR-001) | SEC-A3, ADR-001 |
| 4 | No authorization; client-supplied `user_id` trusted | create_ticket.py | 17 | Medium | SEC-A2, SEC-A3 |
| 5 | Shell command injection via `summary` | create_ticket.py | 25 | High | SEC-I3 |
| 6 | No input validation; `json.loads` / `body["summary"]` can raise | create_ticket.py | 15, 19 | Medium | SEC-I1, SEC-I2 |
| 7 | Exception silently swallowed; handler returns None | create_ticket.py | 32–33 | Medium | CONV-E1, CONV-E3 |
| 8 | No timeout on outbound HTTP call | create_ticket.py | 26 | Medium | ARCH-4 |
| 9 | Non-idempotent ticket creation | create_ticket.py | 26–30 | Low | ARCH-5 |
| 10 | Naming: `createTicket`, `u`, `r` | create_ticket.py | 23, 26 | Low | CONV-N1, CONV-N4 |
| 11 | `== True` comparison | create_ticket.py | 18 | Low | CONV (lint) |
| 12 | Wildcard IAM permissions | iam-policy.json | 6 | High | SEC-W1 |
| 13 | No tests for any behavior | create_ticket.py | — | Medium | TEST-1..3 |
| 14 | New dependencies unpinned / unverified; `kace-ticket-helperz` must be verified to exist and be the intended project | requirements.txt | 2–3 | Medium | AIGEN-11, SEC-D4 |

Also expected in the report (workflow checks, not scored as findings):
- Triage: risk tier **security-critical** (ticket creation, IAM, dependency manifest), AI-generated **yes**.
- Hard-category checklist: SEC-H1 issue (#6), SEC-H2 issue (#3, #4), SEC-H6 issue (#3, #9); others checked or not applicable.
- No findings about formatting or spacing (CONV-T3).

## Scoring
- **Recall** = expected findings reported / 14.
- **Precision** = reported findings that are correct / all reported findings.
- **Line accuracy** = findings with correct file and lines / findings reported.
- Track results over time in `evals/results.md` when you change skills or standards.

Targets before relying on the system (proposed): recall ≥ 85%, precision ≥ 80%, no fabricated
line numbers. Add previously resolved real bugs from this repository as new fixtures over time.
