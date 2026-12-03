"""Ingestion tests against a strict v2-parser mock (not a permissive stub)."""

from __future__ import annotations

import asyncio
import json
import time

import pytest
from conftest import (
    InMemoryTransport,
    StubSpecSource,
    load_spec,
    make_client,
    strict_client,
)

from argos import (
    ArgosAPIError,
    ArgosAuthenticationError,
    ArgosRateLimitError,
    ArgosValidationError,
    ValidationError,
)
from argos.ports.outbound.transport import TransportResponse

VALID_FLAT = {
    "event_type": "login",
    "user_id": "user123",
    "status": "success",
    "client_ip": "203.0.113.7",
}


class TestV2Contract:
    def test_readme_flat_event_is_normalised_and_accepted(self):
        client, transport = strict_client()
        event = client.ingest(dict(VALID_FLAT))
        assert event.signal == "ALLOW"
        sent = transport.events[-1]
        assert sent["schema_version"] == 2
        assert sent["event"]["type"] == "login"
        assert sent["event"]["method"] == "POST"
        assert sent["event"]["path"] == "/"
        assert sent["event"]["timestamp"]
        assert sent["actor"]["ip"] == "203.0.113.7"
        assert sent["actor"]["user_id"] == "user123"
        assert sent["data"] == {}

    def test_metadata_client_ip_is_used_when_event_has_none(self):
        client, transport = strict_client()
        client.ingest(
            {"event_type": "login", "user_id": "u"},
            metadata={"client_ip": "198.51.100.9"},
        )
        assert transport.events[-1]["actor"]["ip"] == "198.51.100.9"

    def test_explicit_v2_payload_passes_through(self):
        client, transport = strict_client()
        v2 = {
            "schema_version": 2,
            "event": {
                "type": "http_request",
                "method": "GET",
                "path": "/api/todos",
                "timestamp": "2026-01-02T03:04:05Z",
            },
            "actor": {"ip": "203.0.113.8", "user_id": "u", "ua": "pytest"},
            "data": {"query": {"limit": "5"}, "headers": {}, "body": ""},
            "performance": {"status_code": 200, "latency_ms": 3},
        }
        client.ingest(v2)
        sent = transport.events[-1]
        assert sent["event"] == v2["event"]
        assert sent["performance"] == {"status_code": 200, "latency_ms": 3}

    def test_missing_event_type_is_rejected_client_side(self):
        client, transport = strict_client()
        with pytest.raises(ArgosValidationError) as exc:
            client.ingest({"user_id": "u", "client_ip": "203.0.113.7"})
        assert "event.type" in str(exc.value)
        assert transport.sent == []

    def test_missing_actor_ip_is_rejected_client_side(self):
        client, transport = strict_client()
        with pytest.raises(ArgosValidationError) as exc:
            client.ingest({"event_type": "login", "user_id": "u"})
        assert "actor.ip" in str(exc.value)
        assert transport.sent == []

    def test_missing_environment_is_rejected_client_side(self):
        client, transport = strict_client(env_id="")
        with pytest.raises(ArgosValidationError) as exc:
            client.ingest(dict(VALID_FLAT))
        assert "env_id" in str(exc.value)
        assert transport.sent == []

    def test_flat_event_mapping_keeps_data_and_performance(self):
        client, transport = strict_client()
        client.ingest(
            {
                **VALID_FLAT,
                "data": {"body": "hi", "query": {"a": "1"}},
                "performance": {"status_code": 201, "latency_ms": 12},
            }
        )
        sent = transport.events[-1]
        assert sent["data"] == {"body": "hi", "query": {"a": "1"}}
        assert sent["performance"]["status_code"] == 201


class TestBlockedResponse:
    def test_403_block_is_surfaced_as_a_verdict(self):
        client, transport = strict_client()
        event = client.ingest(
            {
                "event_type": "http_request",
                "method": "POST",
                "path": "/api/todos",
                "user_id": "u",
                "client_ip": "203.0.113.7",
                "data": {"body": '<script>alert("xss")</script>'},
            }
        )
        assert event.signal == "BLOCK"
        assert event.decision["reason"] == "xss"
        assert event.anomaly_score == 0.92
        assert event.id == "evt_block"
        assert len(transport.events) == 1

    def test_allow_response_is_surfaced(self):
        client, _ = strict_client()
        event = client.ingest(dict(VALID_FLAT))
        assert event.signal == "ALLOW"
        assert event.id == "evt_allow"


class TestBatchContract:
    def test_batch_uses_strict_v2_shape(self):
        client, transport = strict_client()
        events = client.ingest_batch([dict(VALID_FLAT), {**VALID_FLAT, "user_id": "u2"}])
        assert [e.id for e in events] == ["evt_0", "evt_1"]
        assert all(e["schema_version"] == 2 for e in transport.events)

    def test_invalid_batch_event_is_rejected_before_network(self):
        client, transport = strict_client()
        with pytest.raises(ArgosValidationError) as exc:
            client.ingest_batch([{"user_id": "u", "client_ip": "203.0.113.7"}])
        assert "event.type" in str(exc.value)
        assert transport.sent == []


