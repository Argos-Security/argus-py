"""Jidar SDK - Error Types"""


class JidarError(Exception):
    """Base exception for all Jidar errors."""
    
    def __init__(self, message: str):
        self.message = message
        super().__init__(self.message)


class JidarAPIError(JidarError):
    """Exception for API errors (non-2xx responses)."""
    
    def __init__(self, message: str, status_code: int, response: str):
        self.message = message
        self.status_code = status_code
        self.response = response
        super().__init__(self.message)


class JidarAuthenticationError(JidarAPIError):
    """Exception for authentication errors (401)."""
    pass


class JidarRateLimitError(JidarAPIError):
    """Exception for rate limit errors (429)."""
    
    def __init__(self, message: str, status_code: int, response: str, retry_after: float):
        super().__init__(message, status_code, response)
        self.retry_after = retry_after


class JidarTimeoutError(JidarError):
    """Exception for timeout errors."""
    pass


class JidarCircuitOpenError(JidarError):
    """Exception when circuit breaker is open."""
    pass


class JidarValidationError(JidarError):
    """Exception for validation errors."""
    pass


class JidarQueueFullError(JidarError):
    """Exception when event queue is full."""
    pass
