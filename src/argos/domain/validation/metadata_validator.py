"""Validates outbound metadata before it hits `/api/v1/ingest`."""

import ipaddress
import re
from datetime import datetime
from typing import Any, Optional

from ..errors import ArgosValidationError


class ValidationError(ArgosValidationError):
    """Client-side validation failure (a specialised ArgosValidationError)."""

    def __init__(self, message: str, errors: Optional[list[dict]] = None):
        super().__init__(message)
        self.errors = errors or []


def validate_rfc3339(value: str) -> bool:
    if not value:
        return True
    # RFC 3339 requires a full date AND time; date-only strings are not valid.
    if "T" not in value and "t" not in value:
        return False
    try:
        if value.endswith("Z"):
            value = value[:-1] + "+00:00"
        datetime.fromisoformat(value)
        return True
    except (ValueError, TypeError):
        return False


def validate_ip(value: str) -> bool:
    if not value:
        return True
    try:
        ipaddress.ip_address(value)
        return True
    except ValueError:
        return False


def validate_uuid(value: str) -> bool:
    if not value:
        return True
    return bool(
        re.match(
            r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$", value
        )
    )


def validate_metadata(metadata: dict[str, Any]) -> None:
    """Raise [[ValidationError]] if metadata is invalid."""
    errors: list[dict] = []

    ext_id = metadata.get("externalID") or metadata.get("external_id")
    if not ext_id:
        errors.append({"field": "externalID", "message": "cannot be empty"})
    elif len(str(ext_id)) > 512:
        errors.append({"field": "externalID", "message": "exceeds maximum length"})

    env_id = metadata.get("env_id") or metadata.get("environment_id")
    if env_id and not validate_uuid(str(env_id)):
        errors.append({"field": "env_id", "message": "must be a valid UUID"})

    client_ip = metadata.get("client_ip") or metadata.get("ipAddress")
    if client_ip and not validate_ip(str(client_ip)):
        errors.append({"field": "client_ip", "message": "invalid IP address format"})

    ts = metadata.get("timestamp") or metadata.get("time")
    if ts and not validate_rfc3339(str(ts)):
        errors.append({"field": "timestamp", "message": "must be a valid RFC3339 datetime"})

    ua = metadata.get("userAgent") or metadata.get("user_agent")
    if ua and len(str(ua)) > 1024:
        errors.append({"field": "userAgent", "message": "exceeds maximum length"})

    sid = metadata.get("sessionID") or metadata.get("session_id")
    if sid and len(str(sid)) > 256:
        errors.append({"field": "sessionID", "message": "exceeds maximum length"})

    if errors:
        raise ValidationError("Validation failed", errors)
