"""Jidar SDK - FastAPI Middleware"""

import logging
from typing import Any, Optional

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware

from .base import BaseMiddleware, MiddlewareConfig
from ..client import JidarClient
from ..models import Decision

logger = logging.getLogger("jidar.middleware.fastapi")


class FastAPIMiddleware(BaseHTTPMiddleware):
    """FastAPI middleware for Jidar security."""
    
    def __init__(self, app: Any, client: JidarClient, config: Optional[MiddlewareConfig] = None):
        super().__init__(app)
        BaseMiddleware.__init__(self, client, config)
    
    def get_request_data(self, request: Request) -> dict:
        """Extract data from FastAPI request."""
        data = {
            "method": request.method,
            "path": request.url.path,
            "query": str(request.url.query),
        }
        
        if self.config.include_headers:
            data["headers"] = dict(request.headers)
        
        return data
    
    def get_client_ip(self, request: Request) -> str:
        """Extract client IP from FastAPI request."""
        # Check X-Forwarded-For header first (for reverse proxies)
        forwarded = request.headers.get("X-Forwarded-For")
        if forwarded:
            return forwarded.split(",")[0].strip()
        
        # Check X-Real-IP header
        real_ip = request.headers.get("X-Real-IP")
        if real_ip:
            return real_ip
        
        # Fall back to client host
        if request.client:
            return request.client.host
        
        return "unknown"
    
    def get_user_id(self, request: Request) -> Optional[str]:
        """Extract user ID from FastAPI request."""
        # Check custom identity header
        if self.config.identity_header:
            user_id = request.headers.get(self.config.identity_header)
            if user_id:
                return user_id
        
        # Check common auth headers
        for header in ["X-User-ID", "X-Auth-User-ID", "Remote-User"]:
            user_id = request.headers.get(header)
            if user_id:
                return user_id
        
        return None
    
    async def dispatch(self, request: Request, call_next):
        """Process the request through Jidar."""
        # Skip excluded paths
        if self.should_skip(request.url.path):
            return await call_next(request)
        
        # Check if IP is blocked (fail-fast)
        blocked, reason = await self.check_blocklist(request)
        if blocked:
            return Response(
                content='{"error": "blocked", "reason": "IP blocked by Jidar: ' + reason + '"}',
                status_code=403,
                media_type="application/json",
                headers={"X-Jidar-Verdict": "block", "X-Jidar-Reason": "ip_blocked:" + reason},
            )
        
        # Get decision
        decision = await self.process(request)
        
        # If blocked in sync mode, return error
        if decision.verdict.lower() == "block" and self.config.mode == "sync":
            return Response(
                content='{"error": "blocked", "reason": "' + decision.reason + '"}',
                status_code=403,
                media_type="application/json",
            )
        
        # Add decision headers for application to use
        response = await call_next(request)
        response.headers["X-Jidar-Verdict"] = decision.verdict
        response.headers["X-Jidar-Reason"] = decision.reason
        
        return response
