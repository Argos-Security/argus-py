"""Event payload builder — used by every framework middleware adapter
to produce a consistent `{payload, metadata}` packet."""

import json
import logging
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Callable, Optional


logger = logging.getLogger("argos.payload")


@dataclass
class EventPayloadBuilder:
    """Constructs the packet that ships to `/api/v1/ingest`."""

    include_body: bool = True
    include_headers: bool = True
    identity_header: str = "X-User-ID"
    custom_builder: Optional[Callable] = field(default=None, repr=False)

    def build_packet(
        self,
        method:           str,
        path:             str,
        query:            Any,
        user_id:          Optional[str],
        client_ip:        str,
        user_agent:       str,
        source:           str,
        environment_id:   Optional[str] = None,
        body:             Optional[str] = None,
        headers:          Optional[dict] = None,
        extra_metadata:   Optional[dict] = None,
        resource_pattern: Optional[str] = None,
        resource_ids:     Optional[dict] = None,
    ) -> dict:
        headers = headers or {}
        is_ajax = headers.get("X-Requested-With") == "XMLHttpRequest"
        if not is_ajax and "application/json" in headers.get("Accept", ""):
            is_ajax = True

        try:
            content_length = int(headers.get("Content-Length", 0))
        except (ValueError, TypeError):
            content_length = 0

        event: dict[str, Any] = {
            "type":      "http_request",
            "method":    method.upper(),
            "path":      path,
            "timestamp": datetime.utcnow().isoformat() + "Z",
        }
        if resource_pattern:
            event["pattern"] = resource_pattern

        actor: dict[str, Any] = {
            "user_id": user_id or "anonymous",
            "ip":      client_ip,
            "ua":      user_agent,
        }
        if resource_ids:
            actor["resource_ids"] = resource_ids

        payload: dict[str, Any] = {
            "event": event,
            "actor": actor,
            "data": {
                "headers":        headers,
                "query":          query if isinstance(query, dict) else {},
                "content_length": content_length,
                "is_ajax":        is_ajax,
            },
        }

        if body and self.include_body:
            payload["data"]["body"] = body
            content_type = headers.get("Content-Type", "") if isinstance(headers, dict) else ""
            if "application/json" in content_type:
                try:
                    payload["data"]["json"] = json.loads(body)
                except (json.JSONDecodeError, TypeError):
                    pass

        metadata: dict[str, Any] = {
            "source":          source,
            "client_ip":       client_ip,
            "schema_version":  "2",
        }
        if environment_id:
            metadata["env_id"] = environment_id
        if extra_metadata:
            metadata.update(extra_metadata)

        return {"payload": payload, "metadata": metadata}

    def build(self, **kwargs) -> dict:
        """Legacy support for building just the payload."""
        return self.build_packet(source="legacy-builder", **kwargs)["payload"]
