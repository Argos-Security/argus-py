"""Event payload builder for creating consistent event payloads."""

import json
import logging
from dataclasses import dataclass, field
from typing import Any, Callable, Optional


logger = logging.getLogger("argos.payload")


@dataclass
class EventPayloadBuilder:
    """
    Unified event payload builder for consistent event creation.
    
    All middleware adapters should use this builder to ensure consistent
    event payload shape across different web frameworks.
    """

    include_body: bool = True
    include_headers: bool = True
    identity_header: str = "X-User-ID"
    custom_builder: Optional[Callable] = field(default=None, repr=False)

    def build_packet(
        self,
        method: str,
        path: str,
        query: Any,
        user_id: Optional[str],
        client_ip: str,
        user_agent: str,
        source: str,
        environment_id: Optional[str] = None,
        body: Optional[str] = None,
        headers: Optional[dict] = None,
        extra_metadata: Optional[dict] = None,
        resource_pattern: Optional[str] = None,
        resource_ids: Optional[dict] = None,
    ) -> dict:
        """
        Build a full event packet (payload + metadata) for ingestion.
        """
        from datetime import datetime
        
        headers = headers or {}
        is_ajax = headers.get("X-Requested-With") == "XMLHttpRequest"
        if not is_ajax and "application/json" in headers.get("Accept", ""):
            is_ajax = True
            
        content_length = 0
        try:
            content_length = int(headers.get("Content-Length", 0))
        except (ValueError, TypeError):
            pass

        event = {
            "type": "http_request",
            "method": method.upper(),
            "path": path,
            "timestamp": datetime.utcnow().isoformat() + "Z",
        }
        if resource_pattern:
            event["pattern"] = resource_pattern

        actor = {
            "user_id": user_id or "anonymous",
            "ip": client_ip,
            "ua": user_agent,
        }
        if resource_ids:
            actor["resource_ids"] = resource_ids

        payload = {
            "event": event,
            "actor": actor,
            "data": {
                "headers": headers,
                "query": query if isinstance(query, dict) else {},
                "content_length": content_length,
                "is_ajax": is_ajax,
            }
        }
        
        if body and self.include_body:
            payload["data"]["body"] = body
            content_type = headers.get("Content-Type", "") if isinstance(headers, dict) else ""
            if "application/json" in content_type:
                try:
                    payload["data"]["json"] = json.loads(body)
                except (json.JSONDecodeError, TypeError):
                    pass

        metadata = {
            "source": source,
            "client_ip": client_ip,
            "schema_version": "2",
        }
        
        if environment_id:
            metadata["env_id"] = environment_id

        if extra_metadata:
            metadata.update(extra_metadata)

        return {
            "payload": payload,
            "metadata": metadata,
        }

    def build(self, **kwargs) -> dict:
        """Legacy support for building just the payload."""
        packet = self.build_packet(source="legacy-builder", **kwargs)
        return packet["payload"]