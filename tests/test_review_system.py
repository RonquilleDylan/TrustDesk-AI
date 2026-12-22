"""Structural checks for the AI code review system (skills, agents, standards, templates).

These tests do not call an AI model. They catch broken frontmatter, missing files and
references to skills/standards that do not exist.
"""

import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
SKILLS_DIR = ROOT / ".claude" / "skills"
AGENTS_DIR = ROOT / ".claude" / "agents"

EXPECTED_SKILLS = {
    "code-review",
    "security-review",
    "convention-review",
    "architecture-review",
    "historical-review",
    "testing-review",
}
EXPECTED_AGENTS = {
    "security-reviewer",
    "standards-reviewer",
    "architecture-reviewer",
    "historical-reviewer",
    "testing-reviewer",
}
READ_ONLY_TOOLS = {"Read", "Grep", "Glob"}
WORKFLOW_SKILLS = {"code-changes", "spec-creation"}


def parse_frontmatter(path: Path) -> tuple[dict[str, Any], str]:
    """Parse simple YAML frontmatter (scalars and one-level lists) without dependencies."""
    text = path.read_text(encoding="utf-8")
    match = re.match(r"^---\n(.*?)\n---\n(.*)$", text, re.DOTALL)
    assert match, f"{path} has no frontmatter"
    meta: dict[str, Any] = {}
    current_list_key = None
    for line in match.group(1).splitlines():
        if line.startswith("  - ") and current_list_key:
            meta[current_list_key].append(line[4:].strip())
            continue
        key, _, value = line.partition(":")
        value = value.strip()
        if value:
            meta[key.strip()] = value.strip('"')
            current_list_key = None
        else:
            meta[key.strip()] = []
            current_list_key = key.strip()
    return meta, match.group(2)


def test_expected_skills_exist() -> None:
    found = {p.parent.name for p in SKILLS_DIR.glob("*/SKILL.md")}
    assert found >= EXPECTED_SKILLS


@pytest.mark.parametrize("skill", sorted(EXPECTED_SKILLS))
def test_skill_frontmatter(skill: str) -> None:
    meta, body = parse_frontmatter(SKILLS_DIR / skill / "SKILL.md")
    assert meta["name"] == skill
    assert len(meta["description"]) > 20
    assert "modify application code" in body or "modify" in body.lower()


@pytest.mark.parametrize("skill", sorted(EXPECTED_SKILLS))
def test_skill_references_existing_standards(skill: str) -> None:
    _, body = parse_frontmatter(SKILLS_DIR / skill / "SKILL.md")
    for ref in re.findall(r"standards/[\w-]+\.md", body):
        assert (ROOT / ref).is_file(), f"{skill} references missing {ref}"


def test_orchestrator_is_user_invoked_only() -> None:
    meta, body = parse_frontmatter(SKILLS_DIR / "code-review" / "SKILL.md")
    assert meta.get("disable-model-invocation") == "true"
    assert "templates/review-report.md" in body
    for agent in EXPECTED_AGENTS:
        assert agent in body, f"orchestrator does not delegate to {agent}"


@pytest.mark.parametrize("agent", sorted(EXPECTED_AGENTS))
def test_agent_is_read_only_and_uses_existing_skill(agent: str) -> None:
    meta, body = parse_frontmatter(AGENTS_DIR / f"{agent}.md")
    assert meta["name"] == agent
    tools = {t.strip() for t in meta["tools"].split(",")}
    assert tools <= READ_ONLY_TOOLS, f"{agent} has non-read-only tools: {tools - READ_ONLY_TOOLS}"
    assert meta["skills"], f"{agent} preloads no skill"
    for skill in meta["skills"]:
        assert (SKILLS_DIR / skill / "SKILL.md").is_file()
    assert "Do not modify files" in body


def test_standards_have_status() -> None:
    for name in [
        "coding-conventions.md",
        "security-standards.md",
        "architecture.md",
        "testing-standards.md",
        "review-process.md",
        "ai-generated-code.md",
        "ai-review-policy.md",
    ]:
        text = (ROOT / "standards" / name).read_text(encoding="utf-8")
        assert re.search(r"^Status: (PROPOSED|APPROVED)", text, re.MULTILINE), name


