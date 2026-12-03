"""Argos SDK error hierarchy."""


class ArgosError(Exception):
    """Base exception for all Argos errors."""

    def __init__(self, message: str):
        self.message = message
        super().__init__(message)


class ArgosAPIError(ArgosError):
    """Non-2xx API response."""

    def __init__(self, message: str, status_code: int, response: str):
        self.message = message
        self.status_code = status_code
        self.response = response
        super().__init__(message)


class ArgosAuthenticationError(ArgosAPIError):
    """401."""


class ArgosRateLimitError(ArgosAPIError):
    """429."""

    def __init__(self, message: str, status_code: int, response: str, retry_after: float):
        super().__init__(message, status_code, response)
        self.retry_after = retry_after


class ArgosTimeoutError(ArgosError):
    """Request timeout."""


class ArgosCircuitOpenError(ArgosError):
    """Circuit breaker is open — requests paused."""


class ArgosValidationError(ArgosError):
    """Validation failed."""


class ArgosQueueFullError(ArgosError):
    """Event queue is full."""


__all__ = [
    "ArgosError",
    "ArgosAPIError",
    "ArgosAuthenticationError",
    "ArgosRateLimitError",
    "ArgosTimeoutError",
    "ArgosCircuitOpenError",
    "ArgosValidationError",
    "ArgosQueueFullError",
]
