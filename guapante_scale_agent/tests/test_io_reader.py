import io
import unittest

from scale_agent.io_reader import SerialLineReader


class FakeStream:
    """Envuelve BytesIO para exponer solo .read(size), como pyserial.Serial."""

    def __init__(self, data: bytes) -> None:
        self._buf = io.BytesIO(data)

    def read(self, size: int) -> bytes:
        return self._buf.read(size)


class SerialLineReaderTest(unittest.TestCase):
    def test_lee_dos_frames_crlf(self) -> None:
        stream = FakeStream(b"ST,GS,+   0.48kg\r\nUS,GS,+   3.62kg\r\n")
        reader = SerialLineReader(stream, terminator=b"\r\n")
        self.assertEqual(reader.read_frame(), b"ST,GS,+   0.48kg")
        self.assertEqual(reader.read_frame(), b"US,GS,+   3.62kg")

    def test_terminador_invertido_lfcr(self) -> None:
        stream = FakeStream(b"00.920\n\r01.000\n\r")
        reader = SerialLineReader(stream, terminator=b"\n\r")
        self.assertEqual(reader.read_frame(), b"00.920")
        self.assertEqual(reader.read_frame(), b"01.000")

    def test_eof_antes_de_terminador(self) -> None:
        stream = FakeStream(b"ST,GS,+   0.48kg")  # sin terminador
        reader = SerialLineReader(stream, terminator=b"\r\n")
        with self.assertRaises(EOFError):
            reader.read_frame()

    def test_terminador_vacio_rechazado(self) -> None:
        with self.assertRaises(ValueError):
            SerialLineReader(FakeStream(b""), terminator=b"")


if __name__ == "__main__":
    unittest.main()
