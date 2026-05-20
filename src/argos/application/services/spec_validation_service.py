"""Application service: cached OpenAPI document + delegation to the
pure [[OpenApiValidator]]. Fails open."""

import logging
from threading import Lock
from typing import Any, Optional

from ...domain.validation import (
    OpenApiSpec, OpenApiValidator,
    SdkValidationResult,
)
from ...ports.outbound.clock        import Clock, SystemClock
from ...ports.outbound.diagnostics  import Diagnostics, LoggingDiagnostics
from ...ports.outbound.spec_source  import SpecSource


class SpecValidationService:
    """Owns the cached spec + refresh logic."""

    def __init__(
        self,
        source:      SpecSource,
        ttl:         float            = 3600.0,
        clock:       Optional[Clock]       = None,
        diagnostics: Optional[Diagnostics] = None,
    ):
        self._source = source
        self._ttl    = ttl
        self._clock  = clock or SystemClock()
        self._diag   = diagnostics or LoggingDiagnostics("argos.spec_validator")
        self._spec:       Optional[OpenApiSpec] = None
        self._last_fetch: float = 0.0
        self._lock = Lock()

    @property
    def is_loaded(self) -> bool: return self._spec is not None
    @property
    def last_fetch(self) -> float: return self._last_fetch
    @property
    def path_count(self) -> int: return len(self._spec.paths) if self._spec else 0

    def initialize(self) -> None:
        """Eagerly fetch the spec. Swallows errors."""
        try:
            self._fetch_and_load()
        except Exception as e:
            self._diag.warn(f"[Argos-SDK] Spec validator will retry/initialize on demand: {e}")

    def validate(
        self,
        method:  str,
        path:    str,
        headers: Optional[dict[str, str]] = None,
        query:   Optional[dict[str, str]] = None,
        body:    Optional[Any]            = None,
    ) -> Optional[dict]:
        """Returns the validator result as a dict, or `None` when the spec
        is not loaded (callers treat as 'validation skipped')."""
        self._ensure_fresh()
        if self._spec is None:
            return None
        result: SdkValidationResult = OpenApiValidator.validate(
            self._spec, method, path, headers, query, body,
        )
        return result.to_dict()

    def _ensure_fresh(self) -> None:
        stale = self._spec is None or (self._clock.now() - self._last_fetch > self._ttl)
        if not stale:
            return
        try:
            self._fetch_and_load()
        except Exception as e:
            self._diag.warn(f"[Argos-SDK] Background spec refresh failed: {e}")
            self._last_fetch = self._clock.now() - self._ttl + 300.0  # defer 5 min

    def _fetch_and_load(self) -> None:
        raw    = self._source.fetch()
        parsed = OpenApiSpec.parse(raw)
        if parsed is None:
            raise Exception("fetched empty openapi spec")
        with self._lock:
            self._spec       = parsed
            self._last_fetch = self._clock.now()
        self._diag.info(f"[Argos-SDK] OpenAPI spec loaded ({len(parsed.paths)} paths)")
