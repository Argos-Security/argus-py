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

# ─── Version (single source of truth) ───────────────────────────────────
from dataclasses import dataclass, field

from ._version import __version__

# ─── Composition root ────────────────────────────────────────────────────
from .composition import ArgosClient, create_client

# ─── Configuration ──────────────────────────────────────────────────────
from .domain.configuration import ArgosConfig, RetryStrategy

# ─── Errors ─────────────────────────────────────────────────────────────
from .domain.errors import (
    ArgosAPIError,
    ArgosAuthenticationError,
    ArgosCircuitOpenError,
    ArgosError,
    ArgosQueueFullError,
    ArgosRateLimitError,
    ArgosTimeoutError,
    ArgosValidationError,
)

# Alias: old `CircuitOpenError` lived in core; new SDK uses ArgosCircuitOpenError.
CircuitOpenError = ArgosCircuitOpenError

# ─── Models ─────────────────────────────────────────────────────────────
# ─── Adapters (advanced) ────────────────────────────────────────────────
from .adapters.http import HttpSpecSource, UrllibArgosTransport

# ─── Application services (advanced) ────────────────────────────────────
from .application.services import SpecValidationService

# ─── Caching ────────────────────────────────────────────────────────────
from .domain.caching import BlocklistCache
from .domain.models import (
    BlocklistEntry,
    BlockStatus,
    Decision,
    Event,
    InvalidVerdictError,
    Investigation,
    Session,
    Verdict,
    normalize_event_response,
)

# ─── Resilience (advanced) ──────────────────────────────────────────────
from .domain.resilience import (
    CircuitBreaker,
    CircuitBreakerConfig,
    RetryCalculator,
    RetryConfig,
    calculate_delay,
)

# ─── Validation ─────────────────────────────────────────────────────────
from .domain.validation import (
    OpenApiSpec,
    OpenApiValidator,
    SdkValidationResult,
    SdkValidationViolation,
    ValidationError,
    validate_metadata,
)

# ─── Ports (advanced / for tests) ───────────────────────────────────────
from .ports.outbound import (
    ArgosTransport,
    Clock,
    Diagnostics,
    LoggingDiagnostics,
    NullDiagnostics,
    SpecSource,
    SystemClock,
    TransportRequest,
    TransportResponse,
)

# Legacy alias
HTTPTransport = UrllibArgosTransport

# ─── Application use cases (advanced) — old BlocklistManager alias ──────
from .application.use_cases import BlockEntityUseCase

BlocklistManager = BlockEntityUseCase

# ─── TransportConfig: legacy class kept for backwards compat ────────────


@dataclass
class TransportConfig:
    base_url: str = "https://api.argossecops.com"
    timeout: float = 30.0
    headers: dict = field(default_factory=dict)


__all__ = [
    "__version__",
    # Composition
    "ArgosClient",
    "ArgosConfig",
    "create_client",
    # Errors
    "ArgosError",
    "ArgosAPIError",
    "ArgosAuthenticationError",
    "ArgosRateLimitError",
    "ArgosTimeoutError",
    "ArgosCircuitOpenError",
    "ArgosValidationError",
    "ArgosQueueFullError",
    "CircuitOpenError",
    # Models
    "Decision",
    "Event",
    "Investigation",
    "Session",
    "InvalidVerdictError",
    "BlocklistEntry",
    "BlockStatus",
    "Verdict",
    "normalize_event_response",
    # Resilience
    "CircuitBreaker",
    "CircuitBreakerConfig",
    "RetryStrategy",
    "RetryCalculator",
    "RetryConfig",
    "calculate_delay",
    # Caching
    "BlocklistCache",
    # Validation
    "validate_metadata",
    "ValidationError",
    "OpenApiSpec",
    "OpenApiValidator",
    "SdkValidationResult",
    "SdkValidationViolation",
    "SpecValidationService",
    # Ports
    "ArgosTransport",
    "TransportRequest",
    "TransportResponse",
    "SpecSource",
    "Clock",
    "SystemClock",
    "Diagnostics",
    "LoggingDiagnostics",
    "NullDiagnostics",
    # Adapters
    "UrllibArgosTransport",
    "HttpSpecSource",
    # Legacy aliases
    "HTTPTransport",
    "TransportConfig",
    "BlocklistManager",
]


def create_middleware(client, mode="async", **kwargs):
    """Auto-detect an installed framework and return its middleware.

    The first framework found in the order FastAPI, Starlette, Flask,
    Django wins. This helper is a convenience; production apps should
    import their framework's middleware explicitly.
    """
    from .middleware.base import create_middleware as _create

    return _create(client, mode=mode, **kwargs)
