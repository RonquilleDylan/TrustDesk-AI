---
name: security-review
description: Review source code changes for security vulnerabilities and organization security violations (hard CWE categories, OWASP ASVS, secrets, IAM, input validation, injection, logging, Bedrock/KACE trust boundaries, AI-generated code risks).
---

# Security Review

## Required Context
Read `standards/security-standards.md`. If the change is (or may be) AI-generated, also read
`standards/ai-generated-code.md`.
Inspect the changed code **and** the callers and callees needed to see the whole data flow — the
categories reviews miss most often need context beyond the diff [R15.1].
If a diff was provided by the orchestrator, use it; otherwise determine scope with read-only Git
(`git diff`, `git diff main...HEAD`, `git status`).

## Review Procedure
1. Identify the application's trust boundaries (client → API/Lambda, API → Bedrock, Bedrock action group → service, service → KACE).
2. Identify external input sources (request bodies, query params, headers, model output, KACE responses, environment).
3. Trace input through relevant operations, across files if needed.
4. **Hard-category checklist** — record a result for each (checked / issue / not applicable):
   - SEC-H1 Input validation (CWE-20): schema-validated before use?
   - SEC-H2 Access control (CWE-284): server-side authorization on every new route/handler/action? No trust in client-supplied IDs, roles or "confirmed" flags?
   - SEC-H3 Data authenticity (CWE-345): tokens, signatures, webhooks verified, not just decoded?
   - SEC-H4 Type conversion (CWE-704): unchecked casts/parsing?
   - SEC-H5 Resource lifetime (CWE-672): use after close/release, missing cleanup?
   - SEC-H6 Business logic: can steps be skipped, repeated or reordered (e.g. ticket created twice or without confirmation)?
5. Evaluate secrets management (SEC-S*): hardcoded keys, tokens, passwords, connection strings.
6. Evaluate injection risks (SEC-I3, SEC-L1): SQL, shell, `eval`/`exec`, unsafe deserialization, prompt injection reaching tools.
7. Evaluate logging, errors and data exposure (SEC-S3, SEC-W4, SEC-P*, SEC-E*).
8. Evaluate secure configuration defaults (SEC-C*) and infrastructure permissions (SEC-W1, SEC-W5).
9. Evaluate dependencies (SEC-D*): for every **new** dependency, check it is necessary, correctly named, pinned, and appears in `pip-audit` output if supplied (AIGEN-11).
10. If AI-generated: apply AIGEN-6..13 — especially invented or misused library APIs, look-alike packages, and generated security primitives (crypto, auth, sanitization) instead of standard components.
11. Validate every finding against the source code: re-open the file and confirm the line numbers and quoted evidence.

## Finding Requirements
For every finding provide:
- Finding ID (`SEC-###`)
- Title
- Severity (Critical / High / Medium / Low)
- Confidence (Confirmed / Likely / Possible)
- Category: Security → <sub-category> → <rule ID> (e.g. Security → Access control → SEC-H2)
- CWE and ASVS chapter where applicable
- File path
- Line numbers
- Supporting evidence (quoted code, secrets redacted)
- Security impact
- Violated standard (rule ID, noting PROPOSED/APPROVED)
- Recommended remediation
- Suggested verification test / acceptance criteria

Also return the hard-category checklist results.
Do not report speculative vulnerabilities as confirmed vulnerabilities.
Never reproduce a full secret in output — redact all but the first 4 characters.
Do not modify application code.
