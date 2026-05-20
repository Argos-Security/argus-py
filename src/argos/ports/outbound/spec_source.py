"""Outbound port: where the SDK obtains the OpenAPI document."""

from typing import Optional, Protocol


class SpecSource(Protocol):
    def fetch(self) -> Optional[str]: ...
