"""Single responsibility: ingest one event."""

import json
import logging
import threading
from typing import Optional

from ...domain.caching import BlocklistCache
from ...domain.errors import ArgosCircuitOpenError, ArgosValidationError
from ...domain.events import normalize_event_payload, normalize_metadata
from ...domain.models import Event, Verdict, normalize_event_response
from ...domain.resilience import CircuitBreaker
from ...domain.validation import validate_metadata
from ...ports.outbound.diagnostics import Diagnostics
from ...ports.outbound.transport import ArgosTransport, TransportRequest
from ..services.response_interpreter import ResponseInterpreter
from ..services.spec_validation_service import SpecValidationService
from .block_entity import BlockEntityUseCase

logger = logging.getLogger("argos.ingest")


class IngestEventUseCase:
    """Composes: normalize → validate → spec validation → transport → auto-block."""

    def __init__(
        self,
        config,
        transport: ArgosTransport,
        spec: SpecValidationService,
        cache: BlocklistCache,
        breaker: CircuitBreaker,
        block: BlockEntityUseCase,
        diagnostics: Diagnostics,
        env_id_provider,
    ):
        self._config = config
        self._transport = transport
        self._spec = spec
        self._cache = cache
        self._breaker = breaker
        self._block = block
        self._diag = diagnostics
        self._env_id = env_id_provider

    def execute(self, payload: dict, metadata: Optional[dict] = None) -> Event:
        if self._breaker.is_open():
            raise ArgosCircuitOpenError("Circuit breaker is open. Too many recent failures.")

        meta = normalize_metadata(payload, metadata, self._env_id())
        validate_metadata(meta)
        # The ingestion parser requires a v2 event and a required environment
        # header. Both are enforced client-side so callers get a named error
        # instead of an opaque 400.
        if not meta.get("env_id"):
            raise ArgosValidationError(
                "env_id is required (set environment_id or wait for auto-detection)"
            )
        v2_payload = normalize_event_payload(payload, meta.get("client_ip"))
        self._attach_spec_validation(v2_payload, meta)

        res = self._transport.send(
            TransportRequest(
                method="POST",
                endpoint="/api/v1/ingest",
                body={"payload": v2_payload, "metadata": meta},
            )
        )
        data = ResponseInterpreter.interpret_ingest(res)
        event = normalize_event_response(data)

        if self._config.auto_block_on_block and Verdict.is_block(event.signal):
            self._queue_auto_block(meta)
        return event

    def _attach_spec_validation(self, payload: dict, meta: dict) -> None:
        try:
            event = payload.get("event") or {}
            method = event.get("method")
            path = event.get("path")
            if not method or not path:
                return
            data = payload.get("data") or {}
            headers = data.get("headers") or {}
            query = _as_query_dict(data.get("query"))
            body = data.get("body")
            result = self._spec.validate(method, path, headers, query, body)
            if result is not None:
                meta["sdk_validation"] = json.dumps(result)
        except Exception as e:
            self._diag.warn(f"[Argos-SDK] Event local validation error: {e}")

    def _queue_auto_block(self, meta: dict) -> None:
        ip = meta.get("client_ip")
        env = meta.get("env_id") or self._env_id()
        if not ip or not env:
            return
        self._cache.set(
            f"ip:{ip}",
            True,
            "Auto-blocked: BLOCK verdict",
            ttl=getattr(self._config, "auto_block_ttl", None),
        )

        def run() -> None:
            try:
                self._block.block_ip(
                    ip,
                    env,
                    "Auto-blocked: BLOCK verdict",
                    ttl=self._config.auto_block_ttl,
                )
            except Exception as e:
                self._diag.error(f"[Argos] Auto-block failed for IP {ip}: {e}")

        threading.Thread(target=run, daemon=True).start()


def _as_query_dict(query: object) -> dict[str, str]:
    """Middleware adapters may pass the raw query string; normalize it."""
    if isinstance(query, dict):
        return {str(k): str(v) for k, v in query.items()}
    if isinstance(query, str) and query:
        from urllib.parse import parse_qsl

        return dict(parse_qsl(query, keep_blank_values=True))
    return {}
