"""SDK configuration. Pure data — no I/O, no side effects."""

from dataclasses import dataclass
from enum import Enum
from typing import Optional


class RetryStrategy(str, Enum):
    """Retry strategy for failed requests."""

    NONE = "none"
    EXPONENTIAL = "exponential"
    LINEAR = "linear"


@dataclass
class ArgosConfig:
    """Configuration for the Argos client."""

    api_key: str
    base_url: str = "https://api.argossecops.com"
    timeout: float = 30.0
    max_retries: int = 3
    retry_strategy: RetryStrategy = RetryStrategy.EXPONENTIAL
    retry_base_delay: float = 0.5
    retry_max_delay: float = 30.0
    retry_jitter: bool = True
    circuit_breaker_threshold: int = 5
    circuit_breaker_timeout: float = 60.0
    max_connections: int = 100
    queue_size: int = 1000
    sync_mode: bool = False
    auto_block_on_block: bool = False
    auto_block_ttl: float = 3600.0
    trusted_proxies: Optional[list[str]] = None
    environment_id: Optional[str] = None
    flush_interval: float = 1.0
    batch_size: int = 50
    blocklist_cache_ttl: float = 60.0
    blocklist_cache_max_entries: int = 10_000
    spec_cache_ttl: float = 3600.0
    # Eagerly fetch the OpenAPI spec / detect the environment at construction
    # time, on a background thread. Disable for offline or deterministic use.
    auto_bootstrap: bool = True
