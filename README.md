# TrustDesk-AI

AI helpdesk chatbot (AWS Lambda, Amazon Bedrock, IAM, KACE ticketing), with a built-in
AI code review agent.

## AI code review

Run inside Claude Code from the repository root:

```
/code-review                                   # full review of current changes
/code-review Review the changes between main and HEAD.
/security-review                               # single-dimension reviews
```

Reports are written to `reports/`. The agent never modifies application code, approves or
merges — a human makes the final decision.

See [docs/code-review-system.md](docs/code-review-system.md) for install, configuration,
testing and extension. Standards are grounded in code review and secure-development research
([docs/research/code-review-research.md](docs/research/code-review-research.md)), with extra
rules for AI-generated code. They are **PROPOSED** and must be
approved by the team before they are relied on.
