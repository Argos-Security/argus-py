from ...ports.outbound.transport import ArgosTransport, TransportRequest

from ..services.response_interpreter import ResponseInterpreter


class HealthCheckUseCase:
    def __init__(self, transport: ArgosTransport):
        self._transport = transport

    def execute(self) -> dict:
        try:
            res = self._transport.send(TransportRequest(method="GET", endpoint="/health"))
            if not res.is_success:
                return {}
            return ResponseInterpreter.interpret(res)
        except Exception:
            return {}
