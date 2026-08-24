import unittest
from datetime import datetime

from scale_agent.drivers.moresco_hy918 import MorescoHy918Driver
from scale_agent.models import WeightStability

_TS = datetime(2026, 8, 24, 12, 0, 0)

# Bytes RAW reales capturados y documentados en Plan-de-Trabajo.md, bitácora B02.
# Hex: 30 30 2e 39 32 30 (sin \n\r, el reader ya lo quita) — coincide con 0.920 kg en pantalla.
_FRAME_REAL = b"00.920"


class MorescoHy918ParseTest(unittest.TestCase):
    def test_frame_real(self) -> None:
        reading = MorescoHy918Driver.parse_frame(_FRAME_REAL, "B02", _TS)
        self.assertEqual(reading.scale_id, "B02")
        self.assertAlmostEqual(reading.weight, 0.920)
        self.assertEqual(reading.unit, "kg")
        self.assertEqual(reading.raw, _FRAME_REAL)

    def test_sin_indicador_de_estabilidad_es_unknown_no_inventado(self) -> None:
        reading = MorescoHy918Driver.parse_frame(_FRAME_REAL, "B02", _TS)
        self.assertEqual(reading.stable, WeightStability.UNKNOWN)

    def test_frame_no_reconocido_falla_explicito(self) -> None:
        # incluye el caso de un eventual signo negativo no confirmado con hardware real
        with self.assertRaises(ValueError):
            MorescoHy918Driver.parse_frame(b"-0.920", "B02", _TS)
        with self.assertRaises(ValueError):
            MorescoHy918Driver.parse_frame(b"basura", "B02", _TS)


if __name__ == "__main__":
    unittest.main()
