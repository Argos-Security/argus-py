"""Pure retry-delay calculation."""

import random
from dataclasses import dataclass

from ..configuration import RetryStrategy


@dataclass
class RetryConfig:
    strategy:   RetryStrategy = RetryStrategy.EXPONENTIAL
    base_delay: float = 0.5
    max_delay:  float = 30.0
    jitter:     bool  = True
    max_retries: int  = 3


class RetryCalculator:
    """Compute the delay before retry attempt N. Pure — no I/O, no sleeping."""

    def __init__(self, config: RetryConfig):
        self.config = config

    def calculate_delay(self, attempt: int) -> float:
        if self.config.strategy == RetryStrategy.LINEAR:
            delay = self.config.base_delay * attempt
        elif self.config.strategy == RetryStrategy.EXPONENTIAL:
            delay = self.config.base_delay * (2 ** (attempt - 1))
        else:
            delay = self.config.base_delay
        delay = min(delay, self.config.max_delay)
        if self.config.jitter:
            delay = delay * (0.5 + random.random() * 0.5)
        return delay


def calculate_delay(
    attempt: int,
    strategy: RetryStrategy = RetryStrategy.EXPONENTIAL,
    base_delay: float = 0.5,
    max_delay:  float = 30.0,
    jitter:     bool  = True,
) -> float:
    return RetryCalculator(
        RetryConfig(strategy=strategy, base_delay=base_delay, max_delay=max_delay, jitter=jitter),
    ).calculate_delay(attempt)
