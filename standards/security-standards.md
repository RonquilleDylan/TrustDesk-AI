# Security Standards

Status: PROPOSED — must be reconciled with approved university data privacy requirements and
KACE-specific security requirements before production use.

## Authentication and Authorization
- SEC-A1: Enforce least privilege.
- SEC-A2: Validate authorization on protected operations (e.g. ticket creation, ticket lookup).
- SEC-A3: Never trust client-provided authorization claims (user IDs, roles, "confirmed" flags) without server-side verification.

## Input Validation
- SEC-I1: Validate all external inputs (API Gateway events, Bedrock action-group parameters, KACE responses).
- SEC-I2: Reject malformed requests with a consistent error.
- SEC-I3: Prevent injection vulnerabilities (SQL, command, template, prompt injection into tool calls).

## Secrets Management
- SEC-S1: Never hardcode API keys or passwords.
- SEC-S2: Use approved secret management services (AWS Secrets Manager / SSM Parameter Store SecureString).
- SEC-S3: Never log credentials or access tokens.

## AWS Security
- SEC-W1: Avoid unnecessary wildcard IAM permissions (`Action: "*"`, `Resource: "*"`).
- SEC-W2: Encrypt sensitive data at rest and in transit.
- SEC-W3: Validate Lambda invocation payloads.
- SEC-W4: Protect sensitive information in CloudWatch logs.

## Bedrock / LLM Security
- SEC-L1: Treat model output as untrusted input before it reaches an action group or KACE.
- SEC-L2: Action groups must enforce their own authorization and validation; do not rely on the prompt.
- SEC-L3: Do not place secrets or other users' data in prompts.

## Data Privacy
- SEC-P1: Minimize collection and logging of student/staff personal data (names, emails, IDs, FERPA-covered data).
- SEC-P2: Redact personal data in logs and error messages.

## Dependencies
- SEC-D1: Identify vulnerable dependencies (pip-audit).
- SEC-D2: Avoid unsupported packages.
- SEC-D3: Verify new dependencies are necessary.
