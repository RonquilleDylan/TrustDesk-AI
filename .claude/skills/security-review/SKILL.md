---
name: security-review
description: Review source code changes for security vulnerabilities and organization security violations (hard CWE categories, OWASP ASVS, FastAPI configuration, tenant isolation, passkeys, authorization grants, audit hash chain, webhook HMAC, AI signals, secrets, input validation, injection, logging, AI-generated code risks).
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
1. Identify the trust boundaries: agent → API, employee → verification page (passkey), ticketing/telephony → webhook ingestion, API → directory, API → detectors/workers, policy engine → operation gateway → directory writes, API → database/Redis.
2. Identify external input sources (request bodies, path/query params, headers, webhook payloads, WebAuthn assertions, directory and ticketing responses, detector outputs, environment).
3. Trace input through relevant operations, across files if needed.
4. **Hard-category checklist** — record a result for each (checked / issue / not applicable):
   - SEC-H1 Input validation (CWE-20): schema-validated before use?
   - SEC-H2 Access control (CWE-284): authentication dependency on the router (SEC-A4) and an object-level permission check on every new route? Tenant derived only from the credential (SEC-M1)? No trust in client-supplied tenant, IDs, roles, risk scores or "verified"/"confirmed" flags?
   - SEC-H3 Data authenticity (CWE-345): tokens, signatures, webhooks verified, not just decoded?
   - SEC-H4 Type conversion (CWE-704): unchecked casts/parsing?
   - SEC-H5 Resource lifetime (CWE-672): use after close/release, missing cleanup?
   - SEC-H6 Business logic: can steps be skipped, repeated or reordered (e.g. ticket created twice or without confirmation)?
4a. **Product invariants** (`CLAUDE.md`): check each change against SEC-M* (tenant isolation), SEC-K* (passkeys,
    AI never proof), SEC-O* (deny by default, single-use grants, compare-and-set), SEC-U* (audit in the same
    transaction, append-only, hash chain, allowlisted detail), SEC-J* (webhook HMAC, freshness, tenant from
    integration, idempotency) and SEC-L* (detector states fail closed). For schema changes, check role grants,
    composite tenant foreign keys and triggers.
5. Evaluate secrets management (SEC-S*): hardcoded keys, tokens, passwords, connection strings.
6. Evaluate injection risks (SEC-I3): SQL (including dynamic SQL in migrations), shell, `eval`/`exec`, unsafe deserialization, and untrusted text reaching AI detectors or prompts (SEC-L3).
7. Evaluate logging, errors and data exposure (SEC-S3, SEC-W4, SEC-P*, SEC-E*).
8. Evaluate FastAPI app configuration (SEC-F1..F6: response models, CORS, debug and docs exposure, rate limits, proxy headers, header logging), secure defaults (SEC-C*) and infrastructure permissions (SEC-W1, SEC-W5).
9. Evaluate dependencies (SEC-D*): for every **new** dependency, check it is necessary, correctly named, pinned, and appears in `pip-audit` output if supplied (AIGEN-11).
9a. Evaluate CVE exposure (SEC-D1, SEC-D5..D10) when the change touches a dependency manifest, lockfile, Dockerfile, image reference or CI workflow, and on every full-repository review:
   - Read `reports/tool-output/pip-audit-*.json` and `trivy-*.json` / `grype-*.json` if present. Report each known vulnerability with its advisory ID, package, installed version and fixed version; rate it from the advisory severity and whether the vulnerable code is reachable from this codebase, and raise it one level on a security-critical path (SEC-D7). Never claim a CVE that is not in tool output or an advisory you can cite.
   - Flag version ranges instead of a hashed lockfile (SEC-D5), base images without a digest (SEC-D6), `uses:` lines on a tag instead of a commit SHA (SEC-D10), missing scheduled scans (SEC-D8), and ignore entries without owner, reason or expiry, or past their expiry (SEC-D9).
   - If the scanners were skipped (see `summary.txt`), say so under Review Limitations rather than reporting the dependencies as clean.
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
