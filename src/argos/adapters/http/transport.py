"""Default outbound transport — wraps ``urllib.request``, applies SDK
headers, runs the retry loop, feeds success / failure into the breaker."""

import json
import logging
import time
from typing import Optional
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urljoin
from urllib.request import Request, urlopen

from ..._version import __version__
from ...domain.configuration import ArgosConfig
from ...domain.errors import (
    ArgosCircuitOpenError,
    ArgosError,
    ArgosTimeoutError,
)
from ...domain.resilience import CircuitBreaker, RetryCalculator, RetryConfig
from ...ports.outbound.transport import ArgosTransport, TransportRequest, TransportResponse

logger = logging.getLogger("argos.transport")


class UrllibArgosTransport(ArgosTransport):
    """``urllib.request``-based transport. Standard library only."""

    def __init__(
        self,
        config: ArgosConfig,
        breaker: CircuitBreaker,
        env_id_provider,
    ):
        self._config = config
        self._breaker = breaker
        self._env_id = env_id_provider
        self._retry = RetryCalculator(
            RetryConfig(
                strategy=config.retry_strategy,
                base_delay=config.retry_base_delay,
                max_delay=config.retry_max_delay,
                jitter=config.retry_jitter,
                max_retries=config.max_retries,
            )
        )

    def send(self, request: TransportRequest) -> TransportResponse:
        if self._breaker.is_open():
            raise ArgosCircuitOpenError("Circuit breaker is open. Too many recent failures.")

        url = urljoin(self._config.base_url, request.endpoint)
        if request.query:
            url = f"{url}?{urlencode(request.query)}"

        body_bytes = json.dumps(request.body).encode("utf-8") if request.body is not None else None
        headers = self._build_headers(request.extra_headers)
        attempts = max(0, int(self._config.max_retries)) + 1

        last_err: Optional[Exception] = None
        for attempt in range(attempts):
            try:
                req = Request(url, data=body_bytes, headers=headers, method=request.method)
                with urlopen(req, timeout=self._config.timeout) as response:
                    text = response.read().decode("utf-8")
                    status = response.status
                    self._breaker.record_success()
                    return TransportResponse(status=status, body=text)

            except HTTPError as e:
                body = e.read().decode("utf-8") if e.fp else ""
                status = e.code
                retry_after: Optional[float] = None
                if status == 429:
                    try:
                        retry_after = float(e.headers.get("Retry-After", 60))
                    except (ValueError, TypeError):
                        retry_after = 60.0
                # Server errors retry; client errors flow through.
                if status >= 500 and attempt + 1 < attempts:
                    time.sleep(self._retry.calculate_delay(attempt + 1))
                    continue
                if status >= 500:
                    self._breaker.record_failure()
                return TransportResponse(status=status, body=body, retry_after_secs=retry_after)

            except (URLError, TimeoutError) as e:
                if isinstance(e, TimeoutError) and not isinstance(e, URLError):
                    last_err = ArgosTimeoutError(f"Request timeout: {e}")
                else:
                    last_err = ArgosError(f"Connection error: {e}")
                if attempt + 1 < attempts:
                    time.sleep(self._retry.calculate_delay(attempt + 1))
                else:
                    self._breaker.record_failure()

            except Exception as e:
                self._breaker.record_failure()
                raise ArgosError(f"Unexpected transport error: {e}") from e

        raise last_err or ArgosError("Unknown transport error")

    def _build_headers(self, extra: dict[str, str]) -> dict[str, str]:
        h = {
            "Content-Type": "application/json",
            "X-API-Key": self._config.api_key,
            "User-Agent": f"Argos-Python-SDK/{__version__}",
            "X-Argos-Schema-Version": "2",
        }
        env_id = self._env_id()
        if env_id:
            h["X-Environment-ID"] = env_id
        if extra:
            h.update(extra)
        return h
