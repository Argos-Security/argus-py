"""Transport tests against a real loopback HTTP server (no external network)."""

from __future__ import annotations

import json
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from argos import ArgosCircuitOpenError, ArgosConfig, ArgosError
from argos.adapters.http import UrllibArgosTransport
from argos.domain.resilience import CircuitBreaker, CircuitBreakerConfig
from argos.ports.outbound.transport import TransportRequest


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):  # silence
        pass

    def _reply(self, status: int, body: str, headers: dict | None = None):
        data = body.encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):  # noqa: N802
        self._handle()

    def do_POST(self):  # noqa: N802
        self._handle()

    def do_DELETE(self):  # noqa: N802
        self._handle()

    def _handle(self):
        server = self.server
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length).decode() if length else ""
        server.requests.append(  # type: ignore[attr-defined]
            {
                "method": self.command,
                "path": self.path,
                "headers": {k.lower(): v for k, v in self.headers.items()},
                "body": body,
            }
        )
        script = server.script  # type: ignore[attr-defined]
        status, payload, extra = script.pop(0) if script else (200, '{"ok":true}', {})
        if status == "sleep":
            import time

            time.sleep(float(payload))
            self._reply(200, "{}")
            return
        self._reply(status, payload, extra)


@pytest.fixture
def server():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    srv.daemon_threads = True
    srv.requests = []  # type: ignore[attr-defined]
    srv.script = []  # type: ignore[attr-defined]
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    try:
        yield srv
    finally:
        srv.shutdown()
        srv.server_close()
        thread.join(timeout=2)


def _transport(server, **cfg):
    config = ArgosConfig(
        api_key="secret",
        base_url=f"http://127.0.0.1:{server.server_address[1]}",
        timeout=cfg.pop("timeout", 2.0),
        retry_jitter=False,
        **cfg,
    )
    breaker = CircuitBreaker(
        CircuitBreakerConfig(threshold=cfg.get("circuit_breaker_threshold", 5))
    )
    return UrllibArgosTransport(config, breaker, lambda: "env-1"), breaker


class TestTransport:
    def test_success_and_headers(self, server):
        t, _ = _transport(server)
        res = t.send(TransportRequest(method="GET", endpoint="/api/v1/me"))
        assert res.status == 200
        assert res.is_success
        req = server.requests[-1]
        assert req["headers"]["x-api-key"] == "secret"
        assert req["headers"]["x-environment-id"] == "env-1"
        assert req["headers"]["x-argos-schema-version"] == "2"
        assert req["headers"]["user-agent"].startswith("Argos-Python-SDK/")
        # Contract: API key + environment ID, never Authorization.
        assert "authorization" not in req["headers"]
        assert req["headers"]["x-api-key"] == "secret"
        assert req["headers"]["x-environment-id"] == "env-1"

    def test_query_and_json_body(self, server):
        t, _ = _transport(server)
        t.send(
            TransportRequest(
                method="POST",
                endpoint="/api/v1/ingest",
                body={"a": 1},
                query={"ip": "1.2.3.4", "x": "a b"},
            )
        )
        req = server.requests[-1]
        assert "ip=1.2.3.4" in req["path"]
        assert "x=a+b" in req["path"]
        assert json.loads(req["body"]) == {"a": 1}

    def test_retries_500_then_succeeds(self, server):
        server.script = [(500, "{}", {}), (500, "{}", {})]
        t, breaker = _transport(server, max_retries=3, retry_base_delay=0.0)
        res = t.send(TransportRequest(method="GET", endpoint="/x"))
        assert res.status == 200
        assert len(server.requests) == 3
        assert not breaker.is_open()

    def test_exhausted_retries_trips_breaker(self, server):
        server.script = [(500, "{}", {}) for _ in range(5)]
        t, breaker = _transport(
            server, max_retries=1, retry_base_delay=0.0, circuit_breaker_threshold=1
        )
        res = t.send(TransportRequest(method="GET", endpoint="/x"))
        assert res.status == 500
        assert len(server.requests) == 2
        assert breaker.is_open()

    def test_client_error_is_not_retried(self, server):
        server.script = [(401, "{}", {})]
        t, _ = _transport(server, max_retries=3, retry_base_delay=0.0)
        res = t.send(TransportRequest(method="GET", endpoint="/x"))
        assert res.status == 401
        assert len(server.requests) == 1

    def test_429_preserves_retry_after(self, server):
        server.script = [(429, "{}", {"Retry-After": "12"})]
        t, _ = _transport(server)
        res = t.send(TransportRequest(method="GET", endpoint="/x"))
        assert res.status == 429
        assert res.retry_after_secs == 12.0

    def test_open_breaker_prevents_request(self, server):
        t, breaker = _transport(server, circuit_breaker_threshold=1)
        breaker.record_failure()
        with pytest.raises(ArgosCircuitOpenError):
            t.send(TransportRequest(method="GET", endpoint="/x"))
        assert server.requests == []

    def test_connection_error_raises_after_retries(self):
        # Reserve and release a port so nothing is listening on it.
        sock = socket.socket()
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        sock.close()

        config = ArgosConfig(
            api_key="k",
            base_url=f"http://127.0.0.1:{port}",
            timeout=0.2,
            max_retries=1,
            retry_base_delay=0.0,
            retry_jitter=False,
        )
        t = UrllibArgosTransport(config, CircuitBreaker(), lambda: "")
        with pytest.raises(ArgosError):
            t.send(TransportRequest(method="GET", endpoint="/x"))
