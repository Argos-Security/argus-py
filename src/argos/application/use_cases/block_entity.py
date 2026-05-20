"""Add / remove / list blocklist entries."""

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
    def __init__(self, transport: ArgosTransport):
        self._transport = transport

    def block_ip(self, ip: str, environment_id: str, reason: str = "") -> BlocklistEntry:
        body = {"type": "ip", "value": ip, "environment_id": environment_id}
        if reason:
            body["reason"] = reason
        res  = self._transport.send(TransportRequest(method="POST", endpoint="/api/v1/admin/blocklist", body=body))
        data = ResponseInterpreter.interpret(res)
        return _to_entry(data if isinstance(data, dict) else {})

    def block_user(self, user_id: str, environment_id: str, reason: str = "") -> BlocklistEntry:
        body = {"type": "user", "value": user_id, "environment_id": environment_id}
        if reason:
            body["reason"] = reason
        res  = self._transport.send(TransportRequest(method="POST", endpoint="/api/v1/admin/blocklist", body=body))
        data = ResponseInterpreter.interpret(res)
        return _to_entry(data if isinstance(data, dict) else {})

    def unblock(self, entry_id: str) -> None:
        self._transport.send(TransportRequest(method="DELETE", endpoint=f"/api/v1/admin/blocklist/{entry_id}"))

    def list(self) -> list[BlocklistEntry]:
        res  = self._transport.send(TransportRequest(method="GET", endpoint="/api/v1/admin/blocklist"))
        data = ResponseInterpreter.interpret(res)
        if isinstance(data, list):
            return [_to_entry(d) for d in data if isinstance(d, dict)]
        return []
