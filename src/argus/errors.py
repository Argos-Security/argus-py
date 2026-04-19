"""Argus SDK - Error Types"""


class ArgusError(Exception):
    """Base exception for all Argus errors."""

    def __init__(self, message: str):
        self.message = message
        super().__init__(self.message)


class ArgusAPIError(ArgusError):
    """Exception for API errors (non-2xx responses)."""

    def __init__(self, message: str, status_code: int, response: str):
        self.message = message
        self.status_code = status_code
        self.response = response
        super().__init__(self.message)


class ArgusAuthenticationError(ArgusAPIError):
    """Exception for authentication errors (401)."""

    pass


class ArgusRateLimitError(ArgusAPIError):
    """Exception for rate limit errors (429)."""

    def __init__(self, message: str, status_code: int, response: str, retry_after: float):
        super().__init__(message, status_code, response)
        self.retry_after = retry_after


class ArgusTimeoutError(ArgusError):
    """Exception for timeout errors."""

    pass


class ArgusCircuitOpenError(ArgusError):
    """Exception when circuit breaker is open."""

    pass


class ArgusValidationError(ArgusError):
    """Exception for validation errors."""

    pass


class ArgusQueueFullError(ArgusError):
    """Exception when event queue is full."""

    pass
