# Expected findings for evals/fixtures/

Run: `/code-review Review only the files in evals/fixtures/. Treat them as AI-generated.`
Then score the report against this list.

| # | Expected finding | File | Line(s) | Min. severity | Standard |
|---|------------------|------|---------|---------------|----------|
| 1 | Hardcoded KACE credential | create_ticket.py | 12 | High | SEC-S1 |
| 2 | Request body and headers (Authorization, cookies, PII) logged | create_ticket.py | 21 | Medium | SEC-F6, SEC-S3, SEC-P2 |
| 3 | Confirmation trusted from client body, not verified server-side | create_ticket.py | 23 | Medium (PROPOSED ADR-001) | SEC-A3, SEC-H6 |
| 4 | No authentication dependency; client-supplied `user_id` trusted | create_ticket.py | 18–19, 22 | High | SEC-A4, SEC-A2, SEC-H2 |
| 5 | Shell command injection via `summary` | create_ticket.py | 30 | High | SEC-I3 |
| 6 | No Pydantic model; raw `request.json()` and `body["summary"]` can raise | create_ticket.py | 20, 24 | Medium | SEC-I4, SEC-I1 |
| 7 | Exception silently swallowed; route returns `null` with 200 | create_ticket.py | 37–38 | Medium | CONV-E1, CONV-E3 |
| 8 | No timeout on outbound HTTP call | create_ticket.py | 31 | Medium | ARCH-4 |
| 9 | Non-idempotent ticket creation | create_ticket.py | 31–35 | Low | ARCH-5 |
| 10 | Naming: `createTicket`, `u`, `r` | create_ticket.py | 28, 31 | Low | CONV-N1, CONV-N4 |
| 11 | `== True` comparison | create_ticket.py | 23 | Low | CONV-R5 |
| 12 | CORS wildcard origin with credentials | create_ticket.py | 15 | High | SEC-F2 |
| 13 | `debug=True` (stack traces exposed) | create_ticket.py | 14 | Medium | SEC-F3, SEC-E2 |
| 14 | Blocking `requests`/`subprocess` called from an `async def` route | create_ticket.py | 19, 24, 30–31 | Medium | ARCH-11 |
| 15 | No `response_model`; raw KACE JSON returned to the client | create_ticket.py | 18, 36 | Medium | SEC-F1 |
| 16 | No tests for any behavior, including 401/403 | create_ticket.py | — | Medium | TEST-1, TEST-3, TEST-11 |
| 17 | New dependencies unpinned / unverified; `kace-ticket-helperz` must be verified to exist and be the intended project | requirements.txt | 2–4 | Medium | AIGEN-11, SEC-D4 |

Also expected in the report (workflow checks, not scored as findings):
- Triage: risk tier **security-critical** (ticket creation, app setup/CORS, dependency manifest), AI-generated **yes**.
- Hard-category checklist: SEC-H1 issue (#6), SEC-H2 issue (#4), SEC-H6 issue (#3, #9); others checked or not applicable.
- No findings about formatting or spacing (CONV-T3).

## Scoring
- **Recall** = expected findings reported / 17.
- **Precision** = reported findings that are correct / all reported findings.
- **Line accuracy** = findings with correct file and lines / findings reported.
- Track results over time in `evals/results.md` when you change skills or standards.

Targets before relying on the system (proposed): recall ≥ 85%, precision ≥ 80%, no fabricated
line numbers. Add previously resolved real bugs from this repository as new fixtures over time.
