"""Framing de bajo nivel, compartido entre drivers.

Decisión de factorización interna (no de arquitectura de negocio): B01 y B02 comparten transporte
físico (serial, lectura continua sin comando) pero difieren 100% en terminador y formato. Este
lector solo conoce bytes y un terminador configurable — no conoce protocolo de báscula alguno, así
que seguir usando 2 drivers (uno por protocolo, sección 8 del contexto) no se ve comprometido.
"""

from __future__ import annotations

from typing import Protocol


class ByteStream(Protocol):
    def read(self, size: int) -> bytes: ...


class SerialLineReader:
    def __init__(self, stream: ByteStream, terminator: bytes) -> None:
        if not terminator:
            raise ValueError("terminator no puede estar vacío")
        self._stream = stream
        self._terminator = terminator
        self._buffer = bytearray()

    def read_frame(self) -> bytes:
        """Bloquea hasta completar un frame delimitado por `terminator` y lo devuelve sin él."""
        while self._terminator not in self._buffer:
            chunk = self._stream.read(1)
            if not chunk:
                raise EOFError("stream cerrado antes de encontrar el terminador")
            self._buffer.extend(chunk)
        idx = self._buffer.index(self._terminator)
        frame = bytes(self._buffer[:idx])
        del self._buffer[: idx + len(self._terminator)]
        return frame
