# Code review standards derived from the research papers

Each paper below has a short list of candidate standards taken from its own sections and findings. Numbers in parentheses come from the papers. Standards marked **(derived)** are my adaptation to TrustDesk (Python 3.12, FastAPI, GitHub PRs), not something the paper states. Treat every item as a proposal for the team to ratify.

**How much I read:** "Full text" means I read the paper's body through a fetch tool. "Abstract only" means I only saw the abstract or a search excerpt, so I took no section-level standards from it.

---

## Part A. Review process

### 1. Fagan, Design and Code Inspections to Reduce Errors in Program Development (IBM Systems Journal, 1976). Full text

Sections: coding productivity study; inspections; process control using inspection and testing results; inspections vs walk-throughs; inspections and process management; reporting forms.

- **1.1** Use named roles for audit-grade reviews: moderator (ideally from an unrelated project), author/coder, reader, tester. Team of about four.
- **1.2** Follow five stages: overview, individual preparation, inspection meeting, rework, follow-up.
- **1.3** Preparation uses a checklist and the recent ranked error-type distribution.
- **1.4** Cap sessions at two hours, at most two per day.
- **1.5** Entry criterion: code inspection starts at first clean compile (derived: CI must be green before review is requested).
- **1.6** During the meeting, log and classify errors as major or minor and category (missing, wrong, extra). Do not fix them in the meeting.
- **1.7** The moderator verifies every fix. If more than 5% of the material was reworked, re-inspect 100%.
- **1.8** Record defects by type, severity and module, plus people-hours per stage, and compute error detection efficiency (errors found by inspection / total errors before inspection).
- **1.9** (derived) Reserve this heavyweight form for security-critical changes (auth, gateway, audit). Use lightweight review for everything else.

### 2. Bacchelli and Bird, Expectations, Outcomes, and Challenges of Modern Code Review (ICSE 2013, Microsoft). Full text

Sections: motivations; outcomes; challenges; recommendations. Data: 17 developers observed, 570 comments classified, 165 managers and 873 programmers surveyed.

- **2.1** State review goals explicitly. Finding defects ranked first (44%), but code improvement (39% first), alternative solutions, knowledge transfer, team awareness and shared ownership also mattered.
- **2.2** Do not rely on review as the main defect barrier. Only 14% of comments were about defects, mostly small logic issues.
- **2.3** Authors must provide context: description and rationale for the change. Understanding was the core challenge, and 91% said unfamiliar files take longer to review.
- **2.4** Automate low-level checks (style, typos, dead code) so reviewers spend effort on deeper problems. Style comments were seen as substituting for substantive review.
- **2.5** Prefer reviewers who know the files (82% said they give deeper feedback). Spread understanding across the team.
- **2.6** Offer a fast synchronous path (call or in person) for hard-to-understand changes.

### 3. Sadowski et al., Modern Code Review: A Case Study at Google (ICSE-SEIP 2018). Full text

Sections: motivations; practices (flow, iterations, reviewer suggestion, analysis); quantifying; developer perceptions; discussion.

- **3.1** Flow: create, preview with automated analysis, comment, address feedback, approve. At least one approval to merge, usually one.
- **3.2** Keep changes small. Median 24 lines changed, about 90% touch fewer than 10 files, over 35% touch one file.
- **3.3** Set a turnaround target. Google's median overall latency is under 4 hours, under 1 hour for small changes.
- **3.4** Make ownership and readability approvals explicit and central, even with a single reviewer.
- **3.5** Suggest the smallest reviewer set that meets ownership rules, favor recent editors, and balance load.
- **3.6** Run style checks and tests before human review. Give authors "Please fix" and "Not useful" feedback on analyzer findings, and fix or disable analyzers with high "Not useful" rates.
- **3.7** Treat review as knowledge spreading. Newer engineers get more than twice as many comments per change.
- **3.8** Design-level debate belongs in a design review, not a code review (a listed breakdown theme). Watch tone and power dynamics.
- **3.9** Allow an option to require all reviewers to sign off for sensitive changes.

### 4. SmartBear/Cisco peer review study and "11 Best Practices for Peer Code Review". Search excerpts only (vendor white paper, not peer reviewed)

- **4.1** Limit review size: under 200 lines, no more than 400.
- **4.2** Limit inspection rate: under 300 lines per hour. Defect detection falls sharply around 1,200 lines per hour.
- **4.3** Limit a single review session: effectiveness plateaued around 60 minutes.
- **4.4** Authors annotate their own changes before review. The study associated this with far fewer defects.

### 5. Rigby and Bird, Convergent Software Peer Review Practices. Abstract only

No standards extracted. Sadowski et al. test its five convergent practices, and I did not read that list.

