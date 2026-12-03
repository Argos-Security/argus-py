"""In-memory TTL cache of blocklist lookups. Time is read via the clock
port so tests can advance TTLs without sleeping."""

from collections import OrderedDict
from dataclasses import dataclass
from threading import Lock
from typing import Optional

from ...ports.outbound.clock import Clock, SystemClock

DEFAULT_MAX_ENTRIES = 10_000


@dataclass
class _Entry:
    blocked: bool
    reason: str
    expires_at: float


class BlocklistCache:
    """Process-local TTL cache with a bounded number of entries.

    Entries are evicted on read once expired. When ``max_entries`` is
    exceeded the least-recently-set entry is dropped. The cache is
    intentionally tiny (a few thousand IP/user keys) and never shared
    between processes.
    """

    def __init__(
        self,
        ttl: float,
        clock: Optional[Clock] = None,
        max_entries: int = DEFAULT_MAX_ENTRIES,
    ):
        self.ttl = ttl
        self.clock = clock or SystemClock()
        self.max_entries = max(1, max_entries)
        self._entries: OrderedDict[str, _Entry] = OrderedDict()
        self._lock = Lock()

    def get(self, key: str) -> Optional[tuple[bool, str]]:
        with self._lock:
            entry = self._entries.get(key)
            if entry is None:
                return None
            if self.clock.now() >= entry.expires_at:
                del self._entries[key]
                return None
            return entry.blocked, entry.reason

    def set(self, key: str, blocked: bool, reason: str, ttl: Optional[float] = None) -> None:
        """Store ``key`` for ``ttl`` seconds (defaults to the cache TTL)."""
        with self._lock:
            self._entries[key] = _Entry(
                blocked, reason, self.clock.now() + (self.ttl if ttl is None else ttl)
            )
            self._entries.move_to_end(key)
            while len(self._entries) > self.max_entries:
                self._entries.popitem(last=False)

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()

    def __len__(self) -> int:
        with self._lock:
            return len(self._entries)
