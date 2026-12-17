# Code Review Report

## Executive Summary
Repository:
Branch:
Reviewed commit:
Review scope:
Review type: <!-- Full review | Re-review since <sha> (previous report: <link>) -->
Review date:
Reviewer: AI code review agent (assists humans; does not approve)
Recommendation: <!-- Approve with no findings | Changes requested | Blocked — critical findings or unresolved security threads -->

<!-- 2–4 sentence summary of the most important findings. -->

## Triage
| Item | Value |
|------|-------|
| Risk tier | <!-- standard / security-critical (reason) --> |
| AI-generated | <!-- yes / partial / unknown (evidence) --> |
| Changed lines / files | <!-- e.g. 182 / 6 (PROC-6: flag over 400) --> |
| Directories touched | <!-- e.g. 2 (PROC-7) --> |
| Author context provided | <!-- rationale / tests named / AI disclosure (PROC-4) --> |
| Human approvals required | <!-- 1 (standard) / 2 incl. code owner (security-critical) --> |

## Findings Summary
| Severity | Count |
|----------|-------|
| Critical | 0     |
| High     | 0     |
| Medium   | 0     |
| Low      | 0     |

| ID / Severity | Finding | Rule | File | Security thread |
|---------------|---------|------|------|-----------------|
|               |         |      |      | <!-- yes/no -->  |

## Security Hard-Category Checklist (SEC-H1..H6)
| Category | Result |
|----------|--------|
| SEC-H1 Input validation (CWE-20) | <!-- checked – no issue / issue: SEC-00x / not applicable --> |
| SEC-H2 Access control (CWE-284) | |
| SEC-H3 Data authenticity (CWE-345) | |
| SEC-H4 Type conversion (CWE-704) | |
| SEC-H5 Resource lifetime (CWE-672) | |
| SEC-H6 Business logic | |

## AI-Generated Code Checklist
<!-- Only when AI-generated is yes/partial. Otherwise write "Not applicable". -->
| Check | Result |
|-------|--------|
| AIGEN-6..10 security checks | |
| AIGEN-11 new dependencies verified (exist, intended, pinned) | |
| AIGEN-12 library APIs exist and are used as documented | |
| AIGEN-13 no generated security primitives | |
| AIGEN-14 tests can fail | |
| AIGEN-5 changes within task scope | |

## Detailed Findings
<!-- Repeat this block for each finding, ordered Critical → Low. -->
### Finding ID: CR-001
Title:
Severity:
Confidence: <!-- Confirmed | Likely | Possible -->
Category: <!-- dimension → category → rule ID, e.g. Security → Access control → SEC-H2 -->
CWE / ASVS: <!-- if applicable -->
File:
Lines:
Security thread: <!-- yes: must be resolved before merge (PROC-15) / no -->
Also reported as: <!-- merged duplicate IDs, if any -->
Status: <!-- New | Still open | Fixed | Won't fix | Not useful (re-reviews) -->

#### Description
#### Supporting Evidence
```
<!-- quoted code with line numbers; secrets redacted -->
```
#### Potential Impact
#### Violated Standard
<!-- rule ID and file, plus PROPOSED/APPROVED status -->
#### Recommended Remediation
#### Acceptance Criteria

## Previous Findings Status
<!-- Re-reviews only: ID — Fixed / Still open / Won't fix / Not useful -->

## Static Analysis Summary
<!-- Tools run (with approval), notable results, suspected false positives. "Not run" if skipped.
     Summarize lint/format results; do not list them as findings.
     CVE scans (SEC-D1, SEC-D5..D10): list each lockfile and image scanned, Critical/High counts,
     and anything skipped (unpinned files, scanner not installed). Known vulnerabilities go in
     Detailed Findings with advisory ID, installed and fixed version. -->

## Testing Recommendations
<!-- Include mutation testing results or recommendation for security-critical changes (TEST-9). -->
## Historical Inconsistencies
<!-- Including ADR-R2: decisions changed without an ADR, or ADRs made outdated. -->
## Filtered Out
<!-- Candidate findings dropped in validation (AIREV-8), one line each with the reason. -->
## Review Limitations
<!-- Files or history not inspected, tools not run, standards still PROPOSED, etc. -->
## Final Recommendation
<!-- The AI does not approve or merge. Humans make the final decision:
     1 approval (standard) or 2 including a code owner (security-critical). -->