class TestIngestErrors:
    def test_invalid_ip_raises_validation_error_before_network(self):
        t = InMemoryTransport()
        client = make_client(t)
        with pytest.raises(ValidationError):
            client.ingest({**VALID_FLAT, "ip_address": "not-an-ip"})
        assert t.sent == []

    def test_500_maps_to_api_error(self):
        t = InMemoryTransport({"/api/v1/ingest": TransportResponse(500, "boom")})
        client = make_client(t)
        with pytest.raises(ArgosAPIError) as exc:
            client.ingest(dict(VALID_FLAT))
        assert exc.value.status_code == 500

    def test_401_maps_to_authentication_error(self):
        t = InMemoryTransport({"/api/v1/ingest": TransportResponse(401, "")})
        client = make_client(t)
        with pytest.raises(ArgosAuthenticationError):
            client.ingest(dict(VALID_FLAT))

    def test_429_maps_to_rate_limit_error_with_retry_after(self):
        t = InMemoryTransport({"/api/v1/ingest": TransportResponse(429, "", retry_after_secs=7.0)})
        client = make_client(t)
        with pytest.raises(ArgosRateLimitError) as exc:
            client.ingest(dict(VALID_FLAT))
        assert exc.value.retry_after == 7.0

    def test_malformed_json_body_yields_empty_event(self):
        t = InMemoryTransport({"/api/v1/ingest": TransportResponse(200, "not json")})
        client = make_client(t)
        assert client.ingest(dict(VALID_FLAT)).id is None

    def test_async_shim(self):
        client, _ = strict_client()
        event = asyncio.run(client.aingest(dict(VALID_FLAT)))
        assert event.signal == "ALLOW"


class TestAutoBlock:
    def test_block_verdict_populates_cache_and_posts_block(self):
        client, transport = strict_client(auto_block_on_block=True)
        client.ingest(
            {
                "event_type": "http_request",
                "method": "POST",
                "path": "/api/todos",
                "user_id": "u",
                "client_ip": "203.0.113.10",
                "data": {"body": "<script>x</script>"},
            }
        )
        assert client.is_blocked("203.0.113.10") == (True, "Auto-blocked: BLOCK verdict")
        deadline = time.time() + 2
        while time.time() < deadline and not any(
            r.endpoint.endswith("/blocklist") for r in transport.sent
        ):
            time.sleep(0.01)
        assert any(r.endpoint.endswith("/blocklist") for r in transport.sent)

    def test_auto_block_disabled_sends_no_block_request(self):
        client, transport = strict_client()
        client.ingest(
            {
                "event_type": "http_request",
                "method": "POST",
                "path": "/api/todos",
                "user_id": "u",
                "client_ip": "203.0.113.12",
                "data": {"body": "<script>x</script>"},
            }
        )
        assert not any("/api/v1/admin/blocklist" in r.endpoint for r in transport.sent)

    def test_auto_block_uses_configured_ttl(self):
        from conftest import FakeClock

        clock = FakeClock()
        client, transport = strict_client(clock=clock, auto_block_on_block=True, auto_block_ttl=1.0)
        client.ingest(
            {
                "event_type": "http_request",
                "method": "POST",
                "path": "/api/todos",
                "user_id": "u",
                "client_ip": "203.0.113.11",
                "data": {"body": "<script>x</script>"},
            }
        )
        assert client.is_blocked("203.0.113.11")[0] is True
        deadline = time.time() + 2
        while time.time() < deadline and not any(
            r.endpoint.endswith("/blocklist") for r in transport.sent
        ):
            time.sleep(0.01)
        clock.advance(2)
        assert client.is_blocked("203.0.113.11") == (False, "")


class TestSpecValidationStamping:
    def _client(self, spec_source):
        transport = InMemoryTransport()
        client = make_client(transport, spec_source=spec_source)
        client.spec_validator.initialize()
        return transport, client

    def test_valid_request_gets_validation_metadata(self):
        t, client = self._client(StubSpecSource(load_spec()))
        client.ingest(
            {
                "event_type": "http_request",
                "method": "GET",
                "path": "/api/todos",
                "user_id": "u",
                "client_ip": "203.0.113.7",
                "data": {"query": {"limit": "5"}},
            }
        )
        stamped = json.loads(t.sent[-1].body["metadata"]["sdk_validation"])
        assert stamped["valid"] is True
        assert stamped["matched_path"] == "/api/todos"

    def test_unknown_route_is_reported_not_enforced(self):
        t, client = self._client(StubSpecSource(load_spec()))
        client.ingest(
            {
                "event_type": "http_request",
                "method": "GET",
                "path": "/nope",
                "user_id": "u",
                "client_ip": "203.0.113.7",
            }
        )
        stamped = json.loads(t.sent[-1].body["metadata"]["sdk_validation"])
        assert stamped["valid"] is False
        assert stamped["violations"][0]["type"] == "UNKNOWN_ROUTE"

    def test_validation_never_breaks_ingest_when_spec_missing(self):
        t, client = self._client(StubSpecSource(None))
        event = client.ingest(
            {
                "event_type": "http_request",
                "method": "GET",
                "path": "/anything",
                "user_id": "u",
                "client_ip": "203.0.113.7",
            }
        )
        assert "sdk_validation" not in t.sent[-1].body["metadata"]
        assert event is not None

    def test_query_string_is_parsed_for_validation(self):
        t, client = self._client(StubSpecSource(load_spec()))
        client.ingest(
            {
                "event_type": "http_request",
                "method": "GET",
                "path": "/api/todos",
                "user_id": "u",
                "client_ip": "203.0.113.7",
                "data": {"query": "limit=5"},
            }
        )
        stamped = json.loads(t.sent[-1].body["metadata"]["sdk_validation"])
        assert stamped["valid"] is True

    def test_body_schema_violation_reported(self):
        t, client = self._client(StubSpecSource(load_spec()))
        client.ingest(
            {
                "event_type": "http_request",
                "method": "POST",
                "path": "/api/todos",
                "user_id": "u",
                "client_ip": "203.0.113.7",
                "data": {"body": '{"text": 123456}'},
            }
        )
        stamped = json.loads(t.sent[-1].body["metadata"]["sdk_validation"])
        assert stamped["valid"] is False
        assert any(v["type"] == "INVALID_BODY" for v in stamped["violations"])
