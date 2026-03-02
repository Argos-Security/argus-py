"""Jidar SDK - Flask Middleware"""

import logging
from typing import Any, Optional

from .base import BaseMiddleware, MiddlewareConfig
from ..client import JidarClient
from ..models import Decision

logger = logging.getLogger("jidar.middleware.flask")


class FlaskMiddleware:
    """Flask middleware for Jidar security."""
    
    def __init__(self, app: Any, client: JidarClient, config: Optional[MiddlewareConfig] = None):
        self.app = app
        self.client = client
        self.config = config or MiddlewareConfig()
        self._register_middleware()
    
    def _register_middleware(self):
        """Register the middleware with Flask."""
        self.app.before_request(self._before_request)
        self.app.after_request(self._after_request)
    
    def get_request_data(self, request) -> dict:
        """Extract data from Flask request."""
        data = {
            "method": request.method,
            "path": request.path,
            "query": request.query_string.decode() if request.query_string else "",
        }
        
        if self.config.include_headers:
            data["headers"] = dict(request.headers)
        
        return data
    
    def get_client_ip(self, request) -> str:
        """Extract client IP from Flask request."""
        forwarded = request.headers.get("X-Forwarded-For")
        if forwarded:
            return forwarded.split(",")[0].strip()
        
        real_ip = request.headers.get("X-Real-IP")
        if real_ip:
            return real_ip
        
        return request.remote_addr or "unknown"
    
    def get_user_id(self, request) -> Optional[str]:
        """Extract user ID from Flask request."""
        if self.config.identity_header:
            user_id = request.headers.get(self.config.identity_header)
            if user_id:
                return user_id
        
        for header in ["X-User-ID", "X-Auth-User-ID", "Remote-User"]:
            user_id = request.headers.get(header)
            if user_id:
                return user_id
        
        return None
    
    def build_payload(self, request) -> dict:
        """Build the event payload from request."""
        if self.config.custom_payload_builder:
            return self.config.custom_payload_builder(request)
        
        data = self.get_request_data(request)
        
        payload = {
            "event_type": data.get("method", "request").lower(),
            "path": data.get("path", ""),
            "user_id": self.get_user_id(request) or data.get("user_id", "anonymous"),
            "ip_address": self.get_client_ip(request),
            "status": "success",
        }
        
        if self.config.include_headers and data.get("headers"):
            payload["headers"] = data.get("headers")
        
        return payload
    
    def _before_request(self):
        """Process request before it reaches the route handler."""
        from flask import request, g
        
        # Skip excluded paths
        if self.should_skip(request.path):
            return None
        
        # Check if IP is blocked (fail-fast)
        client_ip = self.get_client_ip(request)
        if client_ip and client_ip != "unknown":
            try:
                blocked, reason = self.client.is_blocked(client_ip)
                if blocked:
                    response = {
                        "error": "blocked",
                        "reason": "IP blocked by Jidar: " + reason
                    }
                    from flask import make_response
                    resp = make_response(response, 403)
                    resp.headers["X-Jidar-Verdict"] = "block"
                    resp.headers["X-Jidar-Reason"] = "ip_blocked:" + reason
                    return resp
            except Exception as e:
                logger.error(f"Error checking blocklist: {e}")
        
        # Get decision based on mode
        if self.config.mode == "sync":
            # Synchronous: wait for decision
            try:
                payload = self.build_payload(request)
                event = self.client.ingest(
                    payload=payload,
                    metadata={"source": "middleware-flask-sync"},
                )
                decision = self.client.get_decision(event.id)
                g.jidar_decision = decision
                
                if decision.verdict.lower() == "block":
                    return {
                        "error": "blocked",
                        "reason": decision.reason
                    }, 403
            except Exception as e:
                logger.error(f"Error processing request: {e}")
        else:
            # Asynchronous: queue and continue
            try:
                payload = self.build_payload(request)
                self.client.queue_event(
                    payload=payload,
                    metadata={"source": "middleware-flask-async"},
                )
            except Exception as e:
                logger.error(f"Error queueing event: {e}")
        
        return None
    
    def _after_request(self, response):
        """Add Jidar headers to response."""
        from flask import g
        
        # Add decision headers if available
        if hasattr(g, "jidar_decision"):
            decision = g.jidar_decision
            response.headers["X-Jidar-Verdict"] = decision.verdict
            response.headers["X-Jidar-Reason"] = decision.reason
        else:
            response.headers["X-Jidar-Verdict"] = "allow"
            response.headers["X-Jidar-Reason"] = "async_pending"
        
        return response
