# Architecture

The Python SDK is a hexagonal (ports-and-adapters) package. The goal is that
all security-critical decisions live in pure code with no I/O, so they can be
tested with a fake clock and a fake transport.

```
composition/ArgosClient          public facade, lifecycle, bootstrap
        │
        ├── application/use_cases     orchestration
        │     ingest_event            normalize → validate → spec stamp → transport
        │     ingest_batch            same for arrays
        │     check_access            blocklist lookups + cache
        │     block_entity            block/unblock/list
        │     event_queue             bounded queue + flush worker
        │     detect_environment      GET /api/v1/me
        │     get_decision            GET decision by event id
        │     health_check            GET /health
        │
        ├── application/services      spec cache, response interpretation
        ├── domain/                   pure models, validation, retry math, breaker, cache
        ├── ports/outbound/           Transport, SpecSource, Clock, Diagnostics protocols
        └── adapters/http/            urllib transport, HTTP spec source
```

## Ingest path

1. `normalize_metadata` fills `env_id`, `client_ip`, `externalID`, `userAgent`
   from the payload, explicit metadata, and configuration.
2. `validate_metadata` rejects malformed IPs/timestamps/UUIDs and oversized
   fields.
3. The environment id is required; if absent the call fails before the
   network with `ArgosValidationError`.
4. `normalize_event_payload` converts the flat convenience event or a v2 event
   into the exact shape the ingestion parser requires (`event.type`,
   `event.method`, `event.path`, `actor.ip`, `schema_version: 2`).
5. If an OpenAPI document is cached, the event is validated locally and the
   result is attached as `metadata.sdk_validation`. This never blocks and never
   changes the request.
6. The transport sends `POST /api/v1/ingest` with `X-API-Key`,
   `X-Environment-ID`, and a versioned `User-Agent`.
7. `ResponseInterpreter` treats 2xx and `403` as verdicts; other statuses map
   to typed errors (`401` auth, `429` rate limit with `Retry-After`, `5xx`
   server error).
8. On a BLOCK verdict with `auto_block_on_block`, the local cache is updated
   synchronously and the remote block is posted on a daemon thread.

## Threading model

- The client is safe to share across threads. Shared mutable state (env id,
  cache, queue) is guarded by locks.
- The background queue worker is a daemon thread; `close()` stops it and
  performs one final flush.
- Bootstrap (spec fetch, environment detection) runs on a daemon thread so
  constructing a client never blocks on the network.
- Auto-block posts one daemon thread per BLOCK verdict. This is intentionally
  simple; a high block rate should use the async queue instead. See
  `docs/limits.md`.
- The async (`a*`) methods are convenience shims that trampoline to the
  synchronous implementation. The SDK does not bundle an async HTTP client.

## Cache

`BlocklistCache` is a process-local `OrderedDict` with a monotonic-ish
`Clock` port, a TTL per entry, and a bound of `blocklist_cache_max_entries`
(10,000 by default, least-recently-set evicted). It never shares state between
processes; blocklist changes made elsewhere become visible only after the TTL
expires (or `unblock` clears the cache locally).

## Spec validation

`SpecValidationService` owns a parsed `OpenApiSpec`. `validate()` uses whatever
is cached and schedules at most one background refresh when stale. When no spec
has ever loaded, refreshes are throttled to one attempt per five minutes so a
down gateway cannot create a thread per event. `OpenApiValidator` is pure and
returns `SdkValidationResult` (route match, matched path, violations).

`jsonschema` is optional. Without it the validator falls back to required-field
and primitive-type checks; with it, full Draft-7 body validation runs.

## Failure policy

| Failure | Behaviour |
|---|---|
| Transport 5xx / connection error | Retry up to `max_retries`, then typed error; 5xx trips the breaker. |
| Circuit open | Ingest raises `ArgosCircuitOpenError`; access checks fail open. |
| Blocklist lookup error | Fail open (`False, ""`). |
| Spec fetch/parse error | Log, keep serving; ingest is unaffected. |
| Queue flush error | Re-queue unsent events; worker retries next tick. |
| Middleware ingest error | Fail open (request proceeds); error is logged. |

This is a deliberate availability-first policy for a security SDK: a broken
Argos deployment must not take the host application down. Operators that need
fail-closed behaviour must implement it at the middleware `sync` decision point
(see `docs/limits.md`).
