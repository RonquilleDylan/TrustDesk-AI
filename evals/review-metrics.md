# Review metrics

Record one row per AI review of a real change (AIREV-12, PROC-20). Use it to judge whether the AI
reviewer helps and to retire noisy rules (AIREV-14: review a rule when Not useful + Won't fix
exceeds 30% over at least 20 findings).

Outcome counts come from authors marking each finding Please fix / Won't fix / Not useful.
"Outdated" = flagged code later changed for an unrelated reason [R27.4].

| Date | PR / branch | Tier | AI-generated | Findings | Fixed | Won't fix | Not useful | Outdated | Human comments | Cycle time | Tokens / cost | Escaped defects later |
|------|-------------|------|--------------|----------|-------|-----------|------------|----------|----------------|------------|---------------|-----------------------|

## Per-rule tally
| Rule ID | Reported | Fixed | Won't fix | Not useful | Action |
|---------|----------|-------|-----------|------------|--------|
