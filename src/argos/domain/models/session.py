"""Session and Investigation models."""

from dataclasses import dataclass
from typing import Optional


@dataclass
class Session:
    """A user session returned by Argos."""

    id: str
    identity_id: str
    environment_id: str
    started_at: str
    ended_at: Optional[str] = None
    user_agent: Optional[str] = None
    ip_address: Optional[str] = None


@dataclass
class Investigation:
    """An investigation created by Argos in response to an event."""

    id: str
    event_id: str
    status: str
    created_at: str
    findings: Optional[dict] = None
