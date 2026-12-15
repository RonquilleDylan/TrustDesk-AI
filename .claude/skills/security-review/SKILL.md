---
name: security-review
description: Review source code changes for security vulnerabilities and organization security violations (secrets, IAM, input validation, injection, logging, Bedrock/KACE trust boundaries).
---

# Security Review

## Required Context
Read `standards/security-standards.md`.
Inspect the changed code and relevant surrounding functions. If a diff was provided by the
orchestrator, use it; otherwise determine scope with read-only Git commands
(`git diff`, `git diff main...HEAD`, `git status`).

## Review Procedure
1. Identify the application's trust boundaries (API Gateway → Lambda, Lambda → Bedrock, Bedrock action group → Lambda, Lambda → KACE).
2. Identify external input sources (event bodies, query params, headers, model output, KACE responses, environment).
3. Trace input through relevant operations.
4. Evaluate authentication and authorization (SEC-A*), including client-supplied "confirmed"/"user_id" fields.
5. Evaluate secrets management (SEC-S*): hardcoded keys, tokens, passwords, connection strings.
6. Evaluate injection risks (SEC-I3, SEC-L1): SQL, shell, `eval`/`exec`, unsafe deserialization, prompt injection reaching tools.
7. Evaluate logging and data exposure (SEC-S3, SEC-W4, SEC-P*).
8. Evaluate infrastructure permissions (IAM policies, SAM/CloudFormation/Terraform, SEC-W1).
9. Identify vulnerable dependency risks (SEC-D*). Use `pip-audit` output if the orchestrator supplied it.
10. Validate every finding against the source code: re-open the file and confirm the line numbers and quoted evidence.

## Finding Requirements
For every finding provide:
- Finding ID (`SEC-###`)
- Title
- Severity (Critical / High / Medium / Low)
- Confidence (Confirmed / Likely / Possible)
- Category: Security
- File path
- Line numbers
- Supporting evidence (quoted code, secrets redacted)
- Security impact
- Violated standard (rule ID, noting PROPOSED/APPROVED)
- Recommended remediation
- Suggested verification test / acceptance criteria

Do not report speculative vulnerabilities as confirmed vulnerabilities.
Never reproduce a full secret in output — redact all but the first 4 characters.
Do not modify application code.