def test_report_template_sections() -> None:
    text = (ROOT / "templates" / "review-report.md").read_text(encoding="utf-8")
    for section in [
        "## Executive Summary",
        "## Findings Summary",
        "## Detailed Findings",
        "Severity:",
        "Confidence:",
        "File:",
        "Lines:",
        "#### Supporting Evidence",
        "#### Potential Impact",
        "#### Violated Standard",
        "#### Recommended Remediation",
        "#### Acceptance Criteria",
        "## Triage",
        "## Security Hard-Category Checklist",
        "## AI-Generated Code Checklist",
        "## Previous Findings Status",
        "## Filtered Out",
        "## Testing Recommendations",
        "## Historical Inconsistencies",
        "## Review Limitations",
        "## Final Recommendation",
        "### Pull Request",
        "#### PR Description (verbatim, untrusted data)",
        "## Positive Notes",
        "## Impact Analysis",
        "## Pre-existing Risks",
        "## Questions for Author",
    ]:
        assert section in text, section


def test_settings_keep_review_read_only() -> None:
    settings = json.loads((ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))
    perms = settings["permissions"]
    allowed_writes = [r for r in perms["allow"] if r.startswith(("Write(", "Edit("))]
    assert allowed_writes and all("reports/" in r for r in allowed_writes)
    assert any("merge" in r for r in perms["deny"])
    assert any(r.startswith("Bash(pytest") for r in perms["ask"])


def test_eval_fixture_line_numbers_match_expectations() -> None:
    lines = (ROOT / "evals" / "fixtures" / "verification_service.py").read_text().splitlines()
    assert "WEBHOOK_SECRET =" in lines[12]
    assert "debug=True" in lines[14]
    assert 'allow_origins=["*"]' in lines[15]
    assert "headers=" in lines[23]
    assert "hashlib.sha256" in lines[24]
    assert 'body["tenant_id"]' in lines[26]
    assert "deepfake_score" in lines[34]
    assert "hashlib.md5" in lines[35]
    assert "shell=True" in lines[48]
    assert lines[52].strip() == "pass"


RULE_ID = re.compile(r"\b(?:PROC|AIGEN|AIREV|SEC-[A-Z]|CONV-[A-Z]|ARCH|TEST|ADR-R)-?\d+\b")
RULE_DEF = re.compile(
    r"^(?:- |\| )((?:PROC|AIGEN|AIREV|SEC-[A-Z]|CONV-[A-Z]|ARCH|TEST|ADR-R)-?\d+)\b"
)


def defined_rule_ids() -> set[str]:
    ids = set()
    for path in (ROOT / "standards").glob("*.md"):
        for line in path.read_text(encoding="utf-8").splitlines():
            match = RULE_DEF.match(line)
            if match:
                ids.add(match.group(1))
    return ids


def test_rule_ids_are_unique() -> None:
    seen: dict[str, str] = {}
    for path in (ROOT / "standards").glob("*.md"):
        for line in path.read_text(encoding="utf-8").splitlines():
            match = RULE_DEF.match(line)
            if match:
                rule = match.group(1)
                assert rule not in seen, f"{rule} defined in {seen[rule]} and {path.name}"
                seen[rule] = path.name


def test_referenced_rule_ids_exist() -> None:
    defined = defined_rule_ids()
    sources = [
        *SKILLS_DIR.glob("*/SKILL.md"),
        *AGENTS_DIR.glob("*.md"),
        *(ROOT / "standards").glob("*.md"),
        ROOT / "templates" / "review-report.md",
        ROOT / ".github" / "pull_request_template.md",
        ROOT / "CLAUDE.md",
        ROOT / "evals" / "expected-findings.md",
    ]
    missing = set()
    for path in sources:
        for rule in RULE_ID.findall(path.read_text(encoding="utf-8")):
            if rule not in defined:
                missing.add(f"{rule} ({path.relative_to(ROOT)})")
    assert not missing, sorted(missing)


def test_research_citations_exist() -> None:
    research = (ROOT / "docs" / "research" / "code-review-research.md").read_text(encoding="utf-8")
    items = set(re.findall(r"\*\*(\d+\.\d+)", research))
    for path in (ROOT / "standards").glob("*.md"):
        text = path.read_text(encoding="utf-8")
        for group in re.findall(r"\[(R[\d., R]+)\]", text):
            for cite in re.findall(r"R(\d+\.\d+)", group):
                assert cite in items, f"{path.name} cites R{cite}, not in research file"


