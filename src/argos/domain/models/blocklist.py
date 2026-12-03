"""Blocklist-related models."""

from dataclasses import dataclass
from typing import Optional


@dataclass
class BlocklistEntry:
    """An entry in the Argos IP/user blocklist."""

    id: str
    type: str
    value: str
    reason: str = ""
    blocked_at: str = ""
    expires_at: Optional[str] = None
    environment_id: str = ""

    @property
    def is_ip(self) -> bool:
        return self.type == "ip"

    @property
    def is_user(self) -> bool:
        return self.type == "user"

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "type": self.type,
            "value": self.value,
            "reason": self.reason,
            "blocked_at": self.blocked_at,
            "expires_at": self.expires_at,
            "environment_id": self.environment_id,
        }


@dataclass
class BlockStatus:
    """Aggregate of IP + user blocklist lookups."""

    ip_blocked: bool = False
    ip_reason: str = ""
    user_blocked: bool = False
    user_reason: str = ""
    blocked: bool = False
    block_reason: str = ""

    def to_dict(self) -> dict:
        return {
            "ip_blocked": self.ip_blocked,
            "ip_reason": self.ip_reason,
            "user_blocked": self.user_blocked,
            "user_reason": self.user_reason,
            "blocked": self.blocked,
            "block_reason": self.block_reason,
        }
