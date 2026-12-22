---
name: code-changes
description: Read before writing or modifying source code in any repository. Defines how to find and follow the team's conventions, scope and blast-radius discipline, testing, comments and documentation, safe verification, task pacing, and the completion gate.
---

# Code Change Standards

Standards for writing, modifying, and delivering code in any stack.

## 0. TrustDesk AI specifics (read first)

In this project the generic rules below are refined by:

- **Product security invariants** in `CLAUDE.md`. They win over every other rule here. A change that would break one stops and goes back to the user.
- **The team's standards:** `standards/coding-conventions.md`, `standards/security-standards.md`, `standards/architecture.md`, `standards/testing-standards.md` and `standards/ai-generated-code.md`. Code you write is AI-generated code: AIGEN-1..15 apply to it, and the author discloses it in the PR template (AIGEN-2).
- **Security-critical paths** (`standards/review-process.md`): changes there need the negative tests in TEST-12..17 in the same task, and new dependencies follow AIGEN-11 and SEC-D5 (pinned, hashed, audited).
- **Team workflow settings** in `CLAUDE.md`: pre-PR checks, PR target branch and git policy.
- Never edit files under `reports/` or `evals/fixtures/` as part of a code change; the fixture is intentionally insecure test data for the review evals.

## 1. Find the team's conventions first

Before the first edit in a repository, learn its rules from the project rather than from habit:

- `CLAUDE.md` (root and nested), `CONTRIBUTING.md`, `README`, any `docs/` page on conventions or architecture, and `.claude/rules/` if present.
- Tool configs: formatter, linter, type checker, `.editorconfig`, pre-commit hooks, and CI workflows (they show which checks actually gate a merge).
- The surrounding code: how neighboring files name things, handle errors, log, structure tests, and organize imports.

**Precedence when sources disagree:** tool output (formatter, linter, type checker), then the team's written standard (most specific page first, for example a framework page over a general language page), then the style of the file being edited. When the written standard is silent, match the surrounding code. When the file uses an older style the standard replaces, new and changed lines follow the standard; untouched legacy code stays as it is.

If the project has no written standard, say so once and follow the existing code.

## 2. Principles for every change

- **KISS:** the simplest code that solves the task. Prefer plain functions, the standard library, and framework features over clever constructs or new dependencies.
- **DRY:** search for an existing helper, component, constant, or query before writing one. Extract on the third repetition. Do not paste the same block into both branches of a conditional; run it once and branch only on what differs. Do not re-implement something the app already handles globally (error handler, auth layer, request interceptor, accessibility overrides). Two similar blocks that change for different reasons are not duplication.
- **YAGNI:** build what the task asks for. No unused parameters, options, flags, or extension points "for later".
- **Leave it cleaner, scoped:** tidying is in scope only for lines the change already edits and the block around them, in files already in the diff (a misleading name, a missing comment, an import the change orphaned). Out of scope: untouched files, migrating a legacy pattern across the codebase, reformatting whole files, and renaming anything deployed or external (database columns, API fields, cloud resource names, public package exports). Propose wider cleanup as its own task.
- **Robustness:** small single-purpose units. Handle empty, null, error, loading, permission-denied, and large-input cases that fall inside the task's scope (paginate lists, avoid N+1 queries).
- **Evidence:** a summary says what ran and what passed. A check that ran against nothing is not a pass, and zero tests run is a failure. Never loosen a test, lint rule, or check to make it pass; if one must change, say so and why.

**Errors and logging:** catch only where you can retry, fall back, or return a clear error. Catch the most specific exception type; catch broad exceptions only at a boundary, and log them there. Use the project's logger, not print statements or stray console output. Never log secrets, tokens, cookies, full request bodies, or personal data; log identifiers.

**Config and dependencies:** configuration comes from the project's existing mechanism (environment variables, config files, a secrets manager). Add every new setting to the project's example or template config with a placeholder and a one-line comment. A new dependency needs a stated reason; follow the project's pinning and lockfile practice, and run its vulnerability audit when adding or upgrading one.

**Security:** validate input on the server side, use parameterized queries or the ORM, put every endpoint behind the existing auth and permission checks, never build HTML, SQL, or shell commands from unescaped strings, and never commit secrets.

## 3. Keep source files ASCII (default)

Unless the team's standard says otherwise, write source in plain ASCII: comments, string literals, test names, and identifiers. Use `-` for dashes, straight quotes, and `...` for an ellipsis.

**Why:** smart punctuation (em dash, en dash, curly quotes, the ellipsis character) is valid UTF-8 until an encoding-naive tool reads the file as a legacy codepage and re-saves it. Each round trip turns one character into a growing run of mojibake, usually in comments and test titles where reviewers miss it. ASCII bytes survive any codepage round trip.

