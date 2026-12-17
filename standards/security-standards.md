# Security Standards

Status: PROPOSED — must be reconciled with the project's own non-negotiable rules (`AGENTS.md`,
SEC-M/K/O/U/J/L below mirror them), approved ADRs, and any sponsor or pilot-organization
requirements before production use.

TrustDesk AI is a help-desk **identity verification** platform: it verifies a caller's identity
(passkeys or approver review) before a help desk agent may perform a sensitive account operation
(password reset, MFA reset, account unlock, privileged recovery). A security defect here can let an
impersonator take over an account, so this standard is the strictest in the repository.
`[Rn.m]` cites `docs/research/code-review-research.md`.

## Scope and targets
- SEC-G1: Security requirements for the software and for the development process are written down here and kept current [R18.1].
- SEC-G2: Verification target: OWASP ASVS 5.0 **Level 2** for the whole product, **Level 3** for authentication, passkey verification, the policy engine, the operation gateway (grants) and audit modules [R19.1 derived]. Cite ASVS chapters (V1–V17) in findings where relevant [R19.3]; the requirement text itself has not yet been reviewed by the team.
- SEC-G3: The toolchain and the pass/fail criteria for security checks are defined in `scripts/run_static_analysis.sh` and CI, and any change to them is reviewed [R18.2].
- SEC-G4: Every security finding from a tool or review is triaged and recorded (fixed, accepted with reason, or false positive) — never silently dropped [R18.9, R18.10, R17.4].

## Hard categories — check explicitly on every review
Review misses defects that need wider context than the diff [R15.1]. Tools cover what they can
[R15.2]; reviewers (human and AI) must still check each of these on every relevant change:

| ID | Category | CWE | ASVS |
|----|----------|-----|------|
| SEC-H1 | Input validation | CWE-20 | V2 |
| SEC-H2 | Access control (incl. tenant isolation, SEC-M*) | CWE-284 | V8 |
| SEC-H3 | Data authenticity (passkey assertions, tokens, webhook HMAC, audit hash chain) | CWE-345 | V9, V10 |
| SEC-H4 | Type conversion | CWE-704 | V1, V2 |
| SEC-H5 | Use after release / resource lifetime | CWE-672 | V15 |
| SEC-H6 | Business logic flaws (deny-by-default, single-use grants, state transitions, AI-as-proof) | — | V2 |

Business logic and file handling are also rarely discussed in reviews [R17.3]; give them explicit attention (SEC-H6, ASVS V5).

## Authentication and Authorization (ASVS V6, V7, V8)
- SEC-A1: Enforce least privilege.
- SEC-A2: Validate authorization on protected operations (e.g. verification sessions, authorization requests, directory lookup, audit retrieval) and document the allowed roles (`help_desk_agent`, `security_approver`, `tenant_admin`, `auditor`) for every operation in `docs/openapi.yaml`.
- SEC-A3: Never trust client-provided security claims (tenant, actor, role, risk scores, "verified"/"confirmed" flags, allowed methods) without server-side verification.
- SEC-A4: Authentication is applied at router level (`APIRouter(dependencies=[Depends(...)])`) so new routes inherit it; per-route authorization checks (`Security(...)` scopes or an explicit permission dependency) cover object-level access. Unauthenticated routes are listed and justified. (derived)

## Input Validation (ASVS V1, V2, V4)
- SEC-I1: Validate all external inputs (request bodies, query and path parameters, headers, webhook payloads, WebAuthn assertions, directory and ticketing responses, detector outputs).
- SEC-I2: Reject malformed requests with a consistent error.
- SEC-I3: Prevent injection vulnerabilities (SQL, command, template, prompt injection into tool calls).
- SEC-I4: Route inputs are declared Pydantic models with types, length limits and allowed values; never read `await request.json()` and index into the dict. (derived)

## Secrets Management (ASVS V13)
- SEC-S1: Never hardcode API keys or passwords.
- SEC-S2: Read secrets only through the `SecretProvider` interface by `secret_ref` (file-based Docker secrets in development; the production store is an open decision in ADR-0001).
- SEC-S3: Never log credentials or access tokens.

## Secure configuration (ASVS V13)
- SEC-C1: Every security-relevant setting (CORS, TLS, debug mode, auth on/off, rate limits, cookie flags) has a documented secure default; insecure values need an explicit, reviewed override [R18.11].
- SEC-C2: Use the framework's and interpreter's security features; the approved configuration is recorded rather than left to defaults [R18.8].

## Cloud and Infrastructure
- SEC-W1: Avoid unnecessary wildcard cloud permissions (e.g. IAM `Action: "*"`, `Resource: "*"`); the app's service account gets only what it uses.
- SEC-W2: Encrypt sensitive data at rest and in transit (ASVS V11, V12).
- SEC-W3: Validate payloads from webhooks, queues and background jobs as strictly as HTTP requests.
- SEC-W4: Protect sensitive information in application logs and log aggregation services.
- SEC-W5: Infrastructure and configuration are stored as code with least-privilege access to the repository and environments [R18.3].

