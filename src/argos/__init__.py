"""
Argos Security SDK — Python.

Hexagonal architecture:
  • domain/        pure logic, no I/O
  • ports/         interfaces (inbound + outbound)
  • application/   use cases composing the ports
  • adapters/http/ concrete outbound port implementations (urllib)
  • composition/   ArgosClient facade
  • middleware/    framework adapters (FastAPI, Flask, Django, Starlette)
"""

# ─── Composition root ────────────────────────────────────────────────────
from .composition import ArgosClient, create_client

# ─── Configuration ──────────────────────────────────────────────────────
from .domain.configuration import ArgosConfig, RetryStrategy

# ─── Errors ─────────────────────────────────────────────────────────────
from .domain.errors import (
    ArgosError,
    ArgosAPIError,
    ArgosAuthenticationError,
    ArgosRateLimitError,
    ArgosTimeoutError,
    ArgosCircuitOpenError,
    ArgosValidationError,
    ArgosQueueFullError,
)
# Alias: old `CircuitOpenError` lived in core; new SDK uses ArgosCircuitOpenError.
CircuitOpenError = ArgosCircuitOpenError

# ─── Models ─────────────────────────────────────────────────────────────
from .domain.models import (
    Decision, Event, Investigation, Session,
    BlocklistEntry, BlockStatus, Verdict,
    normalize_event_response,
)

# ─── Resilience (advanced) ──────────────────────────────────────────────
from .domain.resilience import (
    CircuitBreaker, CircuitBreakerConfig,
    RetryCalculator, RetryConfig, calculate_delay,
)

# ─── Caching ────────────────────────────────────────────────────────────
from .domain.caching import BlocklistCache

# ─── Validation ─────────────────────────────────────────────────────────
from .domain.validation import (
    validate_metadata, ValidationError,
    OpenApiSpec, OpenApiValidator,
    SdkValidationResult, SdkValidationViolation,
)

# ─── Application services (advanced) ────────────────────────────────────
from .application.services import SpecValidationService

# ─── Ports (advanced / for tests) ───────────────────────────────────────
from .ports.outbound import (
    ArgosTransport, TransportRequest, TransportResponse,
    SpecSource,
    Clock, SystemClock,
    Diagnostics, LoggingDiagnostics, NullDiagnostics,
)

# ─── Adapters (advanced) ────────────────────────────────────────────────
from .adapters.http import UrllibArgosTransport, HttpSpecSource
# Legacy alias
HTTPTransport = UrllibArgosTransport

# ─── Application use cases (advanced) — old BlocklistManager alias ──────
from .application.use_cases import BlockEntityUseCase
BlocklistManager = BlockEntityUseCase

# ─── TransportConfig: legacy class kept for backwards compat ────────────
from dataclasses import dataclass, field
@dataclass
class TransportConfig:
    base_url: str = "https://api.argossecops.com"
    timeout:  float = 30.0
    headers:  dict = field(default_factory=dict)


__version__ = "1.3.0"


__all__ = [
    # Composition
    "ArgosClient", "ArgosConfig", "create_client",
    # Errors
    "ArgosError", "ArgosAPIError", "ArgosAuthenticationError",
    "ArgosRateLimitError", "ArgosTimeoutError", "ArgosCircuitOpenError",
    "ArgosValidationError", "ArgosQueueFullError", "CircuitOpenError",
    # Models
    "Decision", "Event", "Investigation", "Session",
    "BlocklistEntry", "BlockStatus", "Verdict", "normalize_event_response",
    # Resilience
    "CircuitBreaker", "CircuitBreakerConfig",
    "RetryStrategy", "RetryCalculator", "RetryConfig", "calculate_delay",
    # Caching
    "BlocklistCache",
    # Validation
    "validate_metadata", "ValidationError",
    "OpenApiSpec", "OpenApiValidator",
    "SdkValidationResult", "SdkValidationViolation",
    "SpecValidationService",
    # Ports
    "ArgosTransport", "TransportRequest", "TransportResponse",
    "SpecSource", "Clock", "SystemClock",
    "Diagnostics", "LoggingDiagnostics", "NullDiagnostics",
    # Adapters
    "UrllibArgosTransport", "HttpSpecSource",
    # Legacy aliases
    "HTTPTransport", "TransportConfig", "BlocklistManager",
]


def create_middleware(client, mode="async", **kwargs):
    """Auto-detect framework + return its middleware."""
    try:
        from .middleware.fastapi import FastAPIMiddleware  # noqa: F401
        return FastAPIMiddleware
    except ImportError: pass
    try:
        from .middleware.flask import FlaskMiddleware  # noqa: F401
        return FlaskMiddleware
    except ImportError: pass
    try:
        from .middleware.django import DjangoMiddleware  # noqa: F401
        return DjangoMiddleware
    except ImportError: pass
    raise ImportError(
        "No compatible framework detected. Install FastAPI, Flask, or Django to use middleware."
    )
