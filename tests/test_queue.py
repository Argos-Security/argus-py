"""Background queue tests: chunking, overflow, failure re-queue, shutdown."""

from __future__ import annotations

import time

from conftest import ENV_ID, InMemoryTransport, StubSpecSource, make_client

from argos import ArgosClient, ArgosConfig, NullDiagnostics
from argos.ports.outbound.transport import TransportResponse


def _batch_payloads(transport: InMemoryTransport) -> list[list[dict]]:
    return [
        [event["payload"] for event in req.body["events"]]
        for req in transport.sent
        if req.endpoint.endswith("/ingest/batch")
    ]


class TestQueueFlush:
    def test_single_event_uses_single_ingest_endpoint(self):
        t = InMemoryTransport()
        client = make_client(t)
        client.queue_event({"event_type": "nav", "client_ip": "203.0.113.5"})
        events = client.flush_queue()
        assert len(events) == 1
        assert t.endpoints()[-1] == "/api/v1/ingest"

    def test_batch_size_chunks_flush(self):
        t = InMemoryTransport()
        client = make_client(t, batch_size=2)
        for i in range(5):
            client.queue_event({"event_type": "e", "user_id": str(i), "client_ip": "203.0.113.5"})
        client.flush_queue()
        payloads = _batch_payloads(t)
        assert [len(chunk) for chunk in payloads] == [2, 2]
        assert all(chunk[0]["schema_version"] == 2 for chunk in payloads)
        # Remaining single event is sent through /ingest, not a 1-item batch.
        assert t.endpoints().count("/api/v1/ingest") == 1

    def test_queue_overflow_drops_oldest(self):
        t = InMemoryTransport()
        client = make_client(t, queue_size=2, batch_size=2)
        for i in range(3):
            client.queue_event({"event_type": "e", "user_id": str(i), "client_ip": "203.0.113.5"})
        client.flush_queue()
        assert [p["actor"]["user_id"] for p in _batch_payloads(t)[-1]] == ["1", "2"]

    def test_failed_flush_requeues_events(self):
        t = InMemoryTransport()
        client = make_client(t, batch_size=2)
        client.queue_event({"event_type": "e", "user_id": "1", "client_ip": "203.0.113.5"})
        client.queue_event({"event_type": "e", "user_id": "2", "client_ip": "203.0.113.5"})
        t.responses["/ingest"] = TransportResponse(500, "{}")
        assert client.flush_queue() == []
        # Next flush after the backend recovers delivers them.
        t.responses.clear()
        client.flush_queue()
        assert [p["actor"]["user_id"] for p in _batch_payloads(t)[-1]] == ["1", "2"]

    def test_flush_empty_returns_empty(self):
        client = make_client(InMemoryTransport())
        assert client.flush_queue() == []

    def test_enqueue_after_close_is_ignored(self):
        t = InMemoryTransport()
        client = make_client(t)
        client.close()
        client.queue_event({"event_type": "e", "user_id": "1", "client_ip": "203.0.113.5"})
        assert client.flush_queue() == []
        assert t.sent == []


class TestBackgroundWorker:
    def test_worker_flushes_periodically(self):
        t = InMemoryTransport()
        client = ArgosClient(
            ArgosConfig(
                api_key="k",
                environment_id=ENV_ID,
                auto_bootstrap=False,
                flush_interval=0.02,
                batch_size=10,
                sync_mode=False,
            ),
            transport=t,
            spec_source=StubSpecSource(None),
            diagnostics=NullDiagnostics(),
        )
        try:
            client.queue_event({"event_type": "worker", "client_ip": "203.0.113.5"})
            deadline = time.time() + 2
            while time.time() < deadline and not t.sent:
                time.sleep(0.01)
            assert t.sent, "worker did not flush"
        finally:
            client.close()

    def test_close_flushes_pending(self):
        t = InMemoryTransport()
        client = make_client(t, sync_mode=False, flush_interval=60.0)
        client.queue_event({"event_type": "shutdown", "client_ip": "203.0.113.5"})
        client.close()
        assert t.sent, "close did not flush pending events"
        # Idempotent close.
        client.close()
