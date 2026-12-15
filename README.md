# Argos Security SDK for Python

[![CI](https://github.com/Argos-Security/argus-py/actions/workflows/ci.yml/badge.svg)](https://github.com/Argos-Security/argus-py/actions/workflows/ci.yml)

Argos sends security events to the Argos ingestion service, returns the
service's verdict (`ALLOW` / `BLOCK`), exposes blocklist lookups, and ships
middleware for FastAPI, Starlette, Flask, and Django.

The SDK does **not** run ML locally. Risk scoring happens in the Argos
backend; the SDK normalises the request, transports the event, and surfaces
`verdict` / `anomaly_score` / `reason`.

> Published on PyPI as **`argos-python`**. The import name is `argos`.
> `pip install argos-python` installs the core SDK with no third-party runtime
> dependencies.

---

## Install

The core SDK has **zero third-party runtime dependencies** (`dependencies = []`
in `pyproject.toml`). Framework and richer JSON-Schema support are optional:

```bash
pip install argos-python         # core, standard library only

# or work from a checkout
git clone https://github.com/Argos-Security/argus-py
cd argus-py
pip install -e .
pip install -e ".[fastapi]"      # FastAPI + Starlette
pip install -e ".[flask]"
pip install -e ".[django]"
pip install -e ".[validation]"   # jsonschema for richer local body checks
pip install -e ".[all]"          # everything, including dev/test extras
```

Python 3.9–3.14 are supported and tested.

---

## Quick start (run against the local fake gateway)

```python
from argos import create_client

client = create_client(
    api_key="test-key",
    base_url="http://127.0.0.1:19090",
    environment_id="11111111-1111-1111-1111-111111111111",
)

allowed = client.ingest({
    "event_type": "login",
    "user_id": "user123",
    "client_ip": "203.0.113.7",
    "status": "success",
})
print(allowed.signal, allowed.anomaly_score)

blocked = client.ingest({
    "event_type": "http_request",
    "method": "POST",
    "path": "/comments",
    "user_id": "user123",
    "client_ip": "203.0.113.7",
    "data": {"body": "<script>alert(1)</script>"},
})
print(blocked.signal, blocked.decision["reason"])

client.close()
```

Actual output on this machine (see `examples/quickstart.py` and
`test-apps/fake_argos.py`):

```
allowed event: id=evt_allowed signal=ALLOW score=0.02
malicious event: id=evt_blocked signal=BLOCK reason=xss payload
```

### What the SDK sends

`ingest()` accepts either the flat convenience shape above or an already-v2
event. It maps flat events into the strict v2 shape required by
`services/ingestion/internal/domain/event.go` before any request:

```json
{
  "schema_version": 2,
  "event": {"type": "login", "method": "POST", "path": "/", "timestamp": "..."},
  "actor": {"ip": "203.0.113.7", "user_id": "user123", "ua": ""},
  "data": {}
}
```

Defaults: `method="POST"`, `path="/"`, `timestamp=now(UTC)`,
`actor.user_id="anonymous"`. `event.type` and `actor.ip` cannot be invented;
they raise `ArgosValidationError` naming the missing field. The request uses
`X-API-Key` and `X-Environment-ID` and never `Authorization`. An environment
id is mandatory; if auto-detection has not finished, `ingest()` raises rather
than sending an unauthenticated request.

---

## Capability evidence

Every row points at the test that fails if the capability is removed. Tests
are run on Python 3.9, 3.10, 3.11, 3.12, 3.13, and 3.14 in CI.

| Capability | Implementation | Proof |
|---|---|---|
| v2 event contract, flat→v2 normalisation | `domain/events/event_normalizer.py` | `tests/test_ingest.py::TestV2Contract` |
| Header contract: API key + environment id, no Authorization | `adapters/http/transport.py` | `tests/test_transport.py::TestTransport::test_success_and_headers` |
| BLOCK verdict surfaced (HTTP 403 is a verdict) | `application/services/response_interpreter.py` | `tests/test_ingest.py::TestBlockedResponse` |
| Server-side risk score exposed | `domain/models/event.py` | `tests/test_ingest.py::TestBlockedResponse::test_403_block_is_surfaced_as_a_verdict` |
| Background ingestion, non-blocking enqueue | `application/use_cases/event_queue.py` | `tests/test_queue.py::TestBackgroundWorker` |
| Non-blocking client construction | `composition/argos_client.py` | `tests/test_bootstrap.py` |
| Flush on clean shutdown | `EventQueueUseCase.stop` | `tests/test_queue.py::TestBackgroundWorker::test_close_flushes_pending` |
| Batch flush honours `batch_size` | `EventQueueUseCase.flush` | `tests/test_queue.py::TestQueueFlush::test_batch_size_chunks_flush` |
| Queue overflow drops oldest | `EventQueueUseCase.enqueue` | `tests/test_queue.py::TestQueueFlush::test_queue_overflow_drops_oldest` |
| TTL cache (sub-millisecond hits) | `domain/caching/blocklist_cache.py` | `tests/test_cache.py`, `benchmarks/bench.py` (`cache_hit`) |
| Block / unblock / list blocklist | `application/use_cases/block_entity.py` | `tests/test_blocklist.py::TestBlocklistManagement` |
| Access checks + aggregate status | `application/use_cases/check_access.py` | `tests/test_blocklist.py::TestAccessChecks` |
| Circuit breaker | `domain/resilience/circuit_breaker.py` | `tests/test_resilience.py::TestCircuitBreaker` |
| Retry with exponential/linear backoff | `domain/resilience/retry.py`, `transport.py` | `tests/test_resilience.py::TestRetryCalculator`, `tests/test_transport.py::TestTransport::test_retries_500_then_succeeds` |
| FastAPI middleware | `middleware/fastapi.py` | `tests/test_middleware.py::TestFastAPIMiddleware` |
| Starlette middleware | `middleware/starlette.py` | `tests/test_middleware.py::TestStarletteMiddleware` |
| Flask middleware | `middleware/flask.py` | `tests/test_middleware.py::TestFlaskMiddleware` |
| Django middleware | `middleware/django.py` | `tests/test_middleware.py::TestDjangoMiddleware` |
| OpenAPI validation, advisory stamp | `application/services/spec_validation_service.py`, `domain/validation/openapi_validator.py` | `tests/test_validation.py::TestOpenApiValidator`, `tests/test_ingest.py::TestSpecValidationStamping` |
| Auto environment detection | `application/use_cases/detect_environment.py` | `tests/test_bootstrap.py::test_construction_returns_before_network_completes` |
| Zero dependencies in core | `pyproject.toml` (`dependencies = []`) | CI `build` job: wheel imported in a bare venv |
| Python 3.9–3.14 compatibility | packaging metadata | CI matrix + `docs/verification.md` |

---

## Configuration

```python
from argos import create_client

client = create_client(
    api_key="...",
    environment_id="11111111-1111-1111-1111-111111111111",
    base_url="https://api.argossecops.com",

    max_retries=3,
    circuit_breaker_threshold=5,
    circuit_breaker_timeout=60.0,

    blocklist_cache_ttl=60.0,
    flush_interval=1.0,
    batch_size=50,
    queue_size=1000,

    auto_block_on_block=False,
    auto_block_ttl=3600.0,
    sync_mode=False,
)
```

| Option | Default | Behaviour |
|---|---|---|
| `api_key` | required | Sent as `X-API-Key`. |
| `environment_id` | auto-detected | Sent as `X-Environment-ID`; required for ingest. |
| `sync_mode` | `False` | `True` disables the background worker (all flushes explicit). |
| `blocklist_cache_ttl` | `60.0` | Per-process TTL for allow/deny lookups. |
| `blocklist_cache_max_entries` | `10000` | Bounded cache; oldest entry evicted. |
| `flush_interval` | `1.0` | Background worker interval (seconds). |
| `batch_size` | `50` | Max events per batch request during a queue flush. |
| `queue_size` | `1000` | Overflow drops the oldest event. |
| `max_retries` | `3` | Retries for 5xx/connection errors (not 4xx/429). |
| `circuit_breaker_threshold` | `5` | Consecutive failures before opening. |
| `auto_block_on_block` | `False` | Post an IP block on a BLOCK verdict. |
| `auto_bootstrap` | `True` | Fetch spec / detect env on a daemon thread. Disable in offline tests. |

---

## Middleware

```python
from fastapi import FastAPI
from argos import create_client
from argos.middleware.base import MiddlewareConfig
from argos.middleware.fastapi import FastAPIMiddleware

app = FastAPI()
client = create_client(api_key="...", environment_id="...")

app.add_middleware(
    FastAPIMiddleware,
    client=client,
    config=MiddlewareConfig(
        mode="sync",              # "sync" blocks, "async" queues
        include_body=True,
        exclude_paths=["/static", "/health"],
    ),
)
```

Flask:

```python
from flask import Flask
from argos.middleware.flask import FlaskMiddleware

app = Flask(__name__)
FlaskMiddleware(app, client, MiddlewareConfig(mode="sync"))
```

Django: add `argos.middleware.django.DjangoMiddleware` to `MIDDLEWARE` and set
`ARGOS_API_KEY`, `ARGOS_BASE_URL`, `ARGOS_ENVIRONMENT_ID` in settings.

All four adapters extract method/path/query/headers/body, the client IP, and
an identity header (`X-User-ID` by default), then queue or synchronously ingest
the event. `sync` mode returns `403` with `X-Argos-Verdict: block` on a BLOCK.

---

## Blocklist

```python
blocked, reason = client.is_blocked("203.0.113.7")
status = client.check_access(ip="203.0.113.7", user_id="user123")
entry = client.block_ip("203.0.113.7", environment_id="...", reason="spam")
client.unblock(entry.id)
```

Blocks update the local cache immediately; `unblock` clears it.

---

## OpenAPI validation

On startup the SDK fetches `/api/v1/spec` in the background and caches it for
`spec_cache_ttl` (default 1 hour). Each ingest attaches a JSON result under
`metadata.sdk_validation`. Validation is **advisory and non-blocking**: if the
spec is missing, stale, or malformed, the event is still sent.

| `type` | Severity | When |
|---|---|---|
| `UNKNOWN_ROUTE` | 80 | No path/method match |
| `MISSING_PARAM` | 60 | Required query parameter missing |
| `INVALID_BODY` | 50 | Body fails JSON schema / required field |
| `TYPE_MISMATCH` | 30 | Path/query parameter type mismatch (advisory) |

`valid` is `True` when no violation has severity ≥ 50; `TYPE_MISMATCH` is
reported but does not invalidate. See `docs/limits.md`.

---

## Development

```bash
uv sync --all-extras
uv run ruff check src tests benchmarks
uv run ruff format --check src tests benchmarks
uv run mypy
uv run pytest -q
uv run python benchmarks/bench.py
```

Integration (local fake gateway, no credentials):

```bash
python test-apps/fake_argos.py &
ARGOS_API_KEY=test-key \
ARGOS_ENVIRONMENT_ID=11111111-1111-1111-1111-111111111111 \
ARGOS_BASE_URL=http://127.0.0.1:19090 \
uvicorn --app-dir test-apps/fastapi app:app --port 18301
bash test-apps/_scripts/smoke.sh 18301 py/fastapi
bash test-apps/_scripts/block-fresh.sh 18301 py/fastapi
```

---

## Release

Version lives in `src/argos/_version.py` and is read by Hatch. To release
(when write access exists), **do not run this from this machine**:

```bash
# 1. update CHANGELOG.md and src/argos/_version.py
# 2. commit and tag
git commit -am "chore(release): v1.4.0"
git tag v1.4.0

# 3. push the tag; GitHub Actions verifies tag == version, runs tests,
#    builds, and publishes via PyPI trusted publishing.
git push origin main
git push origin v1.4.0
```

The publish workflow only triggers on `v*` tags and re-runs the test suite
before publishing. Pull requests can never publish.

---

## Limits and honest gaps

See [`docs/limits.md`](docs/limits.md). Highlights:

- ML scoring is server-side; there is no local model.
- `is_blocked` fails open (returns not blocked) on timeouts/errors.
- Queue delivery is at-most-once; a crash loses in-memory events.
- The integration suite uses a strict local fake of the parser documented in
  `CONTRACT.md`, not a live ingestion container.
- Loopback latency is dominated by Python's `urllib`, not by SDK logic.

Measured numbers: [`docs/benchmarks.md`](docs/benchmarks.md). Architecture:
[`docs/architecture.md`](docs/architecture.md). Verification:
[`docs/verification.md`](docs/verification.md).

---

## License

MIT. See [LICENSE](LICENSE). Copyright (C) 2026 Argos-Security <contact@argossecops.com>.
