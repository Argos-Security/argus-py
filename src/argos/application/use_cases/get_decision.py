from ...domain.models import Decision
from ...ports.outbound.transport import ArgosTransport, TransportRequest
from ..services.response_interpreter import ResponseInterpreter


class GetDecisionUseCase:
    def __init__(self, transport: ArgosTransport):
        self._transport = transport

    def execute(self, event_id: str) -> Decision:
        res = self._transport.send(
            TransportRequest(method="GET", endpoint=f"/api/v1/events/{event_id}/decision")
        )
        data = ResponseInterpreter.interpret(res)
        return Decision(verdict=data.get("verdict", "pending"), reason=data.get("reason", ""))
