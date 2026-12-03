"""Ingest a batch of events."""

from typing import Optional

from ...domain.errors import ArgosValidationError
from ...domain.events import normalize_event_payload, normalize_metadata
from ...domain.models import Event, Verdict, normalize_event_response
from ...domain.validation import validate_metadata
from ...ports.outbound.diagnostics import Diagnostics
from ...ports.outbound.transport import ArgosTransport, TransportRequest
from ..services.response_interpreter import ResponseInterpreter
from .block_entity import BlockEntityUseCase


class IngestBatchUseCase:
    def __init__(
        self,
        config,
        transport: ArgosTransport,
        block: BlockEntityUseCase,
        diagnostics: Diagnostics,
        env_id_provider,
    ):
        self._config = config
        self._transport = transport
        self._block = block
        self._diag = diagnostics
        self._env_id = env_id_provider

    def execute(
        self,
        payloads: list[dict],
        metadatas: Optional[list[dict]] = None,
    ) -> list[Event]:
        if not self._env_id():
            raise ArgosValidationError(
                "env_id is required (set environment_id or wait for auto-detection)"
            )
        packets = []
        for i, p in enumerate(payloads):
            m = normalize_metadata(
                p, metadatas[i] if metadatas and i < len(metadatas) else None, self._env_id()
            )
            validate_metadata(m)
            try:
                v2 = normalize_event_payload(p, m.get("client_ip"))
            except Exception as e:
                raise ArgosValidationError(f"event {i}: {e}") from e
            packets.append({"payload": v2, "metadata": m})

        res = self._transport.send(
            TransportRequest(
                method="POST",
                endpoint="/api/v1/ingest/batch",
                body={"events": packets},
            )
        )
        data = ResponseInterpreter.interpret(res)

        if isinstance(data, list):
            items = data
        elif isinstance(data, dict):
            items = data.get("events") or [
                {"id": event_id} for event_id in (data.get("event_ids") or [])
            ]
        else:
            items = []
        out: list[Event] = []
        for i, r in enumerate(items):
            event = normalize_event_response(r if isinstance(r, dict) else {})
            if self._config.auto_block_on_block and Verdict.is_block(event.signal):
                m = packets[i]["metadata"]
                if m.get("client_ip") and m.get("env_id"):
                    try:
                        self._block.block_ip(
                            m["client_ip"], m["env_id"], "Auto-blocked: BLOCK batch verdict"
                        )
                    except Exception as e:
                        self._diag.error(f"[Argos] Batch auto-block failed: {e}")
            out.append(event)
        return out
