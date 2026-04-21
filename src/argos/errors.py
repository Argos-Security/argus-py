"""argos SDK - Error Types"""


class argosError(Exception):
    """Base exception for all argos errors."""

    def __init__(self, message: str):
        self.message = message
        super().__init__(self.message)


class argosAPIError(argosError):
    """Exception for API errors (non-2xx responses)."""

    def __init__(self, message: str, status_code: int, response: str):
        self.message = message
        self.status_code = status_code
        self.response = response
        super().__init__(self.message)


class argosAuthenticationError(argosAPIError):
    """Exception for authentication errors (401)."""

    pass


class argosRateLimitError(argosAPIError):
    """Exception for rate limit errors (429)."""

    def __init__(self, message: str, status_code: int, response: str, retry_after: float):
        super().__init__(message, status_code, response)
        self.retry_after = retry_after


class argosTimeoutError(argosError):
    """Exception for timeout errors."""

    pass


class argosCircuitOpenError(argosError):
    """Exception when circuit breaker is open."""

    pass


class argosValidationError(argosError):
    """Exception for validation errors."""

    pass


class argosQueueFullError(argosError):
    """Exception when event queue is full."""

    pass
