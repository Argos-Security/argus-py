"""Add / remove / list blocklist entries.

When a cache is supplied the local block cache is updated as a side
effect so ``is_blocked`` reflects a block/unblock immediately instead of
waiting for the TTL to expire.
"""

from typing import Optional

from ...domain.caching import BlocklistCache
from ...domain.models import BlocklistEntry
from ...ports.outbound.transport import ArgosTransport, TransportRequest
from ..services.response_interpreter import ResponseInterpreter


def _to_entry(data: dict) -> BlocklistEntry:
    return BlocklistEntry(
        id=data.get("id", ""),
        type=data.get("type", ""),
        value=data.get("value", ""),
        reason=data.get("reason", ""),
        blocked_at=data.get("blocked_at", ""),
        expires_at=data.get("expires_at"),
        environment_id=data.get("environment_id", ""),
    )


class BlockEntityUseCase:
    def __init__(self, transport: ArgosTransport, cache: Optional[BlocklistCache] = None):
        self._transport = transport
        self._cache = cache

    def block_ip(
        self, ip: str, environment_id: str, reason: str = "", ttl: Optional[float] = None
    ) -> BlocklistEntry:
        entry = self._block("ip", ip, environment_id, reason)
        if self._cache is not None:
            self._cache.set(f"ip:{ip}", True, reason or "blocked", ttl=ttl)
        return entry

    def block_user(
        self, user_id: str, environment_id: str, reason: str = "", ttl: Optional[float] = None
    ) -> BlocklistEntry:
        entry = self._block("user", user_id, environment_id, reason)
        if self._cache is not None:
            self._cache.set(f"user:{user_id}", True, reason or "blocked", ttl=ttl)
        return entry

    def unblock(self, entry_id: str) -> None:
        self._transport.send(
            TransportRequest(method="DELETE", endpoint=f"/api/v1/admin/blocklist/{entry_id}")
        )
        # The entry id does not tell us which IP/user it belonged to, so drop
        # the whole local cache. It refills on the next lookup.
        if self._cache is not None:
            self._cache.clear()

    def list(self) -> list[BlocklistEntry]:
        res = self._transport.send(
            TransportRequest(method="GET", endpoint="/api/v1/admin/blocklist")
        )
        data = ResponseInterpreter.interpret(res)
        if isinstance(data, list):
            return [_to_entry(d) for d in data if isinstance(d, dict)]
        return []

    def _block(self, kind: str, value: str, environment_id: str, reason: str) -> BlocklistEntry:
        body = {"type": kind, "value": value, "environment_id": environment_id}
        if reason:
            body["reason"] = reason
        res = self._transport.send(
            TransportRequest(method="POST", endpoint="/api/v1/admin/blocklist", body=body)
        )
        data = ResponseInterpreter.interpret(res)
        return _to_entry(data if isinstance(data, dict) else {})
