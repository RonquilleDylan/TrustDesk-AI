# Organization Coding Conventions

Status: PROPOSED — starter conventions; replace with the team's actual requirements.

## Naming
- CONV-N1: Python functions and variables must use snake_case.
- CONV-N2: Classes must use PascalCase.
- CONV-N3: Constants must use UPPER_CASE.
- CONV-N4: Variables must have descriptive names (no single letters outside short loops/comprehensions).

## Code Quality
- CONV-Q1: Avoid duplicated logic; extract shared helpers.
- CONV-Q2: Avoid unnecessary dependencies.
- CONV-Q3: Separate business logic from infrastructure (Lambda handlers stay thin).
- CONV-Q4: Document complex functions (docstring stating purpose, inputs, outputs, errors).
- CONV-Q5: Public functions should have type hints.

## Error Handling
- CONV-E1: Do not silently suppress exceptions (`except: pass`, bare `except Exception` without logging/re-raise).
- CONV-E2: Use structured logging (JSON / key-value), not `print`.
- CONV-E3: Return consistent error responses (same shape and status-code conventions across handlers).

## Configuration
- CONV-C1: Do not hardcode environment-specific values (ARNs, URLs, account IDs, hostnames).
- CONV-C2: Store configuration in environment variables or parameter store.
- CONV-C3: Never commit credentials.

## Tooling
Ruff (configured in `pyproject.toml`) enforces the mechanical subset of these rules.
