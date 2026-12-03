# Changelog

All notable changes to this project are documented here. The format follows
Keep a Changelog and the project uses semantic versioning.

## [1.4.0] - 2026-12-03

### Fixed

- **Ingestion contract.** `ingest()` and `ingest_batch()` now normalise flat
  events (`event_type`, `user_id`, ...) into the v2 payload required by the
  ingestion parser (`schema_version`, `event.type/method/path`, `actor.ip`,
  `data`). Missing `event.type` or `actor.ip` is rejected locally with a
  `ArgosValidationError` naming the field. Previously the SDK sent the
  caller's flat object and the server answered `event.type is required`.
- **Environment header.** Ingestion requires an environment id and fails
  before the request instead of omitting `X-Environment-ID`.
- **Response reason.** A top-level `reason` is now preserved on the event
  decision (FastAPI/Flask block messages no longer say only "blocked").
- **Block reason in Go-compatible responses.** Python no longer discards the
  server's reason when `decision` is absent.
- **Non-blocking bootstrap.** Client construction used to perform a synchronous
  spec fetch and `/api/v1/me` call with retries, blocking startup for up to
  minutes. Both now run on a daemon thread; `auto_bootstrap=False` disables it.
- **Spec refresh.** Spec validation no longer performs network I/O on the
  ingest path. Refreshes run in one background thread and are throttled when no
  spec has ever loaded. This also removed a thread-per-event leak.
- **Queue `batch_size`.** Queue flushes now honour `batch_size` instead of
  sending every drained event in one request.
- **Clean shutdown.** `close()` now stops the worker and performs a final
  flush. Failed flushes re-queue unsent events instead of dropping them.
- **Middleware imports.** `Callable` is imported in `middleware/base.py`
  (previously a `NameError` on Python < 3.14).
- **Django block headers.** Blocked Django responses now include
  `X-Argos-Verdict`.
- **Middleware query strings.** Query parameters are parsed into a dict instead
  of being silently dropped.
- **Block/unblock cache coherency.** Blocking updates the local cache
  immediately; unblocking clears it.
- **Auto-block TTL.** `auto_block_ttl` is now respected instead of reusing the
  blocklist cache TTL.
- **Version drift.** `User-Agent` and package metadata come from
  `src/argos/_version.py`.
- **Secrets removed.** Hard-coded demo API keys were removed from test apps,
  examples, and scratch scripts; they read environment variables instead.

### Changed

- **Zero-dependency core.** `jsonschema` moved from a required dependency to
  the optional `validation` extra. The core install is standard-library only.
- Bounded blocklist cache (10,000 entries by default) with per-entry TTL.
- Metadata IP validation uses `ipaddress` instead of a partial regex.
- RFC 3339 validation rejects date-only strings.
- Added `py.typed`.
- Added `docs/architecture.md`, `docs/verification.md`, `docs/benchmarks.md`,
  and `docs/limits.md`.
- CI: Python 3.9–3.14 matrix, ruff, mypy, build, deterministic integration
  against a local fake gateway. Publishing is tag-only and re-runs tests.

## [1.3.0] - Prior

- Hexagonal refactor: ports/adapters, composition root, framework middleware,
  OpenAPI spec validation, blocklist management, retry/breaker, TTL cache.

[1.4.0]: https://github.com/Argos-Security/argus-py/compare/v1.3.0...v1.4.0
