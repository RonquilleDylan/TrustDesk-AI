# TrustDesk AI: rules for developers and AI coding agents

These rules apply to everyone and every tool that touches this repository.

## Security rules (non-negotiable)
1. AI output is never identity proof. Identity is established only by a verified passkey assertion or approver review.
2. Deny by default. Unknown, missing, uncertain or unavailable input never results in an allow.
3. Tenant comes only from the authenticated credential. Never from a header, body or query parameter. Every table, query, cache key, queue message and audit event carries `tenant_id`.
4. Cross-tenant access returns 404 and leaks nothing.
5. No secrets in the repository, logs, tests or prompts. Reference them by `secret_ref` and read them through `SecretProvider`.
6. Every state change writes an audit event. Audit records are append-only.
7. Authorization grants are single-use and consumed atomically.

## Data rules
- Use fictional or approved data only. Never paste real organizational, employee, customer or sponsor data into AI tools or this repo.
- No real audio.

## Engineering rules
- Contract first: change `docs/openapi.yaml`, then the code. CI checks for drift.
- Every endpoint ships with tests, including at least one negative test.
- Code behind the interfaces in `core/interfaces.py`; new implementations must pass the shared contract tests in `tests/contracts/`.
- Do not install unreviewed third-party skills, plugins, MCP servers or GitHub Actions. Pin versions; pin Actions to a commit SHA when adding new ones.
- Read and understand AI-written code before committing it. You are responsible for it.
- Keep PRs small and link the story (S1-xx) and its acceptance criteria.

## Commands
- `pip install -e ".[dev]"`
- `ruff check . && ruff format --check . && mypy && pytest -q`
