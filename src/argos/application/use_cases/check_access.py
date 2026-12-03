"""Decides whether an IP / user is currently blocked."""

from typing import Optional

from ...domain.caching import BlocklistCache
from ...domain.models import BlockStatus
from ...domain.resilience import CircuitBreaker
from ...ports.outbound.transport import ArgosTransport, TransportRequest
from ..services.response_interpreter import ResponseInterpreter


class CheckAccessUseCase:
    def __init__(self, transport: ArgosTransport, cache: BlocklistCache, breaker: CircuitBreaker):
        self._transport = transport
        self._cache = cache
        self._breaker = breaker

    def is_ip_blocked(self, ip: str) -> tuple[bool, str]:
        return self._query(f"ip:{ip}", "/api/v1/admin/blocklist/ip/check", {"ip": ip})

    def is_user_blocked(self, user_id: str) -> tuple[bool, str]:
        return self._query(
            f"user:{user_id}", "/api/v1/admin/blocklist/user/check", {"user_id": user_id}
        )

    def check_access(self, ip: Optional[str] = None, user_id: Optional[str] = None) -> BlockStatus:
        status = BlockStatus()
        if ip:
            blocked, reason = self.is_ip_blocked(ip)
            if blocked:
                status.ip_blocked = True
                status.ip_reason = reason
                status.blocked = True
                status.block_reason = reason
        if user_id:
            blocked, reason = self.is_user_blocked(user_id)
            if blocked:
                status.user_blocked = True
                status.user_reason = reason
                status.blocked = True
                if not status.block_reason:
                    status.block_reason = reason
                else:
                    status.block_reason = f"{status.block_reason}; {reason}"
        return status

    def _query(self, cache_key: str, endpoint: str, params: dict) -> tuple[bool, str]:
        cached = self._cache.get(cache_key)
        if cached is not None:
            return cached
        if self._breaker.is_open():
            return (False, "")
        try:
            res = self._transport.send(
                TransportRequest(method="GET", endpoint=endpoint, query=params)
            )
            data = ResponseInterpreter.interpret(res)
            blocked = bool(data.get("blocked", False))
            reason = str(data.get("reason", ""))
            self._cache.set(cache_key, blocked, reason)
            return (blocked, reason)
        except Exception:
            return (False, "")
