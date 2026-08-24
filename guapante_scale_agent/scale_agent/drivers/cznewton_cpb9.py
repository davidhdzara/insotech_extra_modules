"""Driver del protocolo confirmado de B01 — CZNEWTON/MAVIN CPB9.

Frame real capturado y documentado (Plan-de-Trabajo.md, bitácora B01):
    ST,GS,+   0.48kg\\r\\n   (estable)
    US,GS,+   3.62kg\\r\\n   (inestable, peso cambiando)

Terminador: CR-LF (`\\r\\n`). Transmite continuo, sin comando.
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

_FRAME_RE = re.compile(r"^(ST|US),GS,([+-])\s*(\d+\.\d+)kg$")

_STATE_MAP = {
    "ST": WeightStability.STABLE,
    "US": WeightStability.UNSTABLE,
}


class CznewtonCpb9Driver(ScaleDriver):
    protocol_id = "cznewton_cpb9_v1"
    TERMINATOR = b"\r\n"

    def __init__(self, scale_id: str) -> None:
        self._scale_id = scale_id
        self._serial = None
        self._reader: SerialLineReader | None = None
        self._status = ScaleConnectionState.DISCONNECTED
        self._last_stability = WeightStability.UNKNOWN

    @staticmethod
    def parse_frame(frame: bytes, scale_id: str, timestamp: datetime) -> ScaleReading:
        text = frame.decode("ascii")
        match = _FRAME_RE.match(text)
        if not match:
            raise ValueError(f"frame CPB9 no reconocido: {frame!r}")
        state_code, sign, value_str = match.groups()
        weight = float(value_str)
        if sign == "-":
            weight = -weight
        return ScaleReading(
            scale_id=scale_id,
            weight=weight,
            unit="kg",
            stable=_STATE_MAP[state_code],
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
        reading = self.parse_frame(frame, self._scale_id, datetime.now())
        self._last_stability = reading.stable
        return reading

    def get_status(self) -> ScaleConnectionState:
        return self._status

    def is_stable(self) -> WeightStability:
        return self._last_stability
