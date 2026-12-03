"""Shared test doubles for the Argos SDK test suite.

Everything here is deterministic: no network, no sleeping, no real clock
unless a test explicitly opts in.
"""

from __future__ import annotations

import json
from typing import Optional

import pytest

from argos import ArgosClient, ArgosConfig, NullDiagnostics
from argos.ports.outbound.clock import Clock
from argos.ports.outbound.spec_source import SpecSource
from argos.ports.outbound.transport import ArgosTransport, TransportRequest, TransportResponse


class FakeClock(Clock):
    """Manually advanceable clock."""

    def __init__(self, now: float = 1_000_000.0):
        self._now = now

    def now(self) -> float:
        return self._now

    def advance(self, seconds: float) -> None:
        self._now += seconds


class InMemoryTransport(ArgosTransport):
    """Records requests and returns canned responses keyed by endpoint.

    A response can be a callable ``(request) -> TransportResponse`` so tests
    can script failures per attempt.
    """

    def __init__(self, responses: Optional[dict] = None):
        self.sent: list[TransportRequest] = []
        self.responses = dict(responses or {})

    def send(self, request: TransportRequest) -> TransportResponse:
        self.sent.append(request)
        for key, response in self.responses.items():
            if key in request.endpoint:
                if callable(response):
                    return response(request)
                return response
        return TransportResponse(status=200, body="{}")

    def endpoints(self) -> list[str]:
        return [r.endpoint for r in self.sent]

    def calls_to(self, needle: str) -> int:
        return sum(1 for r in self.sent if needle in r.endpoint)


class StubSpecSource(SpecSource):
    def __init__(self, payload: Optional[str] = None):
        self.payload = payload
        self.calls = 0

    def fetch(self) -> Optional[str]:
        self.calls += 1
        return self.payload


ENV_ID = "11111111-1111-1111-1111-111111111111"


def make_client(
    transport: ArgosTransport,
    *,
    clock: Optional[Clock] = None,
    spec_source: Optional[SpecSource] = None,
    env_id: str = ENV_ID,
    **cfg,
) -> ArgosClient:
    """Client wired to stubs; bootstrap disabled for determinism."""
    options = {
        "environment_id": env_id,
        "sync_mode": True,
        "auto_bootstrap": False,
    }
    options.update(cfg)
    config = ArgosConfig(api_key="test_key", **options)
    return ArgosClient(
        config,
        transport=transport,
        spec_source=spec_source or StubSpecSource(None),
        clock=clock,
        diagnostics=NullDiagnostics(),
    )


@pytest.fixture
def transport() -> InMemoryTransport:
    return InMemoryTransport()


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def client(transport, clock) -> ArgosClient:
    return make_client(transport, clock=clock)


def load_spec() -> str:
    """Small but representative OpenAPI document used by validator tests."""
    import json

    return json.dumps(
        {
            "openapi": "3.0.0",
            "info": {"title": "test", "version": "1"},
            "components": {
                "schemas": {
                    "Todo": {
                        "type": "object",
                        "required": ["text"],
                        "properties": {
                            "text": {"type": "string", "maxLength": 20},
                        },
                    }
                }
            },
            "paths": {
                "/api/todos": {
                    "get": {
                        "parameters": [
                            {
                                "name": "limit",
                                "in": "query",
                                "required": True,
                                "schema": {"type": "integer"},
                            }
                        ],
                        "responses": {"200": {"description": "ok"}},
                    },
                    "post": {
                        "requestBody": {
                            "content": {
                                "application/json": {
                                    "schema": {"$ref": "#/components/schemas/Todo"}
                                }
                            }
                        },
                        "responses": {"200": {"description": "ok"}},
                    },
                },
                "/api/todos/{id}": {
                    "get": {
                        "parameters": [
                            {
                                "name": "id",
                                "in": "path",
                                "required": True,
                                "schema": {"type": "integer"},
                            }
                        ],
                        "responses": {"200": {"description": "ok"}},
                    }
                },
            },
        }
    )


class StrictIngestTransport(ArgosTransport):
    """Transport that enforces the real ingestion contract.

    Mirrors ``services/ingestion/internal/domain/event.go`` and the handler's
    required headers. It is deliberately unforgiving: any missing v2 field is
    a 400, a blocked body is a 403 ``{"verdict": "BLOCK"}``.
    """

    def __init__(self):
        self.sent: list[TransportRequest] = []
        self.events: list[dict] = []

    def send(self, request: TransportRequest) -> TransportResponse:
        self.sent.append(request)
        if request.endpoint == "/api/v1/ingest/batch":
            return self._batch(request)
        if request.endpoint != "/api/v1/ingest":
            return TransportResponse(200, "{}")
        return self._one(request)

    def _one(self, request: TransportRequest) -> TransportResponse:
        body = request.body or {}
        payload = body.get("payload")
        metadata = body.get("metadata") or {}
        error = _parse_v2(payload, metadata)
        if error:
            return TransportResponse(400, json.dumps({"error": error}))
        self.events.append(payload)
        if _is_blocked(payload):
            return TransportResponse(
                403,
                '{"verdict":"BLOCK","anomaly_score":0.92,"event_id":"evt_block","reason":"xss"}',
            )
        return TransportResponse(
            200,
            '{"verdict":"ALLOW","anomaly_score":0.01,"event_id":"evt_allow","reason":"ok"}',
        )

    def _batch(self, request: TransportRequest) -> TransportResponse:
        body = request.body or {}
        ids = []
        for i, packet in enumerate(body.get("events", [])):
            error = _parse_v2(packet.get("payload"), packet.get("metadata") or {})
            if error:
                return TransportResponse(400, json.dumps({"error": f"event {i}: {error}"}))
            self.events.append(packet["payload"])
            ids.append(f"evt_{i}")
        return TransportResponse(200, json.dumps({"event_ids": ids, "status": "accepted"}))


def _parse_v2(payload, metadata) -> Optional[str]:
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
    if not event.get("timestamp"):
        return "event.timestamp is required"
    actor = payload.get("actor")
    if not isinstance(actor, dict):
        return "actor is required"
    if not actor.get("ip"):
        return "actor.ip is required"
    if not isinstance(payload.get("data"), dict):
        return "data is required"
    if not metadata.get("env_id"):
        return "metadata.env_id is required"
    return None


def _is_blocked(payload: dict) -> bool:

    data = payload.get("data") or {}
    body = data.get("body") or ""
    if isinstance(body, str) and "<script" in body.lower():
        return True
    return "xss" in str(payload.get("event", {}).get("path", "")).lower()


def strict_client(**cfg):
    transport = StrictIngestTransport()
    return make_client(transport, **cfg), transport
