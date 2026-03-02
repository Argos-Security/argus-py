"""
Jidar Security SDK

A production-grade SDK for integrating Jidar security services into your application.

Features:
- Production Ready: Circuit breaker, retry with exponential backoff
- Framework Middleware: Drop-in middleware for FastAPI, Flask, Django, Starlette
- Sync Operations: Synchronous API methods
- Offline Resilience: Local event queue for high-throughput scenarios

Example:
    from jidar import create_client
    
    # Initialize client
    client = create_client(
        api_key="jidar_env_...",
        base_url="https://api.jidar.io"
    )
    
    # Manual integration
    event = client.ingest({
        "event_type": "login",
        "user_id": "user123",
        "status": "success"
    })
    
    decision = client.get_decision(event.id)
    if decision.verdict == "block":
        # block the request
        pass
"""

from .client import JidarClient, JidarConfig, create_client
from .errors import (
    JidarError,
    JidarAPIError,
    JidarAuthenticationError,
    JidarRateLimitError,
    JidarTimeoutError,
    JidarCircuitOpenError,
)
from .models import Decision, Event, Investigation, Session

__version__ = "1.0.0"

__all__ = [
    # Client
    "JidarClient",
    "JidarConfig", 
    "create_client",
    # Errors
    "JidarError",
    "JidarAPIError",
    "JidarAuthenticationError",
    "JidarRateLimitError",
    "JidarTimeoutError",
    "JidarCircuitOpenError",
    # Models
    "Decision",
    "Event",
    "Investigation",
    "Session",
]


def create_middleware(client, mode="async", **kwargs):
    """
    Create a Jidar middleware function.
    
    Args:
        client: JidarClient instance
        mode: "sync" (wait for decision) or "async" (queue and continue)
        **kwargs: Additional options
        
    Returns:
        Middleware function
    """
    try:
        from .middleware.fastapi import FastAPIMiddleware
        from .middleware.base import MiddlewareConfig
        return FastAPIMiddleware
    except ImportError:
        pass
    
    try:
        from .middleware.flask import FlaskMiddleware
        return FlaskMiddleware
    except ImportError:
        pass
    
    try:
        from .middleware.django import DjangoMiddleware
        return DjangoMiddleware
    except ImportError:
        pass
    
    raise ImportError(
        "No compatible framework detected. "
        "Install FastAPI, Flask, or Django to use middleware."
    )


# Lazy import middleware classes
def __getattr__(name):
    if name == "FastAPIMiddleware":
        from .middleware.fastapi import FastAPIMiddleware
        return FastAPIMiddleware
    elif name == "FlaskMiddleware":
        from .middleware.flask import FlaskMiddleware
        return FlaskMiddleware
    elif name == "StarletteMiddleware":
        from .middleware.starlette import StarletteMiddleware
        return StarletteMiddleware
    elif name == "DjangoMiddleware":
        from .middleware.django import DjangoMiddleware
        return DjangoMiddleware
    elif name == "MiddlewareConfig":
        from .middleware.base import MiddlewareConfig
        return MiddlewareConfig
    elif name == "BaseMiddleware":
        from .middleware.base import BaseMiddleware
        return BaseMiddleware
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
