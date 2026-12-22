---
name: spec-creation
description: Read before writing, updating, executing, or finalizing a feature spec (triggers like "write a spec for PROJ-123", "spec this story", "plan this feature", "implement the spec", "run the next task", "the story is done, finalize the spec"). Covers gathering requirements from the work tracker or the user, the one-file spec format, the quality checklist, executing the spec task by task, a pre-PR conventions review, and linking the PR back to the story.
---

# Spec Creation and Execution

A spec is one markdown file that states what a piece of work must do, how it will be done, and the tasks that get it there. It is written before code, approved by the user, executed task by task, and kept current until the work merges.

## 0. TrustDesk AI specifics (read first)

- Requirements usually come from a sprint story (`S1-xx`) in the sprint plan. No tracker is connected: ask the user to paste the story and its acceptance criteria, and record the plan's version or date as the Source.
- Fill the template's **Security** section for every spec: which product security invariants in `CLAUDE.md` the work touches, whether it changes a security-critical path (`standards/review-process.md`), and which negative tests (TEST-12..17 in `standards/testing-standards.md`) prove each invariant still holds. Those tests go in the `Do` and `Verify` of the task that adds the behavior.
- A security-critical feature needs a short threat model and an ADR before implementation (SEC-T1). If none exists, add a first task that writes it, or list it under Open questions.
- Contract first (ARCH-13): a task that changes the API updates `docs/openapi.yaml` in the same slice.
- Executing tasks follows the `code-changes` skill; the pre-PR conventions review in section 7 does not replace `/code-review`, which the user runs before human review.

## 1. Settle the team's choices

Look for these in `CLAUDE.md`, `CONTRIBUTING.md`, or existing specs before asking. Ask only for what you cannot find, and suggest recording the answers in `CLAUDE.md`.

| Choice | How to find it | Default if nobody has decided |
|---|---|---|
| When a spec is required | Team docs | When the user asks, or the work is larger than a day or two |
| Where specs live | Existing spec folders (`docs/specs/`, `specs/`, `.claude/specs/`, `rfcs/`) | `docs/specs/{feature-slug}.md` in the repo that holds most of the change |
| Work tracker | Connected MCP servers or CLIs, ticket keys in branch names | The user pastes the requirements |
| Target branch for PRs | Team docs, the repo's default branch | The repo's default branch |
| Who commits | Team docs or user instruction | The user; Claude hands off paths and a message |

The slug is short kebab-case with no ticket ID (`bulk-invite-users`). For work spanning repos, the spec lives in the repo with most of the change and its tasks name the other repos.

Specs that already exist in another format stay in that format: read and update them in place, and do not migrate them unless asked.

**Personal working copy (optional).** Some people keep the in-progress spec in personal notes (a notes vault, a wiki draft) with extra tracking, then produce the clean repo copy when the work is done. If the user works this way, write the working copy where they say, keep any personal additions (status fields, checklists, research notes) in clearly separate sections, and strip them when producing the repo copy (section 9).

## 2. Source of requirements

Write against the story's own requirements, not its title or the memory of a conversation.

1. If the ticket has an attached requirements document, fetch it with the tracker's tool and read it.
2. Otherwise use the ticket's description and acceptance criteria. Say which source you are using and ask the user to confirm it.
3. If no tracker is connected, ask the user to paste the requirements or point to the document.
4. If no requirements exist anywhere, stop and ask. Do not invent them.
5. Read the whole source and note its version, revision, or last-updated date; the pre-PR check compares against it.

## 3. Write the spec

Draft in plan mode (or otherwise before any code edits), starting from `references/spec-template.md`. Read enough of the codebase to name real files, components, and patterns in Design. Rules the template cannot express:

- **Source:** record the ticket ID and the version or date of the requirements used.
- **Requirements:** one acceptance criterion per observable behavior, in source order. Reuse the source's numbering if it has one.
- **Decisions:** each choice and its reason, including accepted tradeoffs, stated once here rather than scattered through Design.
- **Design:** the approach, not the code. List what is reused (with paths) before what is new.
- **Tasks:** each task is a **vertical slice**: one behavior taken through every layer it needs (data, logic, API, UI) so the system works and the behavior is testable when the task is done. Never split a feature into layer-only tasks ("add fields", then "add API", then "build UI"). Inside a task, work in dependency order. For infrastructure, config, or documentation work, a slice is one self-contained unit that can be verified on its own. Size each task for roughly 30 minutes to 2 hours of work; split anything larger.
- **Each task has four parts:** `Do` (what to do, one to three sentences), `Touches` (repos or areas), `Verify` (the command or check that proves it), `Covers` (the criteria it satisfies). Add `Depends on: T{n}` only when a task genuinely needs an earlier task's output.
- **Tests are part of the task** that adds the behavior, named in its `Do` and run in its `Verify`, not a separate trailing task.
- **Out of scope:** adjacent work deliberately left out.
- **Open questions:** resolve each with the user before approval. An approved spec says `None.` or marks items as deferred.

Keep investigation out of the spec body: no audit logs, dated check results, or branch names. State the resulting decision or precondition. Do not widen scope beyond the source; propose extra work to the user instead of adding it to Tasks.

While drafting, raise these instead of guessing:

- **Prose criteria:** "handle errors gracefully" cannot be verified. Ask what the user should observe.
- **Vague subjects:** "the system" or "it" with no named component.
- **Multi-behavior criteria:** split into separate IDs and note the split.
- **Tasks without criteria:** the task is unnecessary, or a criterion is missing.
- **Criteria without tasks:** the spec is incomplete.
- **Oversized scope:** more than about ten criteria usually means the story should be split. Say so before specifying all of it.