## Tenant isolation (ASVS V8) — AGENTS.md rules 3–4
- SEC-M1: The tenant comes only from the authenticated credential (agent token, integration key, verification-page token) — never from a header, body or query parameter. Client-supplied tenant fields are ignored.
- SEC-M2: Records in another tenant are reported exactly like missing records (`NotFound` → HTTP 404) and leak nothing, including through timing, counts or error text.
- SEC-M3: Every tenant-owned table, query, cache key, queue message and audit event carries `tenant_id`; references between tenant-owned rows use composite foreign keys that include `tenant_id`.
- SEC-M4: Tenant-owned operations without a valid `TenantContext` fail closed (`MissingTenantContext`); no unscoped query is ever issued.

## Identity verification and passkeys (ASVS V6, V9) — AGENTS.md rule 1
- SEC-K1: Identity is established only by a verified passkey (WebAuthn) assertion or an approver review. Ticket contents, caller-provided facts and AI signals are claims, never proof.
- SEC-K2: Assertions are verified with a vetted WebAuthn library: challenge (random, single-use, short-lived, bound server-side to tenant, identity, ticket and session), RP ID, origin, signature, user-verification flag, and that the credential belongs to the claimed identity and is not revoked.
- SEC-K3: `sign_count` regressions and cloned-authenticator signals are handled per a documented policy; synced vs device-bound passkeys are distinguished where policy requires it.
- SEC-K4: Credentials store public keys and metadata only. Enrollment and re-enrollment (bootstrap) follow an approved ADR; changing a user's credentials is itself a sensitive operation.
- SEC-K5: Directory lookup never auto-selects among ambiguous matches; a ticket/employee mismatch requires explicit, server-verified confirmation.

## Authorization grants and the operation gateway (ASVS V8) — AGENTS.md rules 2 and 7
- SEC-O1: Deny by default. Unknown, missing, uncertain or unavailable input never results in a grant; every decision carries reasons and the evaluated policy version.
- SEC-O2: A grant is bound to tenant, actor, target identity, operation, request hash, policy version and verification, expires quickly, and is consumed exactly once by an atomic conditional UPDATE (`… WHERE consumed_at IS NULL AND expires_at > now() AND request_hash = … AND actor = … RETURNING`).
- SEC-O3: The database enforces what the application promises: the application role cannot reset `consumed_at`, cannot rewrite evidence, approvals, policies, roles or credentials, and receives only explicit per-table (or per-column) privileges.
- SEC-O4: Identifiers that confer authority (grant, challenge, verification-page token) are generated with a CSPRNG and never derived from user data.
- SEC-O5: Status changes for sessions, operations and grants are compare-and-set transitions; terminal states (`cancelled`, `expired`, `failed`, consumed) can never be left.

## Audit integrity (ASVS V16) — AGENTS.md rule 6
- SEC-U1: Every state change and every rejection writes an audit event, in the same transaction as the change, under the request's correlation ID.
- SEC-U2: Audit records are append-only, enforced in the database for every role (trigger plus privileges).
- SEC-U3: Audit events form a per-tenant hash chain with a documented canonical encoding (SHA-256 via `hashlib`); appends are serialized per tenant so the chain cannot fork; a verifier detects modification, deletion and reordering.
- SEC-U4: Audit `detail` contains only allowlisted fields per event type, and passes redaction; secrets and raw request data never enter the audit log (it cannot be purged).

## Webhook and integration ingestion (ASVS V9, V10)
- SEC-J1: Inbound events are authenticated with HMAC-SHA256 (`hmac` module) over the timestamp and raw body, using a per-integration secret resolved through `SecretProvider`.
- SEC-J2: Signatures are compared with `hmac.compare_digest`; missing or stale timestamps (outside the freshness window) are rejected.
- SEC-J3: The integration is identified by its path or key ID; tenant and vendor are derived from that integration's record, never from the payload.
- SEC-J4: Events are idempotent on `(tenant, integration, external_event_id)`; a replay returns the original receipt. Rejected events are recorded so they cannot block a later genuine event.
- SEC-J5: Integrations and adapters report `is_mock`; mock components are always labeled as such in health output and the UI.

## AI signals: deepfake and social-engineering detection — AGENTS.md rule 1
- SEC-L1: AI and detector output is never identity proof and never produces a grant on its own; it may only raise risk or require step-up verification.
- SEC-L2: `unavailable` and `uncertain` detector states are never equivalent to `clean_signal` (fail closed); detector outages are visible in health and decisions.
- SEC-L3: No secrets, real personal data or real audio go into prompts, models, datasets or AI tools; only fictional or approved data (AGENTS.md data rules).

