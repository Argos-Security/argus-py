"""In-memory TTL cache of blocklist lookups. Time is read via the clock
port so tests can advance TTLs without sleeping."""

from dataclasses import dataclass, field
from threading import Lock
from typing import Optional

from ...ports.outbound.clock import Clock, SystemClock


@dataclass
class _Entry:
    blocked:   bool
    reason:    str
    expires_at: float


class BlocklistCache:
    """Process-local cache."""

    def __init__(self, ttl: float, clock: Optional[Clock] = None):
        self.ttl   = ttl
        self.clock = clock or SystemClock()
        self._entries: dict[str, _Entry] = {}
        self._lock = Lock()

    def get(self, key: str) -> Optional[tuple[bool, str]]:
        with self._lock:
            entry = self._entries.get(key)
            if entry is None:
                return None
            if self.clock.now() > entry.expires_at:
                del self._entries[key]
                return None
            return entry.blocked, entry.reason

    def set(self, key: str, blocked: bool, reason: str) -> None:
        with self._lock:
            self._entries[key] = _Entry(blocked, reason, self.clock.now() + self.ttl)

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()
