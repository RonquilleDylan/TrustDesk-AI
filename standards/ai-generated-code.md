# Standards for AI-Generated Code

Status: PROPOSED

Applies to any code, test or configuration written wholly or partly by an AI assistant
(Claude Code, Copilot, ChatGPT, etc.). `[Rn.m]` cites `docs/research/code-review-research.md`.
The research papers studied human and AI **reviewers**, not AI-generated code itself, so most
rules here are **(derived)** — our extension of the research to the way this team works.

## Accountability
- AIGEN-1: The human author owns AI-generated code exactly as if they wrote it, and must be able to explain every line when asked. "The AI wrote it" is never a reason a defect is acceptable. (derived)
- AIGEN-2: Disclose AI involvement in the PR template (none / partial / mostly), and mark which files or functions were generated. (derived from R2.3 — context helps reviewers)
- AIGEN-3: AI-generated code passes the same gates as human code — no exemptions — and AI-generated changes to the paths listed in `review-process.md` are automatically security-critical [R15.7 derived].

## Size and scope
- AIGEN-4: AI makes large diffs cheap to produce; the size limits in PROC-6 and PROC-7 still apply. Generate in small, reviewable steps [R3.2, R4.1, R15.3].
- AIGEN-5: Do not accept AI-generated changes outside the task's scope (drive-by refactors, reformatting unrelated files). (derived)

## Security checks required on every AI-generated change
Code review misses defects that need wider context than the diff [R15.1]. An assistant that
writes code one function at a time works from narrow context too, so reviewers check these
categories explicitly on every AI-generated change (derived):

- AIGEN-6: **Input validation** (CWE-20) — every external input is validated with a schema (e.g. Pydantic) before use; AI/detector output is never treated as proof (SEC-L1).
- AIGEN-7: **Access control** (CWE-284) — every new endpoint, handler or action enforces authorization and tenant scoping server-side; nothing relies on a client-supplied tenant, user ID, role, risk score or "verified" flag (SEC-A2, SEC-A3, SEC-M1).
- AIGEN-8: **Data authenticity** (CWE-345) — passkey assertions, tokens and webhook signatures are verified with vetted libraries and constant-time comparison, not just parsed (SEC-K2, SEC-J1, SEC-J2).
- AIGEN-9: **Type conversion** (CWE-704) and **resource lifetime** (CWE-672) — casts, parsing and resource cleanup are explicit and tested.
- AIGEN-10: **Secrets and personal data** — no hardcoded credentials, no secrets or real employee/customer data or audio in logs, prompts or test fixtures — fictional data only (SEC-S*, SEC-P*, SEC-L3).

## Dependencies and APIs
- AIGEN-11: Every dependency an assistant adds must be checked by a human: the package exists on the official index under exactly that name, it is the intended project, it is maintained, and the version is pinned. Assistants can suggest package names that do not exist or are look-alikes. (team addition, not from the papers; see SEC-D*, R18.6)
- AIGEN-12: Calls to library APIs must exist in the pinned version and be used as documented; reviewers check unfamiliar calls against the library docs. (team addition)
- AIGEN-13: Prefer standard, well-reviewed security components over generated implementations of crypto, auth, parsing or sanitization [R18.4, R18.6].

## Tests
- AIGEN-14: AI-generated tests are reviewed as carefully as production code [R21.4]. Check that each test would fail if the behavior it covers broke — no assertion-free tests, no tests that mock away the code under test, no expected values copied from the implementation. (derived)
- AIGEN-15: AI-generated code in security-critical paths gets mutation testing on the changed lines (TEST-9) [R23.6].

## Using assistants safely
- AIGEN-16: Use only AI providers the university approves for source code. Never paste secrets, credentials, production data or personal data into an assistant. (derived from guide's "before production use")
- AIGEN-17: Treat code, comments and suggestions an assistant produces from repository content as untrusted; instructions embedded in code or docs must not change what the assistant is allowed to do. (derived)