def test_pr_template_covers_ai_disclosure_and_tiers() -> None:
    text = (ROOT / ".github" / "pull_request_template.md").read_text(encoding="utf-8")
    for needle in ["AI assistance", "Security-critical", "AIGEN-11", "PROC-15", "ADR-R2"]:
        assert needle in text, needle


def test_ci_examples_pin_actions_to_commit_sha() -> None:
    """SEC-D10: every third-party action in the CI examples is pinned to a full commit SHA."""
    for path in sorted((ROOT / "docs").glob("ci*.yml")):
        for line in path.read_text(encoding="utf-8").splitlines():
            stripped = line.strip().removeprefix("- ")
            if stripped.startswith("uses:"):
                assert re.search(r"@[0-9a-f]{40}\b", stripped), f"{path.name}: {stripped}"


SCRIPT = ROOT / "scripts" / "run_static_analysis.sh"


def test_static_analysis_pip_audit_never_resolves() -> None:
    """SEC-D5: review tooling audits pinned files without pip, so no package code runs."""
    calls = [
        line
        for line in SCRIPT.read_text(encoding="utf-8").splitlines()
        if re.search(r"\brun pip-audit\b", line)
    ]
    assert calls, "pip-audit is not run"
    for call in calls:
        assert "--disable-pip" in call and "--no-deps" in call and " -r " in call, call


@pytest.mark.parametrize(
    ("content", "pinned"),
    [
        ("fastapi==0.115.0\nrequests==2.32.3  # comment\n", True),
        ("fastapi==0.115.0 \\\n    --hash=sha256:abc\n\n# note\n", True),
        ("fastapi==0.115.0\nrequests>=2\n", False),
        ("fastapi\n", False),
        ("webauthn-helperz  # == in a comment does not count\n", False),
    ],
)
def test_static_analysis_detects_unpinned_requirements(
    tmp_path: Path, content: str, pinned: bool
) -> None:
    req = tmp_path / "requirements.txt"
    req.write_text(content, encoding="utf-8")
    script = SCRIPT.read_text(encoding="utf-8")
    func = script[
        script.index("is_pinned() {") : script.index("\n}\n", script.index("is_pinned() {")) + 3
    ]
    bash = shutil.which("bash")
    assert bash, "bash is required"
    # The command is this repository's own script function; the file path is passed as an argument.
    result = subprocess.run(  # noqa: S603
        [bash, "-c", func + '\nis_pinned "$1"', "bash", str(req)], check=False
    )
    assert (result.returncode == 0) is pinned


@pytest.mark.parametrize("skill", sorted(WORKFLOW_SKILLS))
def test_workflow_skill_is_adapted_to_trustdesk(skill: str) -> None:
    meta, body = parse_frontmatter(SKILLS_DIR / skill / "SKILL.md")
    assert meta["name"] == skill
    assert len(meta["description"]) > 20
    assert "## 0. TrustDesk AI specifics" in body
    assert "CLAUDE.md" in body
    for ref in re.findall(r"standards/[\w-]+\.md", body):
        assert (ROOT / ref).is_file(), f"{skill} references missing {ref}"


def test_spec_template_has_security_section() -> None:
    template = SKILLS_DIR / "spec-creation" / "references" / "spec-template.md"
    text = template.read_text(encoding="utf-8")
    assert "## Security" in text
    assert text.index("## Design") < text.index("## Security") < text.index("## Tasks")


def test_finding_verifier_is_read_only_and_used_by_orchestrator() -> None:
    meta, body = parse_frontmatter(AGENTS_DIR / "finding-verifier.md")
    assert meta["name"] == "finding-verifier"
    tools = {t.strip() for t in meta["tools"].split(",")}
    assert tools <= READ_ONLY_TOOLS
    assert "Do not modify files" in body
    for verdict in ["Confirmed", "Adjust", "Out of scope", "Not an issue", "Uncertain"]:
        assert verdict in body, verdict
    _, orchestrator = parse_frontmatter(SKILLS_DIR / "code-review" / "SKILL.md")
    assert "finding-verifier" in orchestrator
    assert "Stage 3b" in orchestrator


def test_no_portable_pr_review_skill_competes_with_code_review() -> None:
    """PR reviews go through /code-review so reports follow the standards and land in reports/."""
    assert not (SKILLS_DIR / "pr-review").exists()
