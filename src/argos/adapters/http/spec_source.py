"""Default SpecSource — fetches OpenAPI from `GET /api/v1/spec` via the
shared transport."""

import json
from typing import Optional

from ...ports.outbound.spec_source import SpecSource
from ...ports.outbound.transport   import ArgosTransport, TransportRequest


class HttpSpecSource(SpecSource):
    def __init__(self, transport: ArgosTransport):
        self._transport = transport

    def fetch(self) -> Optional[str]:
        res = self._transport.send(TransportRequest(method="GET", endpoint="/api/v1/spec"))
        if not res.is_success:
            return None
        try:
            envelope = json.loads(res.body)
        except (json.JSONDecodeError, TypeError):
            return None
        if not isinstance(envelope, dict):
            return None
        raw = envelope.get("spec")
        if raw is None:
            return None
        if isinstance(raw, str):
            return raw if raw else None
        return json.dumps(raw)