## FastAPI-specific (ASVS V4, V13, V14) (derived)
- SEC-F1: Every route declares a `response_model` (or return type) that lists exactly the fields to expose; never return ORM objects, raw dicts or upstream responses (e.g. directory or ticketing JSON) directly.
- SEC-F2: CORS lists explicit origins; never `allow_origins=["*"]` together with `allow_credentials=True`.
- SEC-F3: `FastAPI(debug=...)` is off in production; interactive docs (`/docs`, `/redoc`, `/openapi.json`) are disabled or behind authentication in production.
- SEC-F4: Authentication, challenge, assertion, directory-search and webhook endpoints are rate-limited, and request body size is bounded.
- SEC-F5: Behind a proxy, configure trusted hosts and forwarded headers explicitly (`TrustedHostMiddleware`, uvicorn `--forwarded-allow-ips`); never trust `X-Forwarded-For` from arbitrary clients.
- SEC-F6: Do not log raw request headers or bodies; they carry `Authorization` tokens, cookies and personal data (SEC-S3, SEC-P2).

## Data Privacy (ASVS V14)
- SEC-P1: Minimize collection and logging of employee and customer personal data (names, employee IDs, directory attributes, call metadata); directory responses return only approved fields with a result limit.
- SEC-P2: Redact personal data in logs and error messages.

## Logging and error handling (ASVS V16)
- SEC-E1: Security-relevant events (agent login, verification started/completed/failed, authorization decisions, grant consumption, directory lookups, admin and policy changes) are audited with who, what and when — without secrets or unnecessary personal data (see SEC-U*).
- SEC-E2: Error responses never expose stack traces, internal hostnames or secrets.

## Dependencies (ASVS V15)
- SEC-D1: Identify vulnerable dependencies (pip-audit for Python packages; Trivy or Grype for images and other ecosystems; see SEC-D5..D10).
- SEC-D2: Avoid unsupported packages.
- SEC-D3: Verify new dependencies are necessary.
- SEC-D4: Prefer well-secured, maintained components and keep verifying them over their life cycle [R18.6]. New dependencies follow AIGEN-11 whether or not an AI suggested them.

### CVE scanning (team addition, OWASP Top 10 A06 / ASVS V15; not from the papers)
- SEC-D5: Application dependencies are pinned to exact versions, with hashes, in a committed lockfile (for example `pip-compile --generate-hashes` or `uv export --format requirements-txt`). CVE scans audit that lockfile, never a fresh resolve of version ranges, so the scan sees what production installs. Review tooling scans pinned files only and never resolves unpinned requirements, because resolving builds and runs package code.
- SEC-D6: Container images are scanned for operating system and language CVEs (Trivy or Grype), and base images are pinned by digest (`FROM python:3.12-slim@sha256:...`), so a tag cannot change underneath a scan.
- SEC-D7: A known vulnerability rated Critical or High with a fixed version available blocks merge. Medium and Low get a tracked issue. Fix deadlines after disclosure: Critical 7 days, High 30 days, Medium 90 days (PROPOSED numbers; see open decisions). A vulnerable dependency on a security-critical path (WebAuthn, JWT or crypto libraries, FastAPI/Starlette, database drivers) is treated as one level more severe.
- SEC-D8: CVE scans also run on a schedule (at least daily) against the default branch and deployed images, and Dependabot (or Renovate) alerts and security updates are enabled; most CVEs are published against code nobody changed. New results follow the SEC-D7 deadlines.
- SEC-D9: Accepting a known vulnerability needs a recorded exception next to the ignore entry (`pip-audit --ignore-vuln`, `.trivyignore`, `.grype.yaml`): advisory ID, why it is acceptable (for example the vulnerable function is not reachable), owner, and an expiry date no more than 90 days out. Expired exceptions fail the gate. An exception is a security thread (PROC-15).
- SEC-D10: Third-party GitHub Actions are pinned to a full commit SHA with the version in a comment (`uses: actions/checkout@<sha> # v4.4.0`), and updated through Dependabot. Mutable tags let a compromised publisher change the code a pipeline runs (for example the March 2026 force-push of Trivy's action tags, GHSA-69fq-xp46-6x23).

## Threat modeling and design
- SEC-T1: Security-critical features get a short threat model and recorded security design decisions (an ADR) before implementation [R18.4, R18.5].
- SEC-T2: Use standard security features (framework auth, vetted crypto libraries) instead of custom ones [R18.4].

## After a vulnerability
- SEC-V1: Fix the root cause, search for the same pattern elsewhere, add a regression test, and update this standard or the review checklist so it does not recur [R18.12, R17.2].
