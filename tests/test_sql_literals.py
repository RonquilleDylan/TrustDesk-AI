"""Every SQLAlchemy text() statement is a string literal (SEC-I3).

Interpolating anything into text() (f-strings, concatenation, variables) is how SQL injection
starts, and Semgrep's avoid-sqlalchemy-text rule fails CI on it. This test enforces the same
rule without network access, so it also runs where Semgrep cannot.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SKIP_DIRS = {".git", ".venv", "evals", "node_modules", "tests"}


def _python_files() -> list[Path]:
    return sorted(
        path
        for path in ROOT.rglob("*.py")
        if not SKIP_DIRS.intersection(path.relative_to(ROOT).parts)
    )


def _non_literal_text_calls(source: str) -> list[int]:
    """Line numbers of text(...) calls whose first argument is not a plain string literal."""
    lines = []
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        name = func.id if isinstance(func, ast.Name) else getattr(func, "attr", None)
        if name != "text" or not node.args:
            continue
        first = node.args[0]
        if not (isinstance(first, ast.Constant) and isinstance(first.value, str)):
            lines.append(node.lineno)
    return lines


def test_sql_text_calls_use_string_literals() -> None:
    offenders = [
        f"{path.relative_to(ROOT)}:{line}"
        for path in _python_files()
        for line in _non_literal_text_calls(path.read_text(encoding="utf-8"))
    ]
    assert offenders == [], "text() must get a string literal: " + ", ".join(offenders)


@pytest.mark.parametrize(
    ("source", "flagged"),
    [
        ('text("SELECT 1 WHERE id = :id")', False),
        ('text("SELECT a, b " "FROM t")', False),
        ('text(f"SELECT {cols} FROM t")', True),
        ('text("SELECT " + cols)', True),
        ("text(STATEMENT)", True),
    ],
)
def test_detector_flags_interpolation(source: str, flagged: bool) -> None:
    assert bool(_non_literal_text_calls(source)) is flagged