---

## Part B. Architecture and historical decisions

### 6. Weinreich and Groher, Software architecture knowledge management approaches: a systematic literature review (IST, 2016). Abstract only

- **6.1** (derived) Decision capture must be cheap. The review found 56 approaches over 115 studies and concluded efficient capturing is still not sufficiently addressed. Capture decisions in the PR, as short markdown ADRs.

### 7. Buchgeher et al., Using Architecture Decision Records in Open Source Projects (IEEE Access, 2023). Abstract only

- **7.1** Use ADRs as the lightweight format. Adoption in open source is still low but growing every year.

### 8. Ahmeti et al., Architecture Decision Records in Practice: An Action Research Study (ECSA 2024). Page summary

- **8.1** Write ADRs to address documentation culture, knowledge transfer and prioritization of what to document. ADRs handled these well.
- **8.2** Decide what lives centrally and what lives in each repository. Where documentation is stored strongly affects its usefulness.
- **8.3** Distributed or shared components remain a gap. State explicitly who owns the ADR for a cross-cutting decision.
- **8.4** Review rule (derived): a PR that changes an architectural decision must add or supersede an ADR.

### 9. Ahmeti and Linder, Exploring the Adoption and Effectiveness of ADRs in Agile Development (Chalmers, 2023). Abstract only

- **9.1** Guard against documenting too much or too little. Practitioners raised prioritization, placement and keeping documentation up to date.

---

## Part C. Coding conventions

The evidence is weak and mixed. Prefer a formatter to arguments.

### 10. dos Santos and Gerosa, Impacts of Coding Practices on Readability (ICPC 2018). Full text

Eleven practices were tested.

- **10.1** Evidence-backed (significant positive): lines within 80 characters; one statement per line; imports instead of fully qualified names; storing sub-property references in variables; identifiers made of dictionary words; blank line after curly braces.
- **10.2** No significant effect: blank lines between related instructions, 4-space indents, at most three nesting levels, intermediary logical variables. Do not spend review comments on these.
- **10.3** One practice made readability worse: opening brace on the same line (voters preferred the other form). Treat whitespace choices as taste.
- **10.4** (derived) Line length: the 80-character result supports the standard, but ruff is set to 100. Decide and write it down.
- **10.5** Caveat: the paper's counts are internally inconsistent (7 vs 6 positive).

### 11. Oliveira et al., Code legibility and formatting: systematic review (arXiv 2208.12141). Partial full text

- **11.1** Use visible block delimiters.
- **11.2** One statement per line (preferred in surveys; one C study found no difference).
- **11.3** Indentation size: no consistent result. Pick one and enforce it by tool.
- **11.4** Identifier style (camel vs snake) results conflict. Follow the language convention (snake\_case for Python) and stop debating.
- **11.5** Spacing and layout showed no significant difference. Never block a PR on them.

### 12. Roberto et al., Assessing Python Style Guides: An Eye-Tracking Study (arXiv 2408.14566). Full text

- **12.1** Break lines before binary operators (PEP8 form cut time in the area of interest by 48.7%).
- **12.2** One statement per line (up to 30% fewer fixations).
- **12.3** Whitespace around operators: modest reading benefit, yet 81% preferred the non-compliant spacing. Enforce with the formatter, not by hand.
- **12.4** `== True` comparison read faster for novices, though ruff flags it. Keep the PEP8 form and note the exception for teaching code.
- **12.5** Prefer guidelines supported by experiments, and revisit style rules with data.

### 13. Adoption and Evolution of Code Style and Best Practices in Java (arXiv 2601.09832). Full text

- **13.1** State a style guide and enforce it. Repos explicitly following Google's guide met the adherence threshold 75% of the time, versus 65 to 66% otherwise (small sample of 16).
- **13.2** Documentation completeness and naming were the most violated categories. Require docstrings on public modules, classes and functions (derived).
- **13.3** Never leave empty exception handlers (derived Python: no bare `except: pass`).
- **13.4** Standardize the ordering of class elements (derived).
- **13.5** Adherence stayed stable over a year, so enforce in CI from day one rather than cleaning up later.

### 14. Lee et al., Effect Analysis of Coding Convention Violations on Readability (IEICE 2015). Abstract only

No standards extracted (210 Java projects, 117 conventions).

---

## Part D. Security

### 15. Paul et al., Why Security Defects Go Unnoticed during Code Reviews (Chromium OS, ICSE 2021). Full text

Sections: results for missed vs identified categories; implications.

