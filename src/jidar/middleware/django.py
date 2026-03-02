"""Jidar SDK - Django Middleware"""

import logging
from typing import Any, Optional

from .base import MiddlewareConfig
from ..client import JidarClient
from ..models import Decision

logger = logging.getLogger("jidar.middleware.django")


class DjangoMiddleware:
    """
    Django middleware for Jidar security.
    
    Usage in settings.py:
        MIDDLEWARE = [
            ...
            'jidar.middleware.django.JidarMiddleware',
            ...
        ]
    
    And add to settings:
        JIDAR_API_KEY = 'your-api-key'
        JIDAR_BASE_URL = 'http://localhost:7656'
    """
    
    def __init__(self, get_response):
        self.get_response = get_response
        # Lazy import to avoid loading Django settings at import time
        self._client = None
        self._config = None
    
    @property
    def client(self):
        if self._client is None:
            from django.conf import settings
            api_key = getattr(settings, 'JIDAR_API_KEY', None)
            if not api_key:
                raise ValueError("JIDAR_API_KEY not configured in Django settings")
            
            from ..client import create_client
            base_url = getattr(settings, 'JIDAR_BASE_URL', 'http://localhost:7656')
            self._client = create_client(api_key=api_key, base_url=base_url)
        return self._client
    
    @property
    def config(self):
        if self._config is None:
            from django.conf import settings
            self._config = MiddlewareConfig(
                mode=getattr(settings, 'JIDAR_MODE', 'async'),
                include_headers=getattr(settings, 'JIDAR_INCLUDE_HEADERS', True),
                exclude_paths=getattr(settings, 'JIDAR_EXCLUDE_PATHS', ['/health', '/admin']),
            )
        return self._config
    
    def __call__(self, request):
        # Skip excluded paths
        if self.should_skip(request.path):
            return self.get_response(request)
        
        # Build payload
        payload = self.build_payload(request)
        
        decision = Decision(verdict="allow", reason="async_pending")
        
        if self.config.mode == "sync":
            try:
                event = self.client.ingest(
                    payload=payload,
                    metadata={"source": "middleware-django-sync"},
                )
                decision = self.client.get_decision(event.id)
                
                if decision.verdict.lower() == "block":
                    from django.http import JsonResponse
                    return JsonResponse(
                        {"error": "blocked", "reason": decision.reason},
                        status=403,
                    )
            except Exception as e:
                logger.error(f"Error processing request: {e}")
        else:
            try:
                self.client.queue_event(
                    payload=payload,
                    metadata={"source": "middleware-django-async"},
                )
            except Exception as e:
                logger.error(f"Error queueing event: {e}")
        
        # Add headers to request for views to access
        request.jidar_decision = decision
        
        response = self.get_response(request)
        
        # Add response headers
        response["X-Jidar-Verdict"] = decision.verdict
        response["X-Jidar-Reason"] = decision.reason
        
        return response
    
    def should_skip(self, path: str) -> bool:
        """Check if path should be skipped."""
        for exclude in self.config.exclude_paths:
            if path.startswith(exclude):
                return True
        return False
    
    def build_payload(self, request) -> dict:
        """Build the event payload from Django request."""
        payload = {
            "event_type": request.method.lower(),
            "path": request.path,
            "user_id": self.get_user_id(request) or "anonymous",
            "ip_address": self.get_client_ip(request),
            "status": "success",
        }
        
        if self.config.include_headers:
            payload["headers"] = dict(request.headers)
        
        return payload
    
    def get_client_ip(self, request) -> str:
        """Extract client IP from Django request."""
        x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
        if x_forwarded_for:
            return x_forwarded_for.split(',')[0].strip()
        
        x_real_ip = request.META.get('HTTP_X_REAL_IP')
        if x_real_ip:
            return x_real_ip
        
        return request.META.get('REMOTE_ADDR', 'unknown')
    
    def get_user_id(self, request) -> Optional[str]:
        """Extract user ID from Django request."""
        # Check if user is authenticated
        if hasattr(request, 'user') and request.user.is_authenticated:
            return str(request.user.id)
        
        # Check custom header
        header = self.config.identity_header
        if header:
            user_id = request.META.get(f'HTTP_{header.upper().replace("-", "_")}')
            if user_id:
                return user_id
        
        return None
