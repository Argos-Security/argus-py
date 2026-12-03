"""Argos SDK - Base Middleware"""

import logging
from abc import ABC, abstractmethod
from typing import Any, Callable, Optional

from ..composition import ArgosClient
from ..domain.models import Decision
from ..utils import EventPayloadBuilder

logger = logging.getLogger("argos.middleware")


class MiddlewareConfig:
    """Configuration for Argos middleware."""

    def __init__(
        self,
        mode: str = "async",
        include_headers: bool = True,
        include_body: bool = True,
        exclude_paths: Optional[list[str]] = None,
        identity_header: Optional[str] = "X-User-ID",
        custom_payload_builder: Optional[Callable] = None,
    ):
        self.mode = mode
        self.include_headers = include_headers
        self.include_body = include_body
        self.exclude_paths = exclude_paths or ["/health", "/metrics", "/_health"]
        self.identity_header = identity_header
        self.custom_payload_builder = custom_payload_builder


def _query_to_dict(query: Any) -> dict[str, str]:
    """Normalize a raw query string (or mapping) into a flat dict."""
    if isinstance(query, dict):
        return {str(k): str(v) for k, v in query.items()}
    if isinstance(query, str) and query:
        from urllib.parse import parse_qsl

        return dict(parse_qsl(query, keep_blank_values=True))
    return {}


class BaseMiddleware(ABC):
    """Base class for Argos middleware."""

    def __init__(self, client: ArgosClient, config: Optional[MiddlewareConfig] = None):
        self.client = client
        self.config = config or MiddlewareConfig()
        self._payload_builder = EventPayloadBuilder(
            include_body=self.config.include_body,
            include_headers=self.config.include_headers,
            identity_header=self.config.identity_header or "X-User-ID",
            custom_builder=self.config.custom_payload_builder,
        )

    @abstractmethod
    def get_request_data(self, request: Any) -> Any:
        """Extract relevant data from the request."""
        pass

    @abstractmethod
    def get_client_ip(self, request: Any) -> str:
        """Extract client IP from request."""
        pass

    @abstractmethod
    def get_user_id(self, request: Any) -> Optional[str]:
        """Extract user ID from request."""
        pass

    def should_skip(self, path: str) -> bool:
        """Check if path should be skipped."""
        return any(path.startswith(exclude) for exclude in self.config.exclude_paths)

    async def build_packet(self, request: Any, source: str) -> dict:
        """Build the full event packet from request — async path.

        Tolerates both sync (Flask, Django) and async (FastAPI, Starlette)
        ``get_request_data`` overrides — awaits the result if it is a
        coroutine.
        """
        import inspect

        data = self.get_request_data(request)
        if inspect.iscoroutine(data):
            data = await data
        return self._build_packet_from_data(data, request, source)

    def build_packet_sync(self, request: Any, source: str) -> dict:
        """Sync variant of :meth:`build_packet` for use inside Flask/Django
        handlers where ``await`` is not available. Requires the subclass'
        ``get_request_data`` to be synchronous."""
        data = self.get_request_data(request)
        import inspect

        if inspect.iscoroutine(data):
            raise RuntimeError(
                "build_packet_sync called but get_request_data returned a coroutine. "
                "Use build_packet (async) instead."
            )
        return self._build_packet_from_data(data, request, source)

    def _build_packet_from_data(self, data: dict, request: Any, source: str) -> dict:
        user_id = self.get_user_id(request)
        client_ip = self.get_client_ip(request)

        return self._payload_builder.build_packet(
            method=data.get("method", "request"),
            path=data.get("path", ""),
            query=_query_to_dict(data.get("query")),
            user_id=user_id,
            client_ip=client_ip,
            user_agent=data.get("user_agent", ""),
            source=source,
            environment_id=self.client.get_environment_id(),
            body=data.get("body"),
            headers=data.get("headers"),
        )

    async def process_sync(self, request: Any, source: str) -> Decision:
        """Process request synchronously - wait for decision."""
        packet = await self.build_packet(request, source)

        try:
            event = await self.client.aingest(
                payload=packet["payload"],
                metadata=packet["metadata"],
            )

            if event.signal == "BLOCK":
                reason = event.decision.get("reason") if event.decision else "blocked"
                return Decision(verdict="block", reason=str(reason))

            return Decision(verdict="allow", reason="ok")
        except Exception as e:
            logger.error(f"Error processing request: {e}")
            return Decision(verdict="allow", reason=f"error: {e}")

    async def process_async(self, request: Any, source: str) -> Decision:
        """Process request asynchronously - queue and return pending."""
        packet = await self.build_packet(request, source)

        try:
            await self.client.aqueue_event(
                payload=packet["payload"],
                metadata=packet["metadata"],
            )
        except Exception as e:
            logger.error(f"Error queueing event: {e}")

        return Decision(verdict="allow", reason="async_pending")

    async def process(self, request: Any, source: str) -> Decision:
        """Process request based on mode."""
        if self.config.mode == "sync":
            return await self.process_sync(request, source)
        return await self.process_async(request, source)

    async def check_blocklist(self, request: Any) -> tuple[bool, str]:
        """Check if the client IP is blocked."""
        client_ip = self.get_client_ip(request)
        if not client_ip or client_ip == "unknown":
            return False, ""

        try:
            blocked, reason = await self.client.ais_blocked(client_ip)
            return blocked, reason
        except Exception as e:
            logger.error(f"Error checking blocklist: {e}")
            return False, ""


def create_middleware(
    client: ArgosClient, mode: str = "async", app: Any = None, **kwargs: Any
) -> Any:
    """Create middleware for the first installed framework.

    FastAPI and Starlette middleware need the ASGI ``app`` at construction
    time; pass it as ``app=``. Flask needs its app too and can be constructed
    from ``app``. Django's middleware takes ``get_response`` instead, so it is
    always wired manually in ``settings.MIDDLEWARE``.
    """
    config = MiddlewareConfig(mode=mode, **kwargs)

    try:
        from .fastapi import FastAPIMiddleware

        if app is None:
            raise ValueError("app=<FastAPI instance> is required for FastAPI middleware")
        return FastAPIMiddleware(app, client, config)
    except ImportError:
        pass

    try:
        from .starlette import StarletteMiddleware

        if app is None:
            raise ValueError("app=<Starlette instance> is required for Starlette middleware")
        return StarletteMiddleware(app, client, config)
    except ImportError:
        pass

    try:
        from .flask import FlaskMiddleware

        if app is None:
            raise ValueError("app=<Flask instance> is required for Flask middleware")
        return FlaskMiddleware(app, client, config)
    except ImportError:
        pass

    raise ImportError(
        "No installed ASGI/WSGI framework found. Install argos-python[fastapi], "
        "[flask], or wire argos.middleware.django.DjangoMiddleware manually."
    )
