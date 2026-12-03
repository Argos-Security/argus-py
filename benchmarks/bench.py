#!/usr/bin/env python3
"""Micro-benchmarks for the claims in README.md.

Run with::

    uv run python benchmarks/bench.py

Numbers are wall-clock medians on the machine running this script; they are
recorded in docs/benchmarks.md. Nothing here is a load test: each section
isolates one SDK cost (queueing, normalization, cache lookup, HTTP round-trip).
"""

from __future__ import annotations

import gc
import json
import platform
import statistics
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from argos import ArgosClient, ArgosConfig, BlocklistCache, NullDiagnostics  # noqa: E402
from argos.domain.events import normalize_event_payload  # noqa: E402
from argos.ports.outbound.spec_source import SpecSource  # noqa: E402
from argos.ports.outbound.transport import (  # noqa: E402
    ArgosTransport,
    TransportRequest,
    TransportResponse,
)

ENV_ID = "11111111-1111-1111-1111-111111111111"
FLAT = {"event_type": "login", "user_id": "u", "client_ip": "203.0.113.7"}


class NullSpec(SpecSource):
    def fetch(self):
        return None


class MemoryTransport(ArgosTransport):
    def send(self, request: TransportRequest) -> TransportResponse:
        return TransportResponse(
            status=200,
            body='{"verdict":"ALLOW","event_id":"e","anomaly_score":0.01}',
        )


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def do_GET(self):  # noqa: N802
        self._reply()

    def do_POST(self):  # noqa: N802
        length = int(self.headers.get("Content-Length") or 0)
        if length:
            self.rfile.read(length)
        self._reply()

    def _reply(self):
        body = b'{"verdict":"ALLOW","event_id":"e","anomaly_score":0.01}'
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def bench(label: str, fn, *, number: int, repeat: int = 7) -> dict:
    samples = []
    for _ in range(repeat):
        gc.collect()
        gc.disable()
        start = time.perf_counter_ns()
        for _ in range(number):
            fn()
        elapsed = time.perf_counter_ns() - start
        gc.enable()
        samples.append(elapsed / number)
    median = statistics.median(samples)
    return {
        "benchmark": label,
        "iterations": number,
        "median_ns_per_op": round(median, 1),
        "p95_ns_per_op": round(sorted(samples)[-2], 1),
        "ops_per_sec": round(1_000_000_000 / median, 1),
    }


def make_client(**cfg) -> ArgosClient:
    config = ArgosConfig(
        api_key="bench",
        environment_id=ENV_ID,
        auto_bootstrap=False,
        sync_mode=True,
        **cfg,
    )
    return ArgosClient(
        config,
        transport=MemoryTransport(),
        spec_source=NullSpec(),
        diagnostics=NullDiagnostics(),
    )


def main() -> None:
    results = []
    cache = BlocklistCache(60.0)
    cache.set("ip:203.0.113.7", True, "bench")
    results.append(bench("cache_hit", lambda: cache.get("ip:203.0.113.7"), number=200_000))
    results.append(bench("cache_miss", lambda: cache.get("ip:10.0.0.1"), number=200_000))

    client = make_client()
    results.append(
        bench(
            "normalize_v2_payload",
            lambda: normalize_event_payload(FLAT, None),
            number=50_000,
        )
    )
    results.append(bench("queue_enqueue", lambda: client.queue_event(FLAT), number=100_000))

    ingest_client = make_client()
    ingest_payload = {"event_type": "login", "user_id": "u", "client_ip": "203.0.113.7"}
    results.append(
        bench(
            "ingest_in_memory_transport",
            lambda: ingest_client.ingest(dict(ingest_payload)),
            number=20_000,
        )
    )

    # Real loopback HTTP round-trip through urllib, retries disabled.
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(
        target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True
    )
    thread.start()
    http_client = ArgosClient(
        ArgosConfig(
            api_key="bench",
            base_url=f"http://127.0.0.1:{server.server_address[1]}",
            environment_id=ENV_ID,
            auto_bootstrap=False,
            sync_mode=True,
            max_retries=0,
        ),
        spec_source=NullSpec(),
        diagnostics=NullDiagnostics(),
    )
    try:
        results.append(
            bench(
                "ingest_loopback_http",
                lambda: http_client.ingest(dict(ingest_payload)),
                number=2_000,
            )
        )
    finally:
        http_client.close()
        server.shutdown()
        server.server_close()

    meta = {
        "python": platform.python_version(),
        "platform": platform.platform(),
        "machine": platform.machine(),
        "results": results,
    }
    print(json.dumps(meta, indent=2))


if __name__ == "__main__":
    main()
