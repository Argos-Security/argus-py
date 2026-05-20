"""Default outbound transport — wraps `urllib.request`, applies SDK
headers, runs the retry loop, feeds success / failure into the breaker."""

import json
import logging
import time
from typing import Optional
from urllib.error    import HTTPError, URLError
from urllib.parse    import urljoin
from urllib.request  import Request, urlopen

from ...domain.configuration import ArgosConfig
from ...domain.errors        import ArgosCircuitOpenError, ArgosError, ArgosTimeoutError
from ...domain.resilience    import CircuitBreaker, RetryCalculator, RetryConfig
from ...ports.outbound.transport import ArgosTransport, TransportRequest, TransportResponse


logger = logging.getLogger("argos.transport")


class UrllibArgosTransport(ArgosTransport):
    """`urllib.request`-based transport. Stdlib-only."""

    def __init__(
        self,
        config:  ArgosConfig,
        breaker: CircuitBreaker,
        env_id_provider,
    ):
        self._config  = config
        self._breaker = breaker
        self._env_id  = env_id_provider
        self._retry = RetryCalculator(RetryConfig(
            strategy   = config.retry_strategy,
            base_delay = config.retry_base_delay,
            max_delay  = config.retry_max_delay,
            jitter     = config.retry_jitter,
            max_retries = config.max_retries,
        ))

    def send(self, request: TransportRequest) -> TransportResponse:
        if self._breaker.is_open():
            raise ArgosCircuitOpenError("Circuit breaker is open. Too many recent failures.")

        url = urljoin(self._config.base_url, request.endpoint)
        if request.query:
            qs = "&".join(f"{k}={v}" for k, v in request.query.items())
            url = f"{url}?{qs}"

        body_bytes = json.dumps(request.body).encode("utf-8") if request.body is not None else None
        headers    = self._build_headers(request.extra_headers)

        last_err: Optional[Exception] = None
        for attempt in range(self._config.max_retries + 1):
            try:
                req = Request(url, data=body_bytes, headers=headers, method=request.method)
                with urlopen(req, timeout=self._config.timeout) as response:
                    text = response.read().decode("utf-8") if response.length else response.read().decode("utf-8")
                    status = response.status
                    self._breaker.record_success()
                    return TransportResponse(status=status, body=text)

            except HTTPError as e:
                body = e.read().decode("utf-8") if e.fp else ""
                status = e.code
                retry_after: Optional[float] = None
                if status == 429:
                    try:    retry_after = float(e.headers.get("Retry-After", 60))
                    except (ValueError, TypeError): retry_after = 60.0
                if 200 <= status < 300:
                    self._breaker.record_success()
                # Server errors retry; client errors flow through.
                if status >= 500 and attempt < self._config.max_retries:
                    time.sleep(self._retry.calculate_delay(attempt + 1))
                    continue
                if status >= 500:
                    self._breaker.record_failure()
                return TransportResponse(status=status, body=body, retry_after_secs=retry_after)

            except URLError as e:
                last_err = ArgosError(f"Connection error: {e.reason}")
                if attempt < self._config.max_retries:
                    time.sleep(self._retry.calculate_delay(attempt + 1))
                else:
                    self._breaker.record_failure()

            except TimeoutError as e:
                last_err = ArgosTimeoutError(f"Request timeout: {e}")
                if attempt < self._config.max_retries:
                    time.sleep(self._retry.calculate_delay(attempt + 1))
                else:
                    self._breaker.record_failure()

            except Exception as e:
                last_err = ArgosError(f"Unexpected error: {e}")
                self._breaker.record_failure()
                raise

        raise last_err or ArgosError("Unknown transport error")

    def _build_headers(self, extra: dict[str, str]) -> dict[str, str]:
        h = {
            "Content-Type":            "application/json",
            "X-API-Key":               self._config.api_key,
            "User-Agent":              "Argos-Python-SDK/1.0.0",
            "X-Argos-Schema-Version":  "2",
        }
        env_id = self._env_id()
        if env_id:
            h["X-Environment-ID"] = env_id
        if extra:
            h.update(extra)
        return h
