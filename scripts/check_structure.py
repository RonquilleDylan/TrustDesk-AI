#!/usr/bin/env python3
"""Check the approved repository structure (S1-01 AC01). Exit code 1 if anything is missing."""

from __future__ import annotations

import sys
from pathlib import Path

REQUIRED_DIRS = (
    "core",
    "integrations",
    "detection",
    "ai",
    "gateway",
    "api",
    "database",
    "audit",
    "frontend",
    "infrastructure",
    "tests",
    "docs",
    "docs/adr",
)
REQUIRED_FILES = ("AGENTS.md", "docs/openapi.yaml", ".github/pull_request_template.md")


def find_problems(root: Path) -> list[str]:
    problems = [f"missing directory: {d}/" for d in REQUIRED_DIRS if not (root / d).is_dir()]
    problems += [f"missing file: {f}" for f in REQUIRED_FILES if not (root / f).is_file()]
    if not list((root / "docs" / "adr").glob("ADR-0001*.md")):
        problems.append("missing ADR-0001 in docs/adr/")
    return problems


def main() -> int:
    root = Path(__file__).resolve().parent.parent
    problems = find_problems(root)
    for problem in problems:
        print(problem, file=sys.stderr)
    if problems:
        return 1
    print("repository structure OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
