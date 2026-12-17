#!/usr/bin/env python3
"""API contract drift check (S1-03 AC03).

Compares docs/openapi.yaml (the approved contract) with the spec FastAPI generates.

Default mode: every implemented operation must exist in the contract with the same operationId.
--strict:     additionally, every contract operation must be implemented (enable in S1-07).

Limitation: this compares operations (method, path, operationId). Request and response schemas are
not compared yet; extend diff_contract() when S1-07 lands.
"""

from __future__ import annotations

import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import yaml

HTTP_METHODS = frozenset({"get", "put", "post", "delete", "options", "head", "patch", "trace"})


def operations(spec: Mapping[str, Any]) -> dict[tuple[str, str], str | None]:
    found: dict[tuple[str, str], str | None] = {}
    for path, item in (spec.get("paths") or {}).items():
        for method, operation in item.items():
            if method.lower() in HTTP_METHODS:
                found[(path, method.lower())] = operation.get("operationId")
    return found


def diff_contract(
    contract: Mapping[str, Any], generated: Mapping[str, Any], *, strict: bool
) -> list[str]:
    want, have = operations(contract), operations(generated)
    problems = [
        f"undocumented operation implemented: {method.upper()} {path}"
        for path, method in sorted(have.keys() - want.keys())
    ]
    if strict:
        problems += [
            f"contract operation not implemented: {method.upper()} {path}"
            for path, method in sorted(want.keys() - have.keys())
        ]
    for path, method in sorted(want.keys() & have.keys()):
        if want[(path, method)] != have[(path, method)]:
            problems.append(
                f"operationId differs for {method.upper()} {path}: "
                f"contract={want[(path, method)]!r} generated={have[(path, method)]!r}"
            )
    return problems


def main() -> int:
    root = Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(root))
    from api.main import app  # imported late so --help style failures stay readable

    contract = yaml.safe_load((root / "docs" / "openapi.yaml").read_text(encoding="utf-8"))
    problems = diff_contract(contract, app.openapi(), strict="--strict" in sys.argv[1:])
    for problem in problems:
        print(problem, file=sys.stderr)
    if problems:
        return 1
    print("API contract OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
