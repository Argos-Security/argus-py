"""Argos SDK - Starlette Middleware"""

import json
import logging
from typing import Any, Callable, Optional

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from ..composition import ArgosClient
from ..utils import extract_client_ip
from .base import BaseMiddleware, MiddlewareConfig

logger = logging.getLogger("argos.middleware.starlette")


class StarletteMiddleware(BaseHTTPMiddleware, BaseMiddleware):
    """Starlette middleware for Argos security."""

    def __init__(self, app: Any, client: ArgosClient, config: Optional[MiddlewareConfig] = None):
        super().__init__(app)
        BaseMiddleware.__init__(self, client, config)

    async def get_request_data(self, request: Request) -> dict:
        """Extract data from Starlette request."""
        data: dict[str, Any] = {
            "method": request.method,
            "path": request.url.path,
            "query": str(request.url.query),
        }

        if request.method in ("POST", "PUT", "PATCH"):
            try:
                body = await request.body()
                if body:
                    data["body"] = body.decode("utf-8", errors="replace")

                    async def receive():
                        return {"type": "http.request", "body": body}

                    request._receive = receive
            except Exception as e:
                logger.error(f"[Argos] Error extracting body: {e}")

        if self.config.include_headers:
            data["headers"] = dict(request.headers)

        return data

    def get_client_ip(self, request: Request) -> str:
        """Extract client IP from Starlette request."""
        direct_ip = "unknown"
        if request.client:
            direct_ip = request.client.host

        return extract_client_ip(
            direct_ip,
            request.headers.get("X-Forwarded-For"),
            request.headers.get("X-Real-IP"),
            self.client.config.trusted_proxies,
        )

    def get_user_id(self, request: Request) -> Optional[str]:
        """Extract user ID from Starlette request."""
        if self.config.identity_header:
            user_id = request.headers.get(self.config.identity_header)
            if user_id:
                return user_id

        for header in ["X-User-ID", "X-Auth-User-ID", "Remote-User"]:
            user_id = request.headers.get(header)
            if user_id:
                return user_id

        return None

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        """Process the request through Argos."""
        if self.should_skip(request.url.path):
            return await call_next(request)

        blocked, reason = await self.check_blocklist(request)
        if blocked:
            return Response(
                content=json.dumps({"error": "blocked", "reason": "IP blocked by Argos"}),
                status_code=403,
                media_type="application/json",
                headers={"X-Argos-Verdict": "block", "X-Argos-Reason": "ip_blocked"},
            )

        decision = await self.process(request, source="middleware-starlette")

        if decision.verdict.lower() == "block" and self.config.mode == "sync":
            return Response(
                content=json.dumps({"error": "blocked", "reason": decision.reason}),
                status_code=403,
                media_type="application/json",
                headers={
                    "X-Argos-Verdict": "block",
                    "X-Argos-Reason": decision.reason.replace("\n", " ").replace("\r", " "),
                },
            )

        response = await call_next(request)
        response.headers["X-Argos-Verdict"] = decision.verdict
        response.headers["X-Argos-Reason"] = decision.reason

        return response
