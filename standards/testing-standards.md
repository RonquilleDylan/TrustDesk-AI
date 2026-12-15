# Testing Standards

Status: PROPOSED

- TEST-1: Every new or changed behavior has at least one automated test (pytest).
- TEST-2: Input validation has tests for malformed, missing, oversized and wrong-type fields.
- TEST-3: Security-relevant behavior (authorization, confirmation before ticket creation) has negative tests.
- TEST-4: External services (KACE, Bedrock, AWS) are mocked; tests never require production credentials.
- TEST-5: Bug fixes include a regression test that fails without the fix.
- TEST-6: Tests are deterministic (no reliance on wall-clock time, network or ordering).
