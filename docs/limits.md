# Limits and honest gaps

This file lists behaviour the SDK does **not** guarantee, so operators can
make informed decisions. If a README claim is not true under a condition
listed here, this file wins.

## Ingestion

- **No local ML.** Risk scoring is entirely server-side. The SDK forwards the
  event and surfaces `verdict`, `anomaly_score`, and `reason`.
- **Environment id is required.** Auto-detection happens on a background
  thread. Calling `ingest()` before detection completes (or without an
  explicit `environment_id`) raises `ArgosValidationError` instead of sending a
  request the server will reject.
- **Every event must have `event.type` and `actor.ip`.** The flat shape gets
  `method="POST"`, `path="/"`, and a timestamp, but cannot invent a type or IP.
- **Unknown flat fields are not forwarded.** The normaliser maps
  `event_type/type`, `method`, `path`, `user_id`, `ip_address/client_ip/ip`,
  `user_agent`, `data`, and `performance`. Other top-level fields are dropped.
  Put extra attributes under `data`.
- **Batch endpoint shape.** `ingest_batch()` accepts `events` or `event_ids` in
  the response; other response shapes yield an empty list.
- **`queue_size` overflow is silent.** The oldest event is dropped. There is no
  callback or `ArgosQueueFullError` raised.
- **Queue delivery is at-most-once.** Failed flushes are re-queued, but a
  process crash, SIGKILL, or daemon-thread shutdown loses in-memory events.
  `close()`/atexit gives a best-effort final flush; it is not durable.
- **One thread per auto-block.** A BLOCK verdict with `auto_block_on_block`
  starts a daemon thread to post the block. Under a sustained attack this can
  create many threads. Use your own blocklist pipeline for high block rates.

## Blocklist and cache

- **Process-local cache.** Multiple workers/processes do not share entries.
  Changes made elsewhere appear only after `blocklist_cache_ttl`.
- **Bounded cache.** `blocklist_cache_max_entries` (10,000) evicts the
  least-recently-set entry without warning.
- **Access checks fail open.** Any transport/API error, missing JSON field, or
  open circuit breaker returns `(False, "")`. A broken Argos deployment will
  not block traffic by itself.
- **`unblock()` clears the whole local cache**, because an entry id does not
  reveal which IP/user it belonged to. Expect a burst of lookups afterwards.

## Resilience

- **Retries cover 5xx and connection/timeout errors only.** `4xx` responses are
  not retried. `429` is surfaced as `ArgosRateLimitError` with `retry_after`;
  the SDK does not sleep and retry it for you.
- **Breaker scope is per client instance.** The breaker counts 5xx/connection
  failures; 4xx responses do not trip it.
- **Backoff sleeps block the calling thread.** There is no async transport.
- **No jitter-free determinism in production.** Jitter is on by default; tests
  disable it to assert exact delays.

## Middleware

- **Fail-open.** Any exception while ingesting/checking is logged and the
  request proceeds. This includes validation errors caused by a missing client
  IP (e.g. a test client hostname) or a backend outage.
- **`sync` mode adds the Argos round-trip to request latency.** `async` mode
  queues locally and returns immediately, but still performs a blocklist check
  on each request. That check is cached per IP/user for
  `blocklist_cache_ttl`; the first request for a new key does hit the network.
- **Skipped paths** (`exclude_paths`) are not ingested and do not get verdict
  headers. FastAPI/Starlette skip early; Flask marks the request so
  `after_request` leaves it untouched.
- **Body handling** reads the whole request body into memory for methods
  `POST/PUT/PATCH` (unless `include_body=False`), up to the framework's own
  body limits. It restores the body for downstream handlers but doubles memory
  for large uploads.
- **Django** reads settings lazily on first use and creates its own client from
  `ARGOS_API_KEY`; inject a client only in tests.
- **Fiber** uses Fiber's `c.IP()` and deliberately does **not** trust
  `X-Forwarded-For` directly; configure Fiber's proxy trust instead.
- Middleware does not implement authentication, rate limiting, or WAF rules.

## OpenAPI validation

- **Advisory only.** It never blocks or rewrites ingestion.
- **`valid` threshold is severity ≥ 50.** `UNKNOWN_ROUTE` (80),
  `MISSING_PARAM` (60), and `INVALID_BODY` (50) invalidate; `TYPE_MISMATCH`
  (30) is reported but leaves `valid=True`.
- **Spec fetch is best-effort.** If `/api/v1/spec` is down, events are sent
  without `sdk_validation`. Retries are throttled to once per five minutes
  when no spec has ever loaded.
- **Without `jsonschema`**, body checks are limited to required fields,
  primitive types, and `maxLength`. Install `argos-python[validation]` for full
  Draft-7 validation.
- **Only local OpenAPI paths are checked.** The client cannot know about
  gateway rewrites, proxies, or server-generated routes.

## Security and packaging

- **No secrets in the repository.** Test apps read `ARGOS_API_KEY`,
  `ARGOS_BASE_URL`, and `ARGOS_ENVIRONMENT_ID` from the environment. Earlier
  revisions contained hard-coded demo keys; they were removed in 1.4.0. If a
  key was ever real, rotate it — this rewrite does not erase Git history.
- **Not on PyPI.** Private repository; install from source or a private index.
- **No code signing / SBOM.** Release artifacts are unsigned.
- **TLS verification** uses Python's default `urllib`/`ssl` context. There is
  no option to pin certificates.

## Performance

- Benchmarks are single-threaded micro-benchmarks on one machine; see
  `benchmarks.md`. No p99 or concurrency claims are made.
- The synchronous `ingest()` path includes metadata validation, v2
  normalisation, JSON encoding, and urllib. At ~0.54 ms loopback, the SDK is
  not the bottleneck for typical HTTP services, but it is not “zero cost”.
