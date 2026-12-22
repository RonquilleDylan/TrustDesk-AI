#!/usr/bin/env python3
"""Audit chain verification tool (S1-06 AC03).

Recomputes every hash of one tenant's audit chain and reports the first integrity violation.
Usage:
    DATABASE_URL=postgresql+psycopg://user:pass@host:5432/trustdesk \\
        python scripts/verify_audit_chain.py --tenant 00000000-0000-4000-8000-000000000001
Exit code 0 when the chain is valid, 1 when it is invalid, 2 on usage errors.
The login must be able to read the tenant's rows (an auditor login bound to the tenant, or the
database owner). The URL is read from the environment so it never appears in the process list.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from uuid import UUID


def main(argv: list[str] | None = None) -> int:
    root = Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(root))
    from sqlalchemy import create_engine

    from audit.chain import verify_chain
    from audit.postgres import read_chain

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[1] if __doc__ else None)
    parser.add_argument("--tenant", required=True, type=UUID, help="tenant_id to verify")
    args = parser.parse_args(argv)
    url = os.environ.get("DATABASE_URL")
    if not url:
        print("set DATABASE_URL", file=sys.stderr)
        return 2
    if url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url.removeprefix("postgresql://")
    engine = create_engine(url, hide_parameters=True)
    try:
        result = verify_chain(read_chain(engine, args.tenant))
    finally:
        engine.dispose()
    if result.valid:
        print(f"audit chain VALID: {result.checked} events verified")
        return 0
    print(
        f"audit chain INVALID at chain position {result.first_bad_pos}: {result.reason} "
        f"({result.checked} events verified before the violation)",
        file=sys.stderr,
    )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
