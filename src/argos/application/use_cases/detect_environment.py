"""Best-effort env_id detection via `GET /api/v1/me`."""

from ...ports.outbound.diagnostics import Diagnostics
from ...ports.outbound.transport   import ArgosTransport, TransportRequest

from ..services.response_interpreter import ResponseInterpreter


class DetectEnvironmentUseCase:
    def __init__(
        self,
        transport: ArgosTransport,
        set_env,
        get_env,
        diagnostics: Diagnostics,
    ):
        self._transport = transport
        self._set_env   = set_env
        self._get_env   = get_env
        self._diag      = diagnostics

    def execute(self) -> None:
        if self._get_env():
            return
        try:
            res = self._transport.send(TransportRequest(method="GET", endpoint="/api/v1/me"))
            if not res.is_success:
                return
            data = ResponseInterpreter.interpret(res)
            env_id = data.get("environment_id") if isinstance(data, dict) else None
            if env_id:
                self._set_env(env_id)
                self._diag.info(f"[Argos] Auto-detected environment_id: {env_id}")
        except Exception as e:
            self._diag.warn(f"[Argos] Could not auto-detect environment_id: {e}")
