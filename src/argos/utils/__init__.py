"""Re-export shim — old `argos.utils` namespace now resolves to the
new hexagonal layout. Kept for backwards compat (middlewares import
`extract_client_ip`, `EventPayloadBuilder`, errors via this module)."""

from .ip import extract_client_ip
from ..domain.events.payload_builder import EventPayloadBuilder
from ..domain.errors import (
    ArgosError,
    ArgosAPIError,
    ArgosAuthenticationError,
    ArgosRateLimitError,
    ArgosTimeoutError,
    ArgosCircuitOpenError,
    ArgosValidationError,
    ArgosQueueFullError,
)

__all__ = [
    "extract_client_ip",
    "EventPayloadBuilder",
    "ArgosError", "ArgosAPIError", "ArgosAuthenticationError",
    "ArgosRateLimitError", "ArgosTimeoutError", "ArgosCircuitOpenError",
    "ArgosValidationError", "ArgosQueueFullError",
]
