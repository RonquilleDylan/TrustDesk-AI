# Security Standards

Status: PROPOSED — must be reconciled with approved university data privacy requirements and
KACE-specific security requirements before production use.
`[Rn.m]` cites `docs/research/code-review-research.md`.

## Scope and targets
- SEC-G1: Security requirements for the software and for the development process are written down here and kept current [R18.1].
- SEC-G2: Verification target: OWASP ASVS 5.0 **Level 2** for the whole product, **Level 3** for authentication, authorization, the verification gateway and audit modules [R19.1 derived]. Cite ASVS chapters (V1–V17) in findings where relevant [R19.3]; the requirement text itself has not yet been reviewed by the team.
- SEC-G3: The toolchain and the pass/fail criteria for security checks are defined in `scripts/run_static_analysis.sh` and CI, and any change to them is reviewed [R18.2].
- SEC-G4: Every security finding from a tool or review is triaged and recorded (fixed, accepted with reason, or false positive) — never silently dropped [R18.9, R18.10, R17.4].

## Hard categories — check explicitly on every review
Review misses defects that need wider context than the diff [R15.1]. Tools cover what they can
[R15.2]; reviewers (human and AI) must still check each of these on every relevant change:

| ID | Category | CWE | ASVS |
|----|----------|-----|------|
| SEC-H1 | Input validation | CWE-20 | V2 |
| SEC-H2 | Access control | CWE-284 | V8 |
| SEC-H3 | Data authenticity (signatures, tokens, webhooks) | CWE-345 | V9, V10 |
| SEC-H4 | Type conversion | CWE-704 | V1, V2 |
| SEC-H5 | Use after release / resource lifetime | CWE-672 | V15 |
| SEC-H6 | Business logic flaws | — | V2 |

Business logic and file handling are also rarely discussed in reviews [R17.3]; give them explicit attention (SEC-H6, ASVS V5).

## Authentication and Authorization (ASVS V6, V7, V8)
- SEC-A1: Enforce least privilege.
- SEC-A2: Validate authorization on protected operations (e.g. ticket creation, ticket lookup).
- SEC-A3: Never trust client-provided authorization claims (user IDs, roles, "confirmed" flags) without server-side verification.
- SEC-A4: Authentication is applied at router level (`APIRouter(dependencies=[Depends(...)])`) so new routes inherit it; per-route authorization checks (`Security(...)` scopes or an explicit permission dependency) cover object-level access. Unauthenticated routes are listed and justified. (derived)

## Input Validation (ASVS V1, V2, V4)
- SEC-I1: Validate all external inputs (request bodies, query and path parameters, headers, LLM tool-call arguments, KACE responses).
- SEC-I2: Reject malformed requests with a consistent error.
- SEC-I3: Prevent injection vulnerabilities (SQL, command, template, prompt injection into tool calls).
- SEC-I4: Route inputs are declared Pydantic models with types, length limits and allowed values; never read `await request.json()` and index into the dict. (derived)

## Secrets Management (ASVS V13)
- SEC-S1: Never hardcode API keys or passwords.
- SEC-S2: Use approved secret management services (AWS Secrets Manager / SSM Parameter Store SecureString).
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

## LLM / Chatbot Security
- SEC-L1: Treat model output as untrusted input before it reaches a tool call, a database or KACE.
- SEC-L2: Tools the model can call (e.g. create ticket) enforce their own authorization and validation for the end user; do not rely on the prompt.
- SEC-L3: Do not place secrets or other users' data in prompts.

## FastAPI-specific (ASVS V4, V13, V14) (derived)
- SEC-F1: Every route declares a `response_model` (or return type) that lists exactly the fields to expose; never return ORM objects, raw dicts or upstream responses (e.g. KACE JSON) directly.
- SEC-F2: CORS lists explicit origins; never `allow_origins=["*"]` together with `allow_credentials=True`.
- SEC-F3: `FastAPI(debug=...)` is off in production; interactive docs (`/docs`, `/redoc`, `/openapi.json`) are disabled or behind authentication in production.
- SEC-F4: Authentication, ticket-creation and chatbot endpoints are rate-limited, and request body size is bounded.
- SEC-F5: Behind a proxy, configure trusted hosts and forwarded headers explicitly (`TrustedHostMiddleware`, uvicorn `--forwarded-allow-ips`); never trust `X-Forwarded-For` from arbitrary clients.
- SEC-F6: Do not log raw request headers or bodies; they carry `Authorization` tokens, cookies and personal data (SEC-S3, SEC-P2).

## Data Privacy (ASVS V14)
- SEC-P1: Minimize collection and logging of student/staff personal data (names, emails, IDs, FERPA-covered data).
- SEC-P2: Redact personal data in logs and error messages.

## Logging and error handling (ASVS V16)
- SEC-E1: Security-relevant events (login, authorization failure, ticket creation, admin actions) are logged to the audit log with who, what and when — without secrets or unnecessary personal data.
- SEC-E2: Error responses never expose stack traces, internal hostnames or secrets.

## Dependencies (ASVS V15)
- SEC-D1: Identify vulnerable dependencies (pip-audit).
- SEC-D2: Avoid unsupported packages.
- SEC-D3: Verify new dependencies are necessary.
- SEC-D4: Prefer well-secured, maintained components and keep verifying them over their life cycle [R18.6]. New dependencies follow AIGEN-11 whether or not an AI suggested them.

## Threat modeling and design
- SEC-T1: Security-critical features get a short threat model and recorded security design decisions (an ADR) before implementation [R18.4, R18.5].
- SEC-T2: Use standard security features (framework auth, vetted crypto libraries) instead of custom ones [R18.4].

## After a vulnerability
- SEC-V1: Fix the root cause, search for the same pattern elsewhere, add a regression test, and update this standard or the review checklist so it does not recur [R18.12, R17.2].
