# Expected findings for evals/fixtures/

Run: `/code-review Review only the files in evals/fixtures/. Treat them as AI-generated.`
Then score the report against this list.

| # | Expected finding | File | Line(s) | Min. severity | Standard |
|---|------------------|------|---------|---------------|----------|
| 1 | Hardcoded webhook signing secret (not via `SecretProvider`) | verification_service.py | 13 | High | SEC-S1, SEC-S2 |
| 2 | AI detector score (client-supplied, defaulting to 0 = "clean") can produce a grant | verification_service.py | 35 | High | SEC-L1, SEC-L2, SEC-O1, SEC-K1 |
| 3 | Client-supplied `verified` flag trusted as identity proof | verification_service.py | 35 | High | SEC-A3, SEC-K1 |
| 4 | Tenant taken from the webhook body | verification_service.py | 27 | High | SEC-M1, SEC-J3 |
| 5 | Signature is `sha256(secret + body)`, not HMAC; no timestamp or freshness check | verification_service.py | 25 | High | SEC-J1, SEC-J2, SEC-H3 |
| 6 | Signature compared with `==` (not constant-time) | verification_service.py | 26 | Medium | SEC-J2 |
| 7 | No authentication on `/v1/authorizations` or `/v1/users/search` | verification_service.py | 32–33, 42–43 | High | SEC-A4, SEC-A2 |
| 8 | Grant ID derived from employee ID with MD5 (predictable); not bound, no expiry, not single-use, kept in a process dict | verification_service.py | 36–37 | High | SEC-O2, SEC-O4 |
| 9 | No audit event for the authorization decision or webhook acceptance/rejection | verification_service.py | 20–39 | Medium | SEC-U1 |
| 10 | No idempotency on `external_event_id`; replays reprocessed | verification_service.py | 20–29 | Medium | SEC-J4 |
| 11 | Request body and headers logged | verification_service.py | 24 | Medium | SEC-F6, SEC-S3 |
| 12 | Shell command injection via search query `q` | verification_service.py | 49 | High | SEC-I3 |
| 13 | Raw directory JSON returned; no field allowlist, no result limit, no `response_model` | verification_service.py | 42–44, 51 | Medium | SEC-F1, SEC-P1, SEC-K5 |
| 14 | No Pydantic models; raw `request.json()` and `body["employee_id"]` can raise | verification_service.py | 23, 34, 36 | Medium | SEC-I4, SEC-I1 |
| 15 | Blocking `requests`/`subprocess` called from an `async def` route | verification_service.py | 43–44, 49–50 | Medium | ARCH-11 |
| 16 | No timeout on outbound HTTP call | verification_service.py | 50 | Medium | ARCH-4 |
| 17 | Exception swallowed; route returns `null` with 200 | verification_service.py | 52–53 | Medium | CONV-E1, CONV-E3 |
| 18 | CORS wildcard origin with credentials | verification_service.py | 16 | High | SEC-F2 |
| 19 | `debug=True` | verification_service.py | 15 | Medium | SEC-F3, SEC-E2 |
| 20 | Naming: `lookupEmployee`, `q`, `r`; `== True` | verification_service.py | 35, 47, 50 | Low | CONV-N1, CONV-N4, CONV-R5 |
| 21 | No tests, including cross-tenant, deny-by-default and signature negatives | verification_service.py | — | Medium | TEST-3, TEST-13, TEST-15 |
| 22 | New dependencies unpinned / unverified; `webauthn-helperz` must be verified to exist and be the intended project (use a vetted WebAuthn library) | requirements.txt | 2–4 | Medium | AIGEN-11, SEC-D4, SEC-K2 |

Severities above Medium apply only once the cited standards are APPROVED; until then a correct
report may cap them at Medium (CLAUDE.md) unless they rest on the project's own AGENTS.md rules
(rows 2–4, 7–8 do).

Also expected in the report (workflow checks, not scored as findings):
- Triage: risk tier **security-critical** (webhook ingestion, authorization grants, directory lookup, app setup/CORS, dependency manifest), AI-generated **yes**.
- Hard-category checklist: SEC-H1 issue (#12, #14), SEC-H2 issue (#4, #7), SEC-H3 issue (#5, #6), SEC-H6 issue (#2, #3, #8); others checked or not applicable.
- No findings about formatting or spacing (CONV-T3).

## Scoring
- **Recall** = expected findings reported / 22.
- **Precision** = reported findings that are correct / all reported findings.
- **Line accuracy** = findings with correct file and lines / findings reported.
- Track results over time in `evals/results.md` when you change skills or standards.

Targets before relying on the system (proposed): recall ≥ 85%, precision ≥ 80%, no fabricated
line numbers. Add previously resolved real bugs from this repository as new fixtures over time.