- When a non-ASCII character is genuinely required (an i18n string, a Unicode test case), write it as an escape sequence (`'\u2014'`) so intent is explicit.
- Content files where Unicode is the point (translations, data fixtures) are exempt.
- If the repo has a guard for this, never weaken or bypass it.
- Before handing off, scan the diff: `git diff | grep -nP '[^\x00-\x7F]'`.

A team that does not want this rule can delete this section.

## 4. Verify without side effects

When checking that a script parses or an import path resolves, never execute the script or import the module. Many scripts do work at load time: API calls, file writes, database writes, reading `.env` and connecting to a real environment.

- Safe: syntax-only checks (`node --check file.js`, `python -m py_compile file.py`, `bash -n script.sh`), resolution without loading (`node -e "require.resolve('./path')"`), type checkers, linters, or reading the file.
- Unsafe: running the file, or importing it to "see if it loads".

## 5. Gather context before changing anything

- Search for existing code that already solves the problem, and for every caller of what you will change.
- Find the tests that cover the area.
- Confirm imports and dependencies exist in this project, at the versions you assume.
- Check current documentation for libraries when behavior may have changed between versions.
- After editing, run the project's diagnostics (type check, lint) to catch problems immediately.

## 6. Scope and blast radius

Before starting, identify the files and systems the change affects and say so. Flag a "small" change with a wide blast radius: renaming a shared utility, changing an API contract or schema, editing a base component, a migration, a config every environment reads.

When the scope turns out larger than expected, pause and explain ("this touches N files across M areas, because ..."), offer a phased approach, and call out the risky parts.

## 7. Tests

When the project has tests, they are part of the change, not an afterthought:

- A bug fix ships with a test that would have caught it.
- New logic in a utility, service, or model gets a unit test.
- A new or changed user-facing flow adds or extends an end-to-end or integration test, if the project has that layer.
- Update tests whose assumptions the change breaks, and say which ones.
- Suggest edge cases the requester may not have considered.
- New tests follow the project's existing layout, naming, and framework. If no tests exist, say so and suggest whether this is a good place to start.

**Before handing off, run what the project's CI runs**, plus anything CI skips that the team expects locally (read the CI config and `CONTRIBUTING.md` to find out). Typical set: formatter check, linter, type check, unit tests for the touched areas, and a build. Report the commands and their results.

## 8. Naming

- Follow the language's convention and the project's existing style (casing, file naming).
- No single-character names outside loop indices and idiomatic short names (`e`/`err` for errors, `_` for ignored values, `x`/`y` in geometry).
- Name the thing the value represents (`userRecord`, not `u`; `retryDelayMs`, not `delay2`). Booleans read as questions (`isActive`, `has_access`).
- Avoid abbreviations other than well-known ones (`id`, `url`, `api`).

## 9. Comments and documentation

- Every exported or public function, class, component, and method gets a short comment or docstring saying **what it does**: one line, three at most, in the language's standard form. Private helpers whose name says it all may skip it.
- Put comments above the code they describe. Do not restate code line by line.
- Rationale, history, and debugging narrative belong in the PR description, commit message, or spec, not in comments. A one-line warning is fine where removing it would invite a breaking edit.
- Keep ticket numbers out of comments and test names; the commit and PR carry that link.
- Update docs (README, API docs, example config, architecture notes) in the same change as the code. Remove comments the change makes outdated.

## 10. Commit-ready output

- Every function is complete and callable. No `TODO`, placeholder body, or deferred error handling unless the user agreed to it.
- All imports resolve; no unused imports remain.
- If something cannot be finished, say exactly what is missing and why.

**Git:** follow the project's or user's stated git policy. If none is stated, leave changes uncommitted and hand off: list the paths to stage and a one-sentence commit message in the project's commit style. Never push, merge, or rewrite history without an explicit request.

## 11. Task pacing (when executing a plan or spec)

- Complete one task, or one group of tasks that share an interface, then stop and report what changed and how it was verified.
- Mark the task done in the spec or plan file (for example `- [ ]` to `- [x]`) once it is verified; the shared file is the team's record of progress.
- Hand off the commit as above, then wait for the user to say "continue" before the next task.
- If the user says "run all" or "don't stop", proceed through every task without pausing, still verifying each one.

**Stale plans:** before executing tasks written more than about a week ago, confirm the referenced files, functions, and endpoints still exist and the approach still fits the code. Propose updated task text for anything that drifted before starting.

## 12. Completion gate

Before declaring a change complete, check silently and surface only failures:

- Imports resolved and clean.
- No incomplete functions or unagreed TODOs.
- Error paths handled; no swallowed exceptions.
- Tests added or updated for changed behavior, and the relevant suite run.
- Blast radius communicated if shared code, a contract, or a schema changed.
- The stated problem is actually solved, not an easier adjacent one. If the real ask is blocked, say so rather than sidestepping it.

Flag fragile or unfinished work in the summary. A change with stated gaps is honest; a change that pretends to be complete erodes trust in everything after it.
