"""Application service: cached OpenAPI document + delegation to the
pure :class:`OpenApiValidator`.

The service never blocks ingestion: ``validate`` uses the currently
cached document and, if it is stale or missing, kicks off a single
background refresh. ``initialize`` is available for callers that *want*
to pay the fetch cost synchronously (the client runs it on a daemon
thread by default).
"""

import threading
from threading import Lock
from typing import Any, Optional

from ...domain.validation import (
    OpenApiSpec,
    OpenApiValidator,
    SdkValidationResult,
)
from ...ports.outbound.clock import Clock, SystemClock
from ...ports.outbound.diagnostics import Diagnostics, LoggingDiagnostics
from ...ports.outbound.spec_source import SpecSource


class SpecValidationService:
    """Owns the cached spec + background refresh logic."""

    def __init__(
        self,
        source: SpecSource,
        ttl: float = 3600.0,
        clock: Optional[Clock] = None,
        diagnostics: Optional[Diagnostics] = None,
    ):
        self._source = source
        self._ttl = ttl
        self._clock = clock or SystemClock()
        self._diag = diagnostics or LoggingDiagnostics("argos.spec_validator")
        self._spec: Optional[OpenApiSpec] = None
        self._last_fetch: float = 0.0
        self._last_attempt: float = 0.0
        self._lock = Lock()
        self._refresh_lock = Lock()
        self._refreshing = False

    @property
    def is_loaded(self) -> bool:
        with self._lock:
            return self._spec is not None

    @property
    def last_fetch(self) -> float:
        with self._lock:
            return self._last_fetch

    @property
    def path_count(self) -> int:
        with self._lock:
            return len(self._spec.paths) if self._spec else 0

    def initialize(self) -> None:
        """Fetch the spec now. Errors are logged and swallowed."""
        with self._lock:
            self._last_attempt = self._clock.now()
        try:
            self._fetch_and_load()
        except Exception as e:
            self._diag.warn(f"[Argos-SDK] Spec validator will retry/initialize on demand: {e}")

    def validate(
        self,
        method: str,
        path: str,
        headers: Optional[dict[str, str]] = None,
        query: Optional[dict[str, str]] = None,
        body: Optional[Any] = None,
    ) -> Optional[dict]:
        """Returns the validator result as a dict, or ``None`` when no
        spec is loaded (callers treat as 'validation skipped')."""
        self._ensure_fresh()
        with self._lock:
            spec = self._spec
        if spec is None:
            return None
        result: SdkValidationResult = OpenApiValidator.validate(
            spec,
            method,
            path,
            headers,
            query,
            body,
        )
        return result.to_dict()

    def _ensure_fresh(self) -> None:
        """Trigger a background refresh when stale; never waits on I/O."""
        now = self._clock.now()
        with self._lock:
            if self._spec is None:
                # No spec yet: retry at most every 5 minutes, never per event.
                stale = (now - self._last_attempt) > min(300.0, self._ttl)
            else:
                stale = (now - self._last_fetch) > self._ttl
        if not stale:
            return
        with self._refresh_lock:
            if self._refreshing:
                return
            self._refreshing = True
        threading.Thread(
            target=self._refresh,
            name="ArgosSpecRefresh",
            daemon=True,
        ).start()

    def _refresh(self) -> None:
        with self._lock:
            self._last_attempt = self._clock.now()
        try:
            self._fetch_and_load()
        except Exception as e:
            self._diag.warn(f"[Argos-SDK] Background spec refresh failed: {e}")
            # Defer the next attempt by 5 minutes without ever blocking.
            with self._lock:
                self._last_fetch = self._clock.now() - self._ttl + 300.0
        finally:
            with self._refresh_lock:
                self._refreshing = False

    def _fetch_and_load(self) -> None:
        raw = self._source.fetch()
        parsed = OpenApiSpec.parse(raw)
        if parsed is None:
            raise Exception("fetched empty openapi spec")
        with self._lock:
            self._spec = parsed
            self._last_fetch = self._clock.now()
        self._diag.info(f"[Argos-SDK] OpenAPI spec loaded ({len(parsed.paths)} paths)")