- **15.1** Reviews catch defects visible from a few lines of context (dangerous functions, resource release, synchronization). They miss defects needing wider context: data authenticity (CWE-345), input validation (CWE-20), type conversion (CWE-704), use after release (CWE-672), access control (CWE-284).
- **15.2** Cover the missed categories with tools: static analysis and fuzzing, not reviewer attention.
- **15.3** Avoid changes spanning many directories. The number of directories under review was the most predictive factor for missed defects (odds ratio 0.76).
- **15.4** Allow more review time for security-critical changes. Review time and prior reviews of the file by the reviewer both raised detection.
- **15.5** Balance review load to reduce fatigue.
- **15.6** Encourage mutual reviewing between developers.
- **15.7** Auto-tag likely security-relevant changes (for example bug fixes) so they get extra attention.
- **15.8** Train reviewers on the hard CWE categories.

### 16. di Biase et al., A Security Perspective on Code Review: The Case of Chromium (SCAM 2016). Abstract only

- **16.1** Security issues were about 1% of reviewer comments, so do not assume ordinary review covers security.
- **16.2** Language-specific and domain-specific issues (such as XSS) were mostly missed.
- **16.3** Use more than two reviewers for security-sensitive changes. The authors call the evidence initial.

### 17. Charoenwet et al., Toward Effective Secure Code Reviews (OpenSSL and PHP). Partial full text

- **17.1** Use CWE-699 categories as the review checklist structure.
- **17.2** Prioritize categories by significance, frequency and the project's own history.
- **17.3** Watch the clear gaps: memory buffer errors and resource management were 17 to 29% of known vulnerabilities but only 4 to 9% of review concerns. Business logic, file handling and pointer issues were also rarely discussed.
- **17.4** Every raised security concern needs a recorded response. 6 to 9% of concerns were in changes merged with the discussion unresolved, and 3 to 9% got no response.
- **17.5** (derived) Block merge while a security-labelled review thread is open.

### 18. NIST SP 800-218, Secure Software Development Framework v1.1. Full text (practice list)

Practice groups: PO Prepare the Organization, PS Protect the Software, PW Produce Well-Secured Software, RV Respond to Vulnerabilities.

- **18.1 (PO.1)** Document security requirements for the software and the development process, and keep them current.
- **18.2 (PO.3, PO.4)** Define the toolchain and the security check criteria, and track the criteria across the lifecycle.
- **18.3 (PO.5, PS.1)** Separate and protect dev environments, and store all code, including configuration as code, with least-privilege access.
- **18.4 (PW.1)** Use threat modeling, record security requirements and design decisions, and use standard security features instead of proprietary ones.
- **18.5 (PW.2)** Have a qualified reviewer or automated toolchain check the design against requirements.
- **18.6 (PW.4)** Reuse well-secured components and verify third-party components over their life cycle.
- **18.7 (PW.5)** Follow secure coding practices appropriate to the language.
- **18.8 (PW.6)** Use compiler, interpreter and build tool security features, and decide the approved configuration.
- **18.9 (PW.7)** Decide whether to use code review, analysis or both. Review against secure coding standards, and record and triage all issues.
- **18.10 (PW.8)** Decide which executable-code tests are needed, perform and document them, and triage all issues.
- **18.11 (PW.9)** Define a secure baseline for every security-relevant setting and document the defaults.
- **18.12 (RV.1 to RV.3)** Keep identifying vulnerabilities, assess and remediate them, find root causes, review for similar vulnerabilities, and update the process to stop recurrence.

### 19. OWASP ASVS 5.0.0. Level and chapter list only

Levels are cumulative: L1 about 20% of requirements (baseline for any web app), L2 about 50% (recommended for business apps with sensitive data), L3 about 30% (high-assurance, such as finance).

- **19.1** (derived) Target L2 for the whole product and L3 for the verification gateway, authentication and audit modules.
- **19.2** Organize the security review checklist by ASVS chapter: V1 Encoding and Sanitization, V2 Validation and Business Logic, V3 Web Frontend, V4 API and Web Service, V5 File Handling, V6 Authentication, V7 Session Management, V8 Authorization, V9 Self-contained Tokens, V10 OAuth and OIDC, V11 Cryptography, V12 Secure Communication, V13 Configuration, V14 Data Protection, V15 Secure Coding and Architecture, V16 Security Logging and Error Handling, V17 WebRTC.
- **19.3** Cite requirements in review comments by ASVS identifier. I did not read the requirement text.

### 20. NIST IR 8397 (guidelines on minimum standards for developer verification). Excerpt only

No standards extracted.

---

## Part E. Testing

### 21. Spadini et al., Test-Driven Code Review: An Empirical Study (ICSE 2019). Full text

Sections: experiment on the effects, perception study, discussion and implications.