## 4. Checklist before presenting

Fix any failure before showing the draft:

- Sections are present and in template order.
- Every criterion states one observable behavior and names no implementation detail.
- Every task has `Do`, `Touches`, `Verify`, and `Covers`, and fits roughly 30 minutes to 2 hours.
- Every task is a vertical slice, verifiable on its own.
- Every criterion appears in at least one task's `Covers`; every task covers at least one criterion.
- Every `Depends on` names a task that exists and comes earlier.
- Each decision, tradeoff, and precondition appears once.
- No investigation notes in the body.
- Open questions is `None.` or lists only unanswered items.
- The file follows the team's writing conventions (for example ASCII-only if the `code-changes` skill's rule applies).
- The Security section names the invariants touched (or "none"), and every touched invariant has a negative test in some task's `Verify`.

## 5. Approval

Present the spec and iterate until the user approves. Then write it to the spec location and give the user the path. If the tracker supports it and the team uses it, offer to create one sub-task per implementation task and record their IDs in the spec; do not create tracker items without the user's agreement.

If the source requirements change later, update the spec in place and bump the Source version or date.

## 6. Execute

Run tasks in file order, never starting one whose dependencies are unfinished. Follow the `code-changes` skill (or the team's equivalent) for every edit.

- **Orchestration:** for specs with more than a few tasks, keep the main session as orchestrator and give each task to a fresh subagent, one at a time, so context stays small. Tasks that share an interface go to the same subagent. For small specs, doing the work directly is fine.
- **Brief:** each subagent gets the task text, its criteria quoted from the spec, the files to touch, the verify commands, the spec path, and the progress-file path. It stops and reports if the brief conflicts with the code. Subagents do not edit the spec.
- **Progress file:** keep it outside the repository (a scratch or plans folder), named `{feature-slug}.progress.md`. After each task, append what changed and any names, signatures, or decisions later tasks depend on. Later briefs point to it.
- **Verify:** after each task, review the diff (`git diff --stat` and the changed files) in every repo touched and re-run the task's verify commands yourself. On any deviation from the spec, stop and ask.
- **Complete:** when a task passes, tick it in the spec (`- [ ]` to `- [x]`) and update its tracker sub-task if one exists.
- **Pause:** after each verified task, report what was done, hand off the commit per the team's git policy, and wait for "continue", unless the user asked to run everything.
- **Out-of-scope finds:** report problems the task uncovered but did not cause, with a recommendation. If the user defers one, suggest a ticket rather than growing the spec.
- **Cleanup:** delete the progress file once the PR is open and the criteria re-check passes. If the run stops early, leave it so the work can resume.

If implementation shows the source is wrong or incomplete, stop and flag it rather than diverging silently.

## 7. Before the PR

1. Re-fetch the requirements source. If it changed since the spec was written, stop and ask whether to update the spec.
2. Re-check every criterion against the finished tasks and report any that are uncovered.
3. Run the full pre-PR checks the team expects (see the `code-changes` skill, section 7).
4. Run the conventions review below.

### Conventions review

Run once every implementation task is done, so fixes it prompts are tested in the same final pass.

1. **Scope:** the branch's whole change in every repo the spec touches, committed and not: `git diff {target}...HEAD` plus `git diff`. Only lines the branch adds or changes are in scope.
2. **Reviewer:** one fresh subagent that did not write the code, so the read is not anchored on the reasoning that produced it. Give it the diff commands, the spec path (for intent, not as a checklist to confirm), and the paths of the team's standards (section 1 of `code-changes`). It reads the standards itself.
3. **Checks:** each applicable rule against the changed lines, plus duplication: the same logic repeated across call sites, a new helper duplicating an existing one, a contract only comments enforce. It edits nothing.
4. **Report:** findings ranked by severity, each with `file:line`, the rule or principle broken (named by document and section), and a suggested fix. No finding without a cited rule or a concrete duplication.
5. **Triage:** check each finding against the code yourself, drop those that do not hold, and present the rest to the user with a recommendation. Fix only what the user accepts, re-run the verify commands, and hand off the commit.
6. **Record:** if a fix changed the approach, update Decisions or Design.

## 8. PR and after

- Draft the PR description from the spec: what changed (by behavior) and how to test it, within the host's length limits. Respect the team's PR template if one exists.
- After the PR exists, link it to the ticket with the tracker's or host's tool, or by putting the ticket key where the integration expects it (title, branch, description). If linking fails, give the user the PR URL to link by hand.
- When review feedback adds work, add tasks to the spec (`T1b`) rather than doing untracked work.
- When the user says the PR merged, mark the spec complete if the team tracks status in it.

## 9. Producing the repo copy from a working copy

Only when the user keeps a personal working copy (section 1) and asks for the repo version:

1. If any task is unticked or any open question is unanswered, list them and ask before continuing.
2. Build the repo spec from `references/spec-template.md` in template order. Drop personal-only parts: frontmatter, tracking checklists, notes-tool links, embeds, and research notes. Fold callouts into their sections. Keep each task's checkbox state and its four parts.
3. Carry over substance, not notes-tool structure: a diagram the team needs becomes a text format the repo renders (Mermaid, for example), and a fact that only lived in a linked note is stated inline if the spec needs it.
4. Re-run the checklist in section 4.
5. Write it to the repo spec path, tell the user what was dropped and that it is uncommitted. Never delete the working copy.
