"""Translates raw [[TransportResponse]] into typed results or maps to
the right [[ArgosError]] subtype."""

import json
from typing import Any

from ...domain.errors import (
    ArgosAPIError,
    ArgosAuthenticationError,
    ArgosError,
    ArgosRateLimitError,
)
from ...ports.outbound.transport import TransportResponse


class ResponseInterpreter:
    @staticmethod
    def interpret_ingest(res: TransportResponse) -> dict:
        """403 on /ingest is the ML BLOCK verdict — surface its body so
        the caller can normalize it as an Event."""
        if res.is_success or res.status == 403:
            return _parse(res.body)
        raise _map_error(res)

    @staticmethod
    def interpret(res: TransportResponse) -> Any:
        if res.is_success:
            return _parse(res.body)
        raise _map_error(res)


def _parse(body: str) -> Any:
    if not body:
        return {}
    try:
        return json.loads(body)
    except (json.JSONDecodeError, TypeError):
        return {}


def _map_error(res: TransportResponse) -> ArgosError:
    if res.status == 401:
        return ArgosAuthenticationError("Invalid API key", 401, res.body)
    if res.status == 429:
        return ArgosRateLimitError(
            "Rate limit exceeded",
            429,
            res.body,
            res.retry_after_secs if res.retry_after_secs is not None else 60.0,
        )
    if res.status >= 500:
        return ArgosAPIError(f"Server error: {res.status}", res.status, res.body)
    return ArgosAPIError(f"API error: {res.status}", res.status, res.body)
