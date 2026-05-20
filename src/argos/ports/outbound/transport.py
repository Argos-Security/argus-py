"""Outbound transport port: how the application layer talks to the
Argos gateway. Default adapter is the urllib-based `UrllibArgosTransport`."""

from dataclasses import dataclass, field
from typing import Optional, Protocol


@dataclass
class TransportRequest:
    method:        str
    endpoint:      str
    body:          Optional[dict] = None
    query:         Optional[dict[str, str]] = None
    extra_headers: dict[str, str] = field(default_factory=dict)


@dataclass
class TransportResponse:
    status:           int
    body:             str
    retry_after_secs: Optional[float] = None

    @property
    def is_success(self) -> bool:
        return 200 <= self.status < 300


class ArgosTransport(Protocol):
    def send(self, request: TransportRequest) -> TransportResponse: ...
