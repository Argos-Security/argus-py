"""Composition root + facade. Wires every domain piece and every use
case behind a single, friendly surface."""

from __future__ import annotations

import contextlib
import threading
from typing import Optional

from ..adapters.http import HttpSpecSource, UrllibArgosTransport
from ..application.services import SpecValidationService
from ..application.use_cases import (
    BlockEntityUseCase,
    CheckAccessUseCase,
    DetectEnvironmentUseCase,
    EventQueueUseCase,
    GetDecisionUseCase,
    HealthCheckUseCase,
    IngestBatchUseCase,
    IngestEventUseCase,
)
from ..domain.caching import BlocklistCache
from ..domain.configuration import ArgosConfig
from ..domain.models import BlocklistEntry, BlockStatus, Decision, Event
from ..domain.resilience import CircuitBreaker, CircuitBreakerConfig
from ..ports.outbound import (
    ArgosTransport,
    Clock,
    Diagnostics,
    LoggingDiagnostics,
    SpecSource,
    SystemClock,
)


class ArgosClient:
    """Main client. Cheap to share across threads."""

    def __init__(
        self,
        config: ArgosConfig | dict | str,
        *,
        transport: Optional[ArgosTransport] = None,
        spec_source: Optional[SpecSource] = None,
        clock: Optional[Clock] = None,
        diagnostics: Optional[Diagnostics] = None,
        **kwargs,
    ):
        if isinstance(config, str):
            config = ArgosConfig(api_key=config, **kwargs)
        elif isinstance(config, dict):
            config = ArgosConfig(**config, **kwargs)
        self.config = config

        diag = diagnostics or LoggingDiagnostics("argos")
        clock = clock or SystemClock()
        breaker = CircuitBreaker(
            config=CircuitBreakerConfig(
                threshold=config.circuit_breaker_threshold,
                timeout=config.circuit_breaker_timeout,
            ),
            clock=clock,
        )
        cache = BlocklistCache(
            config.blocklist_cache_ttl,
            clock,
            max_entries=getattr(config, "blocklist_cache_max_entries", 10_000),
        )

        # env_id is shared mutable state (set by DetectEnvironment, read by
        # the transport). Guarded by a lock because bootstrap runs on a thread.
        self._env_id = config.environment_id or ""
        self._env_lock = threading.Lock()

        def _get_env() -> str:
            with self._env_lock:
                return self._env_id

        def _set_env(v: str) -> None:
            with self._env_lock:
                self._env_id = v
            self.config.environment_id = v

        self._transport = transport or UrllibArgosTransport(config, breaker, _get_env)
        self.spec_validator = SpecValidationService(
            source=spec_source or HttpSpecSource(self._transport),
            ttl=config.spec_cache_ttl,
            clock=clock,
            diagnostics=diag,
        )

        self._block = BlockEntityUseCase(self._transport, cache)
        self._ingest = IngestEventUseCase(
            config,
            self._transport,
            self.spec_validator,
            cache,
            breaker,
            self._block,
            diag,
            _get_env,
        )
        self._batch = IngestBatchUseCase(config, self._transport, self._block, diag, _get_env)
        self._check_access = CheckAccessUseCase(self._transport, cache, breaker)
        self._decision = GetDecisionUseCase(self._transport)
        self._detect_env = DetectEnvironmentUseCase(self._transport, _set_env, _get_env, diag)
        self._health = HealthCheckUseCase(self._transport)
        self._queue = EventQueueUseCase(config, self._ingest, self._batch, diag)

        # Bootstrap is fire-and-forget: spec fetch and environment detection
        # run on a daemon thread so constructing a client never blocks on the
        # network. Set ``auto_bootstrap=False`` (config) for offline tests.
        if config.auto_bootstrap:
            threading.Thread(
                target=self._bootstrap,
                name="ArgosBootstrap",
                daemon=True,
            ).start()
        if not config.sync_mode:
            self._queue.start()

    def _bootstrap(self) -> None:
        with contextlib.suppress(Exception):
            self.spec_validator.initialize()
        if not self.get_environment_id():
            with contextlib.suppress(Exception):
                self._detect_env.execute()

    # ─── Public API ─────────────────────────────────────────────────────

    def get_environment_id(self) -> str:
        with self._env_lock:
            return self._env_id

    def ingest(self, payload: dict, metadata: Optional[dict] = None) -> Event:
        return self._ingest.execute(payload, metadata)

    def ingest_batch(
        self, payloads: list[dict], metadatas: Optional[list[dict]] = None
    ) -> list[Event]:
        return self._batch.execute(payloads, metadatas)

    def get_decision(self, event_id: str) -> Decision:
        return self._decision.execute(event_id)

    def queue_event(self, payload: dict, metadata: Optional[dict] = None) -> None:
        self._queue.enqueue(payload, metadata)

    def flush_queue(self) -> list[Event]:
        return self._queue.flush()

    def is_blocked(self, ip: str) -> tuple[bool, str]:
        return self._check_access.is_ip_blocked(ip)

    def is_user_blocked(self, user_id: str) -> tuple[bool, str]:
        return self._check_access.is_user_blocked(user_id)

    def check_access(self, ip: Optional[str] = None, user_id: Optional[str] = None) -> BlockStatus:
        return self._check_access.check_access(ip, user_id)

    def get_blocklist(self) -> list[BlocklistEntry]:
        return self._block.list()

    def block_ip(self, ip: str, env_id: str, reason: str = "") -> BlocklistEntry:
        return self._block.block_ip(ip, env_id, reason)

    def block_user(self, user_id: str, env_id: str, reason: str = "") -> BlocklistEntry:
        return self._block.block_user(user_id, env_id, reason)

    def unblock(self, entry_id: str) -> None:
        self._block.unblock(entry_id)

    def health_check(self) -> dict:
        return self._health.execute()

    # ─── Async convenience shims ────────────────────────────────────────
    # (Maintain the old async signatures by trampolining to sync impls.)
    async def aingest(self, payload: dict, metadata: Optional[dict] = None) -> Event:
        return self.ingest(payload, metadata)

    async def aqueue_event(self, payload: dict, metadata: Optional[dict] = None) -> None:
        self.queue_event(payload, metadata)

    async def ais_blocked(self, ip: str) -> tuple[bool, str]:
        return self.is_blocked(ip)

    async def ais_user_blocked(self, user_id: str) -> tuple[bool, str]:
        return self.is_user_blocked(user_id)

    async def ahealth_check(self) -> dict:
        return self.health_check()

    # ─── Lifecycle ──────────────────────────────────────────────────────
    def close(self) -> None:
        """Stop the background worker and flush any queued events."""
        self._queue.stop()

    def __enter__(self) -> ArgosClient:
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.close()

    def __repr__(self) -> str:
        return (
            f"ArgosClient(base_url={self.config.base_url!r}, env_id={self.get_environment_id()!r})"
        )


def create_client(api_key: str, **kwargs) -> ArgosClient:
    """Factory: create + initialize. Parity with the old `create_client`."""
    return ArgosClient(ArgosConfig(api_key=api_key, **kwargs))
