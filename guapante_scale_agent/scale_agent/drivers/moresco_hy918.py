"""Driver del protocolo confirmado de B02 — Moresco/Mavin HY918.

Frame real capturado y documentado (Plan-de-Trabajo.md, bitácora B02):
    00.920\\n\\r

Terminador: LF-CR (`\\n\\r`, orden invertido respecto a la CPB9 — confirmado, no es error de
transcripción). Sin campo de estado, sin signo, sin unidad explícita en el protocolo.

Unidad ("kg"): no viene en el frame — se fija porque David confirmó que la pantalla mostraba
0.920 kg en el momento de esta captura (coincide exacto). No es una unidad leída del protocolo.

Pendiente sin resolver, documentado y no inventado: cómo representa esta báscula un peso negativo
no está probado con hardware. Si aparece un frame que no calza el formato `DD.DDD` confirmado,
`parse_frame` levanta `ValueError` en vez de asumir un signo.
"""

from __future__ import annotations

import re
from datetime import datetime

from scale_agent.io_reader import SerialLineReader
from scale_agent.models import (
    ScaleConnectionState,
    ScaleReading,
    SerialPortConfig,
    WeightStability,
)
from scale_agent.drivers.base import ScaleDriver

_FRAME_RE = re.compile(r"^(\d{2}\.\d{3})$")


class MorescoHy918Driver(ScaleDriver):
    protocol_id = "moresco_hy918_v1"
    TERMINATOR = b"\n\r"

    def __init__(self, scale_id: str) -> None:
        self._scale_id = scale_id
        self._serial = None
        self._reader: SerialLineReader | None = None
        self._status = ScaleConnectionState.DISCONNECTED

    @staticmethod
    def parse_frame(frame: bytes, scale_id: str, timestamp: datetime) -> ScaleReading:
        text = frame.decode("ascii")
        match = _FRAME_RE.match(text)
        if not match:
            raise ValueError(f"frame HY918 no reconocido: {frame!r}")
        weight = float(match.group(1))
        return ScaleReading(
            scale_id=scale_id,
            weight=weight,
            unit="kg",
            stable=WeightStability.UNKNOWN,  # protocolo no reporta estabilidad
            timestamp=timestamp,
            raw=frame,
        )

    def connect(self, port_config: SerialPortConfig) -> None:
        self._status = ScaleConnectionState.CONNECTING
        import serial  # importado solo al conectar a hardware real

        try:
            self._serial = serial.Serial(
                port=port_config.port,
                baudrate=port_config.baudrate,
                bytesize=port_config.bytesize,
                parity=port_config.parity,
                stopbits=port_config.stopbits,
                timeout=port_config.timeout,
            )
        except Exception:
            # sin esto el estado queda atascado en CONNECTING para siempre y el
            # Scale Engine (Fase 5) nunca reintenta — ver sección 26 (reconexión)
            self._status = ScaleConnectionState.ERROR
            raise
        self._reader = SerialLineReader(self._serial, terminator=self.TERMINATOR)
        self._status = ScaleConnectionState.CONNECTED

    def disconnect(self) -> None:
        if self._serial is not None:
            self._serial.close()
        self._serial = None
        self._reader = None
        self._status = ScaleConnectionState.DISCONNECTED

    def read_weight(self) -> ScaleReading:
        if self._reader is None:
            raise RuntimeError("driver no conectado — llama connect() primero")
        try:
            frame = self._reader.read_frame()
        except EOFError:
            self._status = ScaleConnectionState.ERROR
            raise
        return self.parse_frame(frame, self._scale_id, datetime.now())

    def get_status(self) -> ScaleConnectionState:
        return self._status

    def is_stable(self) -> WeightStability:
        return WeightStability.UNKNOWN
