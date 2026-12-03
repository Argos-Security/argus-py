"""Minimal quick start, runnable against the local fake gateway.

Start the fake API, then run this script::

    python test-apps/fake_argos.py &
    ARGOS_API_KEY=test-key \
    ARGOS_ENVIRONMENT_ID=11111111-1111-1111-1111-111111111111 \
    ARGOS_BASE_URL=http://127.0.0.1:19090 \
    python examples/quickstart.py
"""

from __future__ import annotations

import os

from argos import create_client

client = create_client(
    api_key=os.environ.get("ARGOS_API_KEY", "test-key"),
    base_url=os.environ.get("ARGOS_BASE_URL", "http://127.0.0.1:19090"),
    environment_id=os.environ.get(
        "ARGOS_ENVIRONMENT_ID", "11111111-1111-1111-1111-111111111111"
    ),
)

try:
    allowed = client.ingest(
        {
            "event_type": "login",
            "user_id": "user123",
            "client_ip": "203.0.113.7",
            "status": "success",
        }
    )
    print(f"allowed event: id={allowed.id} signal={allowed.signal} score={allowed.anomaly_score}")

    blocked = client.ingest(
        {
            "event_type": "http_request",
            "method": "POST",
            "path": "/comments",
            "user_id": "user123",
            "client_ip": "203.0.113.7",
            "data": {"body": "<script>alert(1)</script>"},
        }
    )
    print(f"malicious event: id={blocked.id} signal={blocked.signal} reason={blocked.decision['reason']}")
finally:
    client.close()
