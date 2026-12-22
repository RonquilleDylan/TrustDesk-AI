# Organization Coding Conventions

Status: PROPOSED — replace with the team's actual requirements.
`[Rn.m]` cites `docs/research/code-review-research.md`.

The research on formatting and style is weak and mixed [Part C]. The rule is: **pick a style,
enforce it with tools, and do not argue about it in review** [R11.3, R11.5, R13.1, R13.5].

## Enforced by tools — never a review comment
- CONV-T1: Code is formatted with `ruff format`; CI fails if `ruff format --check` fails. Formatting covers indentation, spacing around operators and breaking lines **before** binary operators [R12.1, R12.3, R11.3].
- CONV-T2: `ruff check` with the rule set in `pyproject.toml` runs in CI from day one [R13.5].
- CONV-T3: Reviewers (human and AI) do not comment on spacing, blank lines, indentation size or brace/line-break placement; these showed no significant readability effect [R10.2, R10.3, R11.5, PROC-12].

## Naming
- CONV-N1: Python functions and variables must use snake_case (language convention; stop debating) [R11.4].
- CONV-N2: Classes must use PascalCase.
- CONV-N3: Constants must use UPPER_CASE.
- CONV-N4: Identifiers are made of real words and describe their purpose (no single letters outside short loops/comprehensions) [R10.1]. Naming is among the most violated categories [R13.2].

## Readability (evidence-backed)
- CONV-R1: One statement per line [R10.1, R11.2, R12.2].
- CONV-R2: Use imports rather than fully qualified names in code [R10.1].
- CONV-R3: Store repeated sub-property references in a well-named variable (`ticket = payload.ticket`) [R10.1].
- CONV-R4: Line length: limit is **100** characters (current Ruff setting). The readability evidence supports 80 [R10.1, R10.4] — **open decision**, see `review-process.md`.
- CONV-R5: Compare to booleans the PEP 8 way (`if confirmed:` not `if confirmed == True:`) [R12.4].

## Code Quality
- CONV-Q1: Avoid duplicated logic; extract shared helpers.
- CONV-Q2: Avoid unnecessary dependencies.
- CONV-Q3: Separate business logic from the web layer (route functions stay thin; see ARCH-1).
- CONV-Q4: Public modules, classes and functions have docstrings stating purpose, inputs, outputs and errors; documentation completeness is the most violated category [R13.2]. Enforced by Ruff `D1` rules.
- CONV-Q5: Public functions have type hints.
- CONV-Q6: Order class members consistently: constants, class attributes, `__init__`, public methods, private methods [R13.4 derived].

## Human maintainability (team addition, from the team's portable pr-review skill; not from the papers)
The test for every rule here: can a teammate who did not write the code open the file, understand it
and change it confidently without an AI explaining it?
- CONV-M1: Comment-to-code ratio: no comments restating the code, no fact repeated in header, docstring and inline comment, no debugging history or design argument in comments (that belongs in the PR or ADR). Public functions get a short docstring (CONV-Q4), not a multi-paragraph one.
- CONV-M2: Proportionality: no machinery out of scale with the job (locking for a single-threaded path, abstractions for problems the current configuration does not have, far more lines than the outcome needs).
- CONV-M3: No dead-path code: defensive branches for cases the code says cannot happen, leftover diagnostics, values computed and never used. Fail-closed branches required by SEC-O1/SEC-L2 are not dead paths.
- CONV-M4: No AI-generated-code signals: over-documented trivial operations, names restating type or purpose, reinvented framework features, the same block copied between files (see AIGEN-1).
- Gate: any CONV-M finding makes the review recommendation at least `Changes requested`, whatever its severity. While this standard is PROPOSED, CONV-M findings are rated Medium (the cap in `CLAUDE.md`), not High.

## Error Handling
- CONV-E1: Never leave empty exception handlers (`except: pass`, or a broad `except Exception` without logging and re-raise or a deliberate response) [R13.3].
- CONV-E2: Use structured logging (JSON / key-value), not `print`.
- CONV-E3: Return consistent error responses (same shape and status-code conventions across routes; raise `HTTPException` or typed errors, see ARCH-6).

## Configuration
- CONV-C1: Do not hardcode environment-specific values (ARNs, URLs, account IDs, hostnames).
- CONV-C2: Store configuration in environment variables or parameter store.
- CONV-C3: Never commit credentials.

## Revisiting rules
- CONV-X1: Prefer rules supported by experiments, and revisit style rules with data (e.g. Ruff rules with a high `Not useful` rate in `evals/review-metrics.md`) [R12.5].
