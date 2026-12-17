#!/usr/bin/env python3
"""Mint a short-lived agent token for the LOCAL DEVELOPMENT stack. Development only.

Reads the signing key from ./secrets/agent_token_key (created by scripts/init_secrets.py). The
default agent is the seeded tenant-1 agent-001 (help_desk_agent). Agent numbers 7-9 are security
approvers, 10-11 tenant admins and 12 the auditor (database/seed/seed.sql).

    python scripts/issue_dev_token.py --agent 12
"""

from __future__ import annotations

import argparse
import hashlib
import sys
import time
from pathlib import Path
from uuid import UUID

TENANT_1 = UUID("00000000-0000-4000-8000-000000000001")


def main(argv: list[str] | None = None) -> int:
    root = Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(root))
    from api.auth import MAX_TOKEN_LIFETIME_SECONDS, issue_token
    from core.secret_file import FileSecretProvider

    parser = argparse.ArgumentParser(description="Mint a development agent token.")
    parser.add_argument("--agent", type=int, default=1, help="seeded tenant-1 agent number (1-12)")
    parser.add_argument("--lifetime", type=int, default=3600, help="seconds (max 8 hours)")
    parser.add_argument("--secrets-dir", default=str(root / "secrets"))
    args = parser.parse_args(argv)
    if not 1 <= args.agent <= 12:
        parser.error("--agent must be between 1 and 12")
    if not 1 <= args.lifetime <= MAX_TOKEN_LIFETIME_SECONDS:
        parser.error(f"--lifetime must be between 1 and {MAX_TOKEN_LIFETIME_SECONDS}")
    key = FileSecretProvider(args.secrets_dir).get("agent_token_key")
    label = f"t1-agent-{args.agent}".encode()
    agent_id = UUID(hashlib.md5(label, usedforsecurity=False).hexdigest())
    print(issue_token(key, TENANT_1, agent_id, int(time.time()), args.lifetime))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
