"""Configuration, models, and public-surface tests."""

from __future__ import annotations

import inspect

import pytest
from conftest import InMemoryTransport, StubSpecSource, make_client

import argos
from argos import (
    ArgosClient,
    ArgosConfig,
    BlocklistEntry,
    BlockStatus,
    Decision,
    Event,
    InvalidVerdictError,
    NullDiagnostics,
    Verdict,
    normalize_event_response,
)
from argos.ports.outbound.transport import TransportRequest, TransportResponse


class TestArgosConfig:
    def test_api_key(self):
        assert ArgosConfig(api_key="test_key").api_key == "test_key"

    def test_default_values(self):
        config = ArgosConfig(api_key="k")
        assert config.max_retries == 3
        assert config.circuit_breaker_threshold == 5
        assert config.batch_size == 50
        assert config.blocklist_cache_ttl == 60.0
        assert config.auto_bootstrap is True

    def test_from_string(self):
        client = make_client(InMemoryTransport())
        assert client.config.api_key == "test_key"
        assert client.config.base_url == "https://api.argossecops.com"

    def test_from_dict(self):
        client = ArgosClient(
            {
                "api_key": "test_key",
                "base_url": "http://custom",
                "environment_id": "11111111-1111-1111-1111-111111111111",
                "sync_mode": True,
                "auto_bootstrap": False,
            },
            transport=InMemoryTransport(),
            spec_source=StubSpecSource(None),
            diagnostics=NullDiagnostics(),
        )
        assert client.config.api_key == "test_key"
        assert client.config.base_url == "http://custom"

    def test_create_client_accepts_kwargs_and_does_not_fetch_when_disabled(self):
        transport = InMemoryTransport()
        client = ArgosClient(
            ArgosConfig(
                api_key="k",
                auto_bootstrap=False,
                sync_mode=True,
                environment_id="11111111-1111-1111-1111-111111111111",
            ),
            transport=transport,
            spec_source=StubSpecSource(None),
            diagnostics=NullDiagnostics(),
        )
        assert transport.sent == []
        client.close()


class TestVersion:
    def test_version_is_single_sourced(self):
        assert argos.__version__ == "1.4.0"

    def test_user_agent_uses_version(self):
        from argos.adapters.http.transport import UrllibArgosTransport
        from argos.domain.resilience import CircuitBreaker

        cfg = ArgosConfig(api_key="k")
        t = UrllibArgosTransport(cfg, CircuitBreaker(), lambda: "")
        assert t._build_headers({})["User-Agent"] == f"Argos-Python-SDK/{argos.__version__}"


class TestDecision:
    def test_allowed(self):
        d = Decision(verdict="Allow", reason="No policy matched")
        assert d.is_allowed and not d.is_blocked

    def test_blocked(self):
        d = Decision(verdict="Block", reason="Matched policy")
        assert d.is_blocked and not d.is_allowed

    def test_pending(self):
        assert Decision(verdict="Pending").is_pending

    def test_invalid_verdict(self):
        with pytest.raises(InvalidVerdictError):
            Decision(verdict="nope")

    def test_to_dict(self):
        assert Decision("allow", "ok").to_dict() == {"verdict": "allow", "reason": "ok"}


class TestEvent:
    def test_aliases(self):
        e = Event(id="evt_1", signal="allow")
        assert e.id == "evt_1"
        assert e.event_id == "evt_1"
        assert e.verdict == "allow"

    def test_normalize_full_response(self):
        event = normalize_event_response(
            {
                "eventID": "e1",
                "verdict": "block",
                "sessionID": "s1",
                "environmentID": "env",
                "anomalyScore": 0.93,
                "payload": {"event_type": "login"},
                "decision": {"reason": "xss"},
            }
        )
        assert event.id == "e1"
        assert event.signal == "BLOCK"
        assert event.session_id == "s1"
        assert event.environment_id == "env"
        assert event.anomaly_score == 0.93
        assert event.event_type == "login"
        assert event.to_dict()["signal"] == "BLOCK"

    def test_normalize_non_dict_is_empty_event(self):
        assert normalize_event_response("nope").id is None  # type: ignore[arg-type]


class TestVerdict:
    @pytest.mark.parametrize("raw", ["BLOCK", "block", "Block"])
    def test_is_block_case_insensitive(self, raw):
        assert Verdict.is_block(raw)

    @pytest.mark.parametrize("raw", [None, "", "ALLOW", "FLAG"])
    def test_is_block_false(self, raw):
        assert not Verdict.is_block(raw)


class TestBlocklistModels:
    def test_entry(self):
        e = BlocklistEntry(id="1", type="ip", value="1.2.3.4")
        assert e.is_ip and not e.is_user
        assert e.to_dict()["value"] == "1.2.3.4"

    def test_status(self):
        s = BlockStatus(ip_blocked=True, ip_reason="x")
        assert s.to_dict()["ip_reason"] == "x"


class TestPublicSurface:
    def test_exports_are_importable(self):
        for name in argos.__all__:
            assert hasattr(argos, name), name

    def test_async_shims_exist(self):
        for name in ("aingest", "aqueue_event", "ais_blocked", "ahealth_check"):
            assert inspect.iscoroutinefunction(getattr(ArgosClient, name))

    def test_create_middleware_rejects_without_framework(self, monkeypatch):
        import builtins

        import argos.middleware.base as base

        real_import = builtins.__import__

        def deny(name, *a, **kw):
            if name.startswith(("fastapi", "starlette", "flask")):
                raise ImportError(name)
            return real_import(name, *a, **kw)

        monkeypatch.setattr(builtins, "__import__", deny)
        with pytest.raises(ImportError):
            base.create_middleware(make_client(InMemoryTransport()), mode="async")

    def test_client_repr(self):
        client = make_client(InMemoryTransport())
        assert "ArgosClient" in repr(client)

    def test_transport_response_success(self):
        assert TransportResponse(200, "{}").is_success
        assert not TransportResponse(500, "{}").is_success

    def test_transport_request_defaults(self):
        req = TransportRequest(method="GET", endpoint="/x")
        assert req.body is None and req.query is None and req.extra_headers == {}
