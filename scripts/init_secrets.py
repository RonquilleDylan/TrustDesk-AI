#!/usr/bin/env python3
"""Create LOCAL DEVELOPMENT secrets in ./secrets (git-ignored). Safe to re-run: existing files stay.

Files are written without a trailing newline. They are readable by other users on purpose, because
Docker Compose bind-mounts them and the container users differ from yours. Development only.
"""

from __future__ import annotations

import secrets
import sys
from pathlib import Path

NAMES = (
    "db_owner_password",
    "db_app_password",
    "db_audit_password",
    "redis_password",
    "agent_token_key",
    # Signing secret of the seeded mock ticketing integration (integration_settings.secret_ref).
    "webhook_generic_rest_t1",
)


def main(root: Path = Path("secrets")) -> int:
    root.mkdir(exist_ok=True)
    created: list[str] = []
    for name in NAMES:
        path = root / name
        if path.exists():
            continue
        path.write_text(secrets.token_urlsafe(32), encoding="utf-8")
        created.append(name)
    print(f"created: {', '.join(created) if created else 'nothing (already present)'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
