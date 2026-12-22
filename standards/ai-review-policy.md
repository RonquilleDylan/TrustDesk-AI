# AI Reviewer Policy

Status: PROPOSED

How the AI code review system in this repository (`/code-review` and its specialist agents)
must behave, and how we judge whether it is worth keeping. `[Rn.m]` cites
`docs/research/code-review-research.md`.

## Role
- AIREV-1: The AI reviewer assists human reviewers. It never approves, never merges, and its output never counts as a review approval [R25.2, R26.3, PROC-16].
- AIREV-2: Pilot it locally and on a few PRs before wide adoption, and tell the team what it does not cover (`Review Limitations` section of every report) [R25.1].
- AIREV-3: The written standards in `standards/` are the AI reviewer's configuration; they matter more than the persona or prompt wording [R26.1]. Change behavior by changing standards, then re-run the evals.
- AIREV-4: Give the reviewer project context (stack, framework, standards, ADRs, the PR description); missing context produces wrong comments [R26.5].

## Precision first
- AIREV-5: Favor precision over recall, especially early, to build trust [R27.3].
- AIREV-6: Two stages: specialists flag candidate findings, then a separate validation pass filters them (Stage 3 of `/code-review`) [R27.2].
- AIREV-7: Report only actionable findings: each must name a location, a concrete problem and a concrete fix [R26.2]. Drop findings the formatter or linter already reports (summarize tool output instead) [R2.4].
- AIREV-8: Findings with Confidence `Possible` are reported only if they are Medium or higher in the Security category; other `Possible` findings go in the report's "Filtered out" list with a one-line reason. (derived)
- AIREV-9: Organize findings with a rule taxonomy — dimension, category, rule ID (e.g. Security → Input validation → SEC-I1) [R27.1]. Every finding cites a rule ID.

## Re-review
- AIREV-10: Do not re-run a full review on every revision. On a re-review, review only the changes since the last reviewed commit and update the status of earlier findings (Fixed / Still open / Won't fix / Not useful) [R25.5].

## Feedback and metrics
- AIREV-11: Authors mark each finding `Please fix`, `Won't fix` or `Not useful` [R3.6, R23.3, R27.5].
- AIREV-12: Track per review in `evals/review-metrics.md`: findings reported, resolved, won't fix, not useful, outdated (flagged code later changed for another reason), and cost or tokens when known [R25.3, R25.6, R27.4].
- AIREV-13: Compare against human review where possible: resolution rate, cycle time, human comments per PR [R26.4]. Do not assume time savings [R25.4].
- AIREV-14: Review a rule when its `Not useful` + `Won't fix` share exceeds 30% over at least 20 findings; fix, narrow or retire it (thresholds derived — tune with data) [R3.6, R27.4].
- AIREV-15: Re-run the seeded-defect evals (`evals/`) after any change to skills, agents or standards, and log recall, precision and line accuracy in `evals/results.md`.
- AIREV-16: Every finding is checked by a fresh verifier that did not produce it (`finding-verifier` agent, Stage 3b of `/code-review`). It answers three questions per finding: is it real, is it in scope of this change, is the severity right. Its verdict (Confirmed / Adjust / Out of scope / Not an issue / Uncertain) is applied before the report is final. (team addition, from the team's portable pr-review skill)
