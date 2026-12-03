"""Bootstrap tests: construction must never block on the network."""

from __future__ import annotations

import time

from conftest import ENV_ID, InMemoryTransport, StubSpecSource, load_spec

from argos import ArgosClient, ArgosConfig, NullDiagnostics
from argos.ports.outbound.transport import TransportResponse


def test_construction_returns_before_network_completes():
    t = InMemoryTransport(
        {
            "/api/v1/me": TransportResponse(200, f'{{"environment_id":"{ENV_ID}"}}'),
            "/api/v1/spec": TransportResponse(200, '{"spec": "{}"}'),
        }
    )
    started = time.perf_counter()
    client = ArgosClient(
        ArgosConfig(api_key="k", sync_mode=True),
        transport=t,
        spec_source=StubSpecSource(load_spec()),
        diagnostics=NullDiagnostics(),
    )
    elapsed = time.perf_counter() - started
    try:
        # Construction is local work only; the bootstrap thread does the I/O.
        assert elapsed < 0.2
        deadline = time.time() + 2
        while time.time() < deadline and client.get_environment_id() != ENV_ID:
            time.sleep(0.01)
        assert client.get_environment_id() == ENV_ID
        deadline = time.time() + 2
        while time.time() < deadline and not client.spec_validator.is_loaded:
            time.sleep(0.01)
        assert client.spec_validator.is_loaded
    finally:
        client.close()


def test_bootstrap_disabled_makes_no_requests():
    t = InMemoryTransport()
    client = ArgosClient(
        ArgosConfig(api_key="k", auto_bootstrap=False, sync_mode=True),
        transport=t,
        spec_source=StubSpecSource(None),
        diagnostics=NullDiagnostics(),
    )
    time.sleep(0.05)
    assert t.sent == []
    client.close()
