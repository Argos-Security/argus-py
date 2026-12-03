"""Payload normalization.

Two responsibilities:

* :func:`normalize_metadata` fills ``env_id`` / ``client_ip`` /
  ``externalID`` / ``userAgent`` from the payload and configuration.
* :func:`normalize_event_payload` converts either the ergonomic flat event
  (``{"event_type": "login", ...}``) or an already-v2 event into the shape
  required by the ingestion parser (``event.type/method/path`` and
  ``actor.ip``), raising :class:`ValidationError` when a required field
  cannot be defaulted safely.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional

from ..validation.metadata_validator import ValidationError

SCHEMA_VERSION = 2

#: Keys of the flat convenience shape that map into ``payload.data``.
_DATA_KEYS = ("query", "headers", "body", "body_encoding")


def normalize_metadata(
    payload: dict[str, Any],
    metadata: Optional[dict[str, Any]] = None,
    environment_id: Optional[str] = None,
) -> dict[str, str]:
    m = dict(metadata or {})

    if not m.get("env_id") and environment_id:
        m["env_id"] = environment_id

    if not m.get("client_ip"):
        if m.get("ipAddress"):
            m["client_ip"] = m["ipAddress"]
        elif isinstance(payload.get("actor"), dict) and payload["actor"].get("ip"):
            m["client_ip"] = payload["actor"]["ip"]
        elif payload.get("ip_address"):
            m["client_ip"] = payload["ip_address"]
        elif payload.get("client_ip"):
            m["client_ip"] = payload["client_ip"]

    if not m.get("externalID") and not m.get("external_id"):
        user_id = payload.get("user_id")
        if not user_id and isinstance(payload.get("actor"), dict):
            user_id = payload["actor"].get("user_id")
        m["externalID"] = user_id or "anonymous"

    if not m.get("userAgent"):
        if m.get("user_agent"):
            m["userAgent"] = m["user_agent"]
        elif isinstance(payload.get("actor"), dict) and payload["actor"].get("ua"):
            m["userAgent"] = payload["actor"]["ua"]

    return m


def _now_rfc3339() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _error(field: str, message: str) -> ValidationError:
    return ValidationError(f"{field} {message}", [{"field": field, "message": message}])


def normalize_event_payload(
    payload: Any,
    default_client_ip: Optional[str] = None,
) -> dict[str, Any]:
    """Return a v2 payload without mutating the caller's object.

    ``default_client_ip`` usually comes from normalized metadata
    (``client_ip``) and is used when a flat event has no IP of its own.
    """
    if not isinstance(payload, dict):
        raise _error("payload", "must be an object")

    raw = payload
    event_obj = raw.get("event")
    if isinstance(event_obj, dict):
        event = dict(event_obj)
        actor = dict(raw.get("actor") or {})
        data = dict(raw.get("data") or {})
        performance = raw.get("performance")
    else:
        # Flat shape: {"event_type": "login", "user_id": "...", "status": "..."}
        event_type = raw.get("event_type") or raw.get("type")
        if not event_type and isinstance(event_obj, str):
            event_type = event_obj
        event = {
            "type": event_type,
            "method": raw.get("method") or "POST",
            "path": raw.get("path") or "/",
        }
        actor = {
            "ip": raw.get("ip_address") or raw.get("client_ip") or raw.get("ip") or "",
            "user_id": raw.get("user_id") or "anonymous",
            "ua": raw.get("user_agent") or "",
        }
        data = dict(raw.get("data") or {}) if isinstance(raw.get("data"), dict) else {}
        for key in _DATA_KEYS:
            if key in raw and key not in data:
                data[key] = raw[key]
        performance = raw.get("performance")

    if not event.get("type"):
        raise _error("event.type", "is required (set event_type or event.type)")

    event["method"] = event.get("method") or "POST"
    event["path"] = event.get("path") or "/"
    event.setdefault("timestamp", _now_rfc3339())

    actor["ip"] = actor.get("ip") or default_client_ip or ""
    if not actor["ip"]:
        raise _error("actor.ip", "is required (set client_ip, ip_address, or actor.ip)")
    actor.setdefault("user_id", "anonymous")
    actor.setdefault("ua", "")

    out: dict[str, Any] = {
        "schema_version": raw.get("schema_version", SCHEMA_VERSION),
        "event": event,
        "actor": actor,
        "data": data,
    }
    if performance is not None:
        out["performance"] = performance
    return out
