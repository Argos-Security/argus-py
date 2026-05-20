"""Pure state machine: counts consecutive failures, opens after threshold,
auto-closes after timeout. Time is read via the clock port so tests can
skip forward without sleeping."""

import logging
from dataclasses import dataclass, field
from threading import Lock
from typing import Optional

from ...ports.outbound.clock import Clock, SystemClock

logger = logging.getLogger("argos.circuit")


@dataclass
class CircuitBreakerConfig:
    threshold: int = 5
    timeout:   float = 60.0


@dataclass
class CircuitBreaker:
    """Trip on `threshold` consecutive failures, half-open after `timeout`."""

    config: CircuitBreakerConfig = field(default_factory=CircuitBreakerConfig)
    clock:  Clock = field(default_factory=SystemClock)
    _failure_count:     int = field(default=0,    repr=False)
    _last_failure_time: Optional[float] = field(default=None, repr=False)
    _circuit_open:      bool = field(default=False, repr=False)
    _lock: Lock = field(default_factory=Lock, repr=False)

    def is_open(self) -> bool:
        if not self._circuit_open:
            return False
        if self._last_failure_time is not None:
            elapsed = self.clock.now() - self._last_failure_time
            if elapsed > self.config.timeout:
                self._circuit_open = False
                self._failure_count = 0
                return False
        return True

    def record_success(self) -> None:
        with self._lock:
            self._failure_count = 0
            self._circuit_open  = False

    def record_failure(self) -> None:
        with self._lock:
            self._failure_count += 1
            self._last_failure_time = self.clock.now()
            if self._failure_count >= self.config.threshold:
                self._circuit_open = True
                logger.warning(f"Circuit breaker opened after {self._failure_count} failures")
