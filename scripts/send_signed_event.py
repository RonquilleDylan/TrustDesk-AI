#!/usr/bin/env python3
"""Send one HMAC-signed ticket event to the LOCAL DEVELOPMENT stack (S1-08 demo). Dev only.

Signs with ./secrets/webhook_generic_rest_t1 as the seeded credential whc-cedar-generic-rest-dev.
Run it twice with the same --event-id to see the duplicate receipt (HTTP 200).

    python scripts/send_signed_event.py --ticket T-100 --employee EMP-1001
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.request
import uuid
from datetime import UTC, datetime
from pathlib import Path

CREDENTIAL_ID = "whc-cedar-generic-rest-dev"
TARGET = "/v1/integrations/generic_rest/events"


def main(argv: list[str] | None = None) -> int:
    root = Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(root))
    from core.secret_file import FileSecretProvider
    from integrations.webhook import sign

    parser = argparse.ArgumentParser(description="Send a signed ticket event.")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--ticket", default="T-100")
    parser.add_argument("--employee", default="EMP-1001")
    parser.add_argument("--operation", default="password_reset")
    parser.add_argument("--event-id", default=None)
    parser.add_argument("--secrets-dir", default=str(root / "secrets"))
    args = parser.parse_args(argv)
    if not args.base_url.startswith(("http://127.0.0.1", "http://localhost")):
        parser.error("this development tool only sends to a local stack")

    secret = FileSecretProvider(args.secrets_dir).get("webhook_generic_rest_t1")
    body = json.dumps(
        {
            "external_event_id": args.event_id or f"evt-{uuid.uuid4()}",
            "source_vendor": "generic_rest",
            "event_type": "ticket_created",
            "occurred_at": datetime.now(UTC).isoformat(),
            "ticket_id": args.ticket,
            "claimed_employee_id": args.employee,
            "requested_operation": args.operation,
        }
    ).encode()
    timestamp = str(int(time.time()))
    request = urllib.request.Request(  # noqa: S310 - URL restricted to a local stack above
        args.base_url + TARGET,
        data=body,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Idempotency-Key": f"send-{uuid.uuid4()}",
            "X-TrustDesk-Credential-Id": CREDENTIAL_ID,
            "X-TrustDesk-Timestamp": timestamp,
            "X-TrustDesk-Signature": sign(secret, CREDENTIAL_ID, timestamp, "POST", TARGET, body),
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=5) as response:  # noqa: S310
            print(response.status, response.read().decode())
    except urllib.error.HTTPError as error:
        print(error.code, error.read().decode())
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
