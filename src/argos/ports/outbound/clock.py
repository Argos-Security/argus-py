"""Time port. Lets tests advance 'now' without sleeping."""

import time
from typing import Protocol


class Clock(Protocol):
    def now(self) -> float: ...


class SystemClock:
    """Default — wraps `time.time()`."""

    def now(self) -> float:
        return time.time()
