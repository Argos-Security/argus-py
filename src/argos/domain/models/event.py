"""Event model."""

from dataclasses import dataclass
from typing import Any, Optional


@dataclass
class Event:
    """An event sent to / returned by the Argos gateway."""

    id: Optional[str] = None
    session_id: Optional[str] = None
    environment_id: Optional[str] = None
    time: Optional[str] = None
    payload: Optional[dict[str, Any]] = None
    session: Optional[dict] = None
    environment: Optional[dict] = None
    decision: Optional[dict] = None
    investigations: Optional[list] = None
    anomaly_score: Optional[float] = None
    signal: Optional[str] = None

    @property
    def event_id(self) -> Optional[str]:
        return self.id

    @property
    def verdict(self) -> str:
        return self.signal or "unknown"

    @property
    def event_type(self) -> str:
        if self.payload and isinstance(self.payload, dict):
            return self.payload.get("event_type", "unknown")
        return "unknown"

    def __repr__(self) -> str:
        return f"Event(id={self.id}, type={self.event_type}, signal={self.signal})"

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "session_id": self.session_id,
            "environment_id": self.environment_id,
            "time": self.time,
            "payload": self.payload,
            "signal": self.signal,
            "anomaly_score": self.anomaly_score,
        }


def normalize_event_response(data: dict) -> Event:
    """Parse a raw API response into an [[Event]] with all field aliases mapped."""
    if not isinstance(data, dict):
        return Event()

    id_val = data.get("id") or data.get("event_id") or data.get("eventID")
    signal_val = data.get("signal") or data.get("verdict") or data.get("Verdict")
    if isinstance(signal_val, str):
        signal_val = signal_val.upper()

    decision = data.get("decision")
    if decision is None and data.get("reason") is not None:
        decision = {"reason": data.get("reason")}

    return Event(
        id=id_val,
        session_id=data.get("session_id") or data.get("sessionID"),
        environment_id=data.get("environment_id")
        or data.get("environmentID")
        or data.get("env_id"),
        time=data.get("time") or data.get("created_at") or data.get("Time"),
        payload=data.get("payload") or data.get("Payload"),
        decision=decision,
        anomaly_score=data.get("anomaly_score") or data.get("anomalyScore"),
        signal=signal_val,
    )
