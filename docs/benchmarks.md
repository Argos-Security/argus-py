# Benchmarks

Measured on the machine used to build this release:

| | |
|---|---|
| CPU | AMD Ryzen 7 7435HS (16 threads) |
| Kernel | Linux 7.3.6-zen1-1-zen x86_64 |
| Python | 3.12.16 (CPython, `uv` environment) |

Reproduce with:

```bash
uv run python benchmarks/bench.py
```

The harness disables GC during each timing loop and reports the median of
seven samples. These are micro-benchmarks, not load tests.

## Results

| Benchmark | Median | p95 | Throughput |
|---|---:|---:|---:|
| `cache_hit` (TTL blocklist lookup) | 350 ns | 363 ns | 2,855,323 ops/s |
| `cache_miss` | 219 ns | 232 ns | 4,566,673 ops/s |
| `normalize_v2_payload` (flat → v2) | 2.10 µs | 2.15 µs | 475,994 ops/s |
| `queue_enqueue` (background enqueue) | 436 ns | 476 ns | 2,294,647 ops/s |
| `ingest_in_memory_transport` (full path, no socket) | 12.86 µs | 13.62 µs | 77,783 ops/s |
| `ingest_loopback_http` (urllib + loopback server, 0 retries) | 536 µs | 557 µs | 1,865 ops/s |

Raw JSON from the run that produced this table:

```json
{
  "python": "3.12.16",
  "platform": "Linux-7.3.6-zen1-1-zen-x86_64-with-glibc2.44",
  "machine": "x86_64",
  "results": [
    {"benchmark": "cache_hit", "median_ns_per_op": 350.2, "p95_ns_per_op": 362.9},
    {"benchmark": "cache_miss", "median_ns_per_op": 219.0, "p95_ns_per_op": 231.7},
    {"benchmark": "normalize_v2_payload", "median_ns_per_op": 2100.9, "p95_ns_per_op": 2146.9},
    {"benchmark": "queue_enqueue", "median_ns_per_op": 435.8, "p95_ns_per_op": 476.3},
    {"benchmark": "ingest_in_memory_transport", "median_ns_per_op": 12856.2, "p95_ns_per_op": 13620.8},
    {"benchmark": "ingest_loopback_http", "median_ns_per_op": 536172.1, "p95_ns_per_op": 557443.3}
  ]
}
```

## What the claims actually mean

- **“Sub-millisecond cache hits”**: true. A hit is ~0.35 µs, three orders of
  magnitude below 1 ms. A miss (which triggers a network lookup) is not
  sub-millisecond; the claim is about cached hits.
- **“Zero-latency ingestion”**: marketing shorthand. Enqueueing an event costs
  ~0.44 µs and does no I/O. Normalisation plus validation on the synchronous
  `ingest()` path costs ~13 µs with a fake transport. The network round-trip
  dominates real latency.
- **Client latency**: ~0.54 ms over loopback with `urllib`. This is a
  client-side implementation cost, not the Argos service's own latency. On a
  real network, RTT and the backend's ML scoring dominate.
- **Middleware overhead** is the queue path (`queue_event`, ~0.44 µs) plus
  request extraction; async mode never waits for the network.

## Variance and caveats

- Loopback numbers vary by ±15% between runs and are sensitive to CPU frequency
  scaling (`powersave` governors), container CPU limits, and background load.
- Python 3.12 was used for the table above. The suite passes on 3.9–3.14, but
  these timings should not be extrapolated across interpreters.
- The benchmark uses an in-memory transport for the “no socket” row, so it
  measures SDK logic, not serialization libraries.
- No claim is made about p99 under concurrency; the SDK has a lock-protected
  cache and queue, but this harness is single-threaded.
