# TrustDesk AI

Help-desk identity verification and communication security platform (Louisiana Tech senior capstone).

Start here: `GETTING_STARTED.md`. Rules: `AGENTS.md`. Contract: `docs/openapi.yaml`. Decisions: `docs/adr/`.

Quick start:

    python -m venv .venv
    pip install -e ".[dev]"
    pytest -q
    python scripts/init_secrets.py
    docker compose up -d --build
