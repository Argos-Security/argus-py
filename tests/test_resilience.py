"""Circuit breaker and retry-backoff tests (deterministic clock, no sleeps)."""

from __future__ import annotations

import pytest
from conftest import FakeClock, InMemoryTransport, make_client

from argos import (
    ArgosCircuitOpenError,
    CircuitBreaker,
    CircuitBreakerConfig,
    RetryCalculator,
    RetryConfig,
    RetryStrategy,
    calculate_delay,
)


class TestRetryCalculator:
    def test_exponential(self):
        rc = RetryCalculator(
            RetryConfig(
                strategy=RetryStrategy.EXPONENTIAL, base_delay=0.1, max_delay=10, jitter=False
            )
        )
        assert [rc.calculate_delay(n) for n in (1, 2, 3, 4)] == pytest.approx([0.1, 0.2, 0.4, 0.8])

    def test_linear(self):
        rc = RetryCalculator(
            RetryConfig(strategy=RetryStrategy.LINEAR, base_delay=0.5, max_delay=10, jitter=False)
        )
        assert [rc.calculate_delay(n) for n in (1, 2, 3)] == pytest.approx([0.5, 1.0, 1.5])

    def test_none_is_constant(self):
        rc = RetryCalculator(RetryConfig(strategy=RetryStrategy.NONE, base_delay=0.5, jitter=False))
        assert rc.calculate_delay(5) == 0.5

    def test_max_delay_cap(self):
        rc = RetryCalculator(
            RetryConfig(strategy=RetryStrategy.EXPONENTIAL, base_delay=1, max_delay=3, jitter=False)
        )
        assert rc.calculate_delay(10) == 3

    def test_jitter_stays_in_half_to_full_range(self):
        rc = RetryCalculator(
            RetryConfig(
                strategy=RetryStrategy.EXPONENTIAL, base_delay=2, max_delay=100, jitter=True
            )
        )
        for _ in range(200):
            delay = rc.calculate_delay(1)
            assert 1.0 <= delay <= 2.0

    def test_function_shim(self):
        assert calculate_delay(1, jitter=False) == 0.5


class TestCircuitBreaker:
    def test_closed_below_threshold(self):
        cb = CircuitBreaker(CircuitBreakerConfig(threshold=3, timeout=60), clock=FakeClock())
        cb.record_failure()
        cb.record_failure()
        assert not cb.is_open()

    def test_opens_at_threshold(self):
        cb = CircuitBreaker(CircuitBreakerConfig(threshold=3, timeout=60), clock=FakeClock())
        for _ in range(3):
            cb.record_failure()
        assert cb.is_open()

    def test_success_resets(self):
        cb = CircuitBreaker(CircuitBreakerConfig(threshold=2, timeout=60), clock=FakeClock())
        cb.record_failure()
        cb.record_success()
        cb.record_failure()
        assert not cb.is_open()

    def test_half_open_after_timeout(self):
        clock = FakeClock()
        cb = CircuitBreaker(CircuitBreakerConfig(threshold=1, timeout=30), clock=clock)
        cb.record_failure()
        assert cb.is_open()
        clock.advance(31)
        assert not cb.is_open()
        # A fresh failure re-opens it.
        cb.record_failure()
        assert cb.is_open()


class TestBreakerIntegration:
    def test_open_breaker_short_circuits_ingest(self):
        t = InMemoryTransport()
        client = make_client(t, circuit_breaker_threshold=1)
        client._ingest._breaker.record_failure()  # type: ignore[attr-defined]
        with pytest.raises(ArgosCircuitOpenError):
            client.ingest({"user_id": "u"})
        # No request was attempted.
        assert t.sent == []

    def test_open_breaker_returns_not_blocked_for_access_checks(self):
        t = InMemoryTransport()
        client = make_client(t, circuit_breaker_threshold=1)
        client._check_access._breaker.record_failure()  # type: ignore[attr-defined]
        assert client.is_blocked("1.2.3.4") == (False, "")
        assert t.sent == []
