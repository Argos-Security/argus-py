"""Pure transformation: fills env_id, client_ip, externalID, userAgent
from the payload + a default environment_id."""

from typing import Any, Optional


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
