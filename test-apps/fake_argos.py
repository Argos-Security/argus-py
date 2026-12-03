#!/usr/bin/env python3
"""Deterministic local stand-in for the Argos gateway.

Used by the integration jobs and the demo apps. It enforces the same v2
event shape as ``services/ingestion/internal/domain/event.go`` and returns
``403 {"verdict": "BLOCK"}`` for XSS payloads. Standard library only.

Run::

    python test-apps/fake_argos.py            # listens on 127.0.0.1:19090
"""

from __future__ import annotations

import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ENV_ID = "11111111-1111-1111-1111-111111111111"

SPEC = {
    "openapi": "3.0.0",
    "info": {"title": "fake", "version": "1"},
    "paths": {
        "/": {"get": {"responses": {"200": {"description": "ok"}}}},
        "/api/todos": {
            "get": {"responses": {"200": {"description": "ok"}}},
            "post": {
                "requestBody": {
                    "content": {
                        "application/json": {
                            "schema": {
                                "type": "object",
                                "required": ["text"],
                                "properties": {"text": {"type": "string"}},
                            }
                        }
                    }
                },
                "responses": {"200": {"description": "ok"}},
            },
        },
    },
}


def parse_v2(payload: object) -> str | None:
    if not isinstance(payload, dict):
        return "payload is required"
    if payload.get("schema_version") != 2:
        return "schema_version must be 2"
    event = payload.get("event")
    if not isinstance(event, dict):
        return "event is required"
    for field in ("type", "method", "path"):
        if not event.get(field):
            return f"event.{field} is required"
    actor = payload.get("actor")
    if not isinstance(actor, dict):
        return "actor is required"
    if not actor.get("ip"):
        return "actor.ip is required"
    return None


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):  # keep CI logs readable
        pass

    def _json(self, status: int, body: object) -> None:
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):  # noqa: N802
        path = self.path.split("?", 1)[0]
        if path == "/health":
            return self._json(200, {"status": "ok"})
        if path == "/api/v1/me":
            return self._json(200, {"environment_id": ENV_ID})
        if path == "/api/v1/spec":
            return self._json(200, {"spec": json.dumps(SPEC)})
        if path.endswith("/check"):
            return self._json(200, {"blocked": False, "reason": ""})
        if path == "/api/v1/admin/blocklist":
            return self._json(200, [])
        return self._json(200, {})

    def do_POST(self):  # noqa: N802
        path = self.path.split("?", 1)[0]
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b""
        try:
            body = json.loads(raw or b"{}")
        except json.JSONDecodeError:
            return self._json(400, {"error": "invalid json"})

        if self.headers.get("X-API-Key") in (None, ""):
            return self._json(400, {"error": "X-API-Key is required"})
        if self.headers.get("X-Environment-ID") in (None, ""):
            return self._json(400, {"error": "X-Environment-ID is required"})
        if self.headers.get("Authorization"):
            return self._json(400, {"error": "Authorization must not be used"})

        if path == "/api/v1/ingest":
            payload = body.get("payload")
            error = parse_v2(payload)
            if error:
                return self._json(400, {"error": error})
            if _blocked(payload):
                return self._json(
                    403,
                    {
                        "verdict": "BLOCK",
                        "anomaly_score": 0.97,
                        "event_id": "evt_blocked",
                        "reason": "xss payload",
                    },
                )
            return self._json(
                200,
                {
                    "verdict": "ALLOW",
                    "anomaly_score": 0.02,
                    "event_id": "evt_allowed",
                    "reason": "ok",
                },
            )

        if path == "/api/v1/ingest/batch":
            packets = body.get("events") or []
            ids = []
            for packet in packets:
                error = parse_v2(packet.get("payload"))
                if error:
                    return self._json(400, {"error": error})
                ids.append(f"evt_{len(ids)}")
            return self._json(200, {"event_ids": ids, "status": "accepted"})

        if path == "/api/v1/admin/blocklist":
            return self._json(200, {"id": "fake-entry", "type": "ip", "value": "203.0.113.7"})

        return self._json(200, {})

    def do_DELETE(self):  # noqa: N802
        return self._json(200, {})


def _blocked(payload: dict) -> bool:
    body = (payload.get("data") or {}).get("body") or ""
    return "<script" in body.lower()


def main() -> None:
    port = int(os.environ.get("FAKE_ARGOS_PORT", "19090"))
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"fake argos listening on 127.0.0.1:{port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