- **21.1** Reviewing tests first found more bugs in test code (0.40 vs 0.17 per review) but fewer maintainability issues in production code (0.08 vs 0.21). Production bugs found were about the same.
- **21.2** Test-first review takes slightly longer (about 7 vs 6.5 minutes). Treat it as an option for reviewers, not a mandate.
- **21.3** Require tests with production changes. Poor tests discourage test-first review.
- **21.4** Allot time to review every file, including tests, and value test review as a team.
- **21.5** Ask for tool support to choose file order. Tools usually list files alphabetically.

### 22. Spadini et al., When Testing Meets Code Review (ICSE 2018). Abstract only

- **22.1** Reviewing test files is very different from reviewing production files, and navigation between test and code is a main issue. (derived) PR descriptions must name the tests that cover each change.

### 23. Petrovic et al., Does Mutation Testing Improve Testing Practices? (ICSE 2021, Google). Full text

Sections: mutation testing at Google; long-term effects; fault coupling.

- **23.1** Surface mutants during review, as findings on the changelist next to coverage. Show only live mutants in changed code.
- **23.2** Cap noise: at most seven mutants per file, one mutant per line, only on covered lines.
- **23.3** Give reviewers "Please fix" and developers "Not useful" actions, and use the feedback to refine suppression rules.
- **23.4** Expected effect: test changes rose with mutant exposure (correlation 0.9, versus -0.24 for coverage), and mutant survival fell as exposure grew.
- **23.5** 70% of 1,502 high-priority bugs had a coupled mutant, which supports mutation score as a signal.
- **23.6** (derived) Run mutation testing on security-critical modules only in Sprint 1 to 3, and gate on new surviving mutants in the changed lines, not on a global score.

### 24. Industrial Application of Mutation Testing (Petrovic et al.) and the UFMG thesis on test reviews. Search excerpts only

No standards extracted.

---

## Part F. AI-assisted review

### 25. Cihan et al., Automated Code Review In Practice (arXiv 2412.18531). Full text

- **25.1** Pilot before wide adoption, and state the tool's limits to the organization.
- **25.2** Humans must not skip their own review because a bot ran. Watch for over-reliance.
- **25.3** Cut noise: about 26% of comments were not acted on (73.8% resolved, 21.3% won't fix).
- **25.4** Do not assume time savings. Average PR closure time rose from 5h52m to 8h20m, with different outcomes per project.
- **25.5** Do not repeat bot reviews on every revision. Developers found later comments redundant.
- **25.6** Track cost and outcome per PR (reported about $0.48 and 3,937 tokens per PR).

### 26. RovoDev Code Reviewer at Atlassian (arXiv 2601.01129). Partial full text

- **26.1** Written review guidelines are the most important input to an LLM reviewer, together with the task definition and the diff. Persona and Jira context had small effects. Your standard is therefore the AI reviewer's configuration.
- **26.2** Filter for actionability before posting. A classifier improved location accuracy by about 15 to 20 points, and an LLM factual check added little.
- **26.3** Keep humans in control; the tool only posts comments that pass the filters.
- **26.4** Measure online: code resolution rate (38.70% vs 44.45% for human comments), cycle time (14.35h vs 20.73h) and human comments per PR (2.87 vs 4.45).
- **26.5** Missing language or framework context produces wrong comments, so include project context.

### 27. BitsAI-CR at ByteDance (arXiv 2501.15134). Full text

- **27.1** Build a rule taxonomy (dimension, category, rule). They used 219 rules over five languages.
- **27.2** Use two stages: flag, then filter. A second model raised precision from 54.50% to 67.12% in ablation.
- **27.3** Favor precision over recall to build trust early.
- **27.4** Track precision and an outdated rate (share of flagged code later changed), then retire rules that perform badly.
- **27.5** Collect like/dislike feedback and sample comments for annotation continuously.

---

## Where the sources disagree (decide as a team)

- **Reviewer count:** Google usually uses one reviewer (median one). The Chromium paper suggests more than two for security changes (initial evidence). Proposal: one reviewer by default, two for security-critical paths.
- **Review size:** SmartBear gives under 200 to 400 lines; Google's median is 24 changed lines. Proposal: aim small, treat 400 as a hard flag.
- **Review order:** test-first is mixed (more test bugs, fewer production maintainability findings). Proposal: allow, do not require.
- **Line length:** the readability study supports 80, the scaffold uses 100.
- **Process weight:** Fagan roles and meetings versus lightweight tool review. Proposal: lightweight by default, Fagan-style for the gateway and auth modules.

## Not covered

I did not retrieve ISO/IEC 29119, ISO/IEC 25010, CWE or SEI CERT text, and I did not read the abstract-only papers in full.
