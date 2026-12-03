"""Diagnostics port. Host apps may swap in any logger
(`structlog`, `loguru`, …) without touching SDK code."""

import logging
from typing import Protocol


class Diagnostics(Protocol):
    def info(self, message: str) -> None: ...
    def warn(self, message: str) -> None: ...
    def error(self, message: str) -> None: ...


class LoggingDiagnostics:
    """Default — forwards to the stdlib `logging` module."""

    def __init__(self, name: str = "argos") -> None:
        self._log = logging.getLogger(name)

    def info(self, m: str) -> None:
        self._log.info(m)

    def warn(self, m: str) -> None:
        self._log.warning(m)

    def error(self, m: str) -> None:
        self._log.error(m)


class NullDiagnostics:
    def info(self, _: str) -> None:
        pass

    def warn(self, _: str) -> None:
        pass

    def error(self, _: str) -> None:
        pass
