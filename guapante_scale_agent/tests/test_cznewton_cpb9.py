import unittest
from datetime import datetime

from scale_agent.drivers.cznewton_cpb9 import CznewtonCpb9Driver
from scale_agent.models import WeightStability

_TS = datetime(2026, 8, 24, 12, 0, 0)

# Bytes RAW reales capturados y documentados en Plan-de-Trabajo.md, bitácora B01.
# Hex: 53 54 2c 47 53 2c 2b 20 20 20 30 2e 34 38 6b 67 (sin \r\n, el reader ya lo quita)
_FRAME_STABLE = b"ST,GS,+   0.48kg"
_FRAME_UNSTABLE = b"US,GS,+   3.62kg"


class CznewtonCpb9ParseTest(unittest.TestCase):
    def test_frame_estable_real(self) -> None:
        reading = CznewtonCpb9Driver.parse_frame(_FRAME_STABLE, "B01", _TS)
        self.assertEqual(reading.scale_id, "B01")
        self.assertAlmostEqual(reading.weight, 0.48)
        self.assertEqual(reading.unit, "kg")
        self.assertEqual(reading.stable, WeightStability.STABLE)
        self.assertEqual(reading.raw, _FRAME_STABLE)

    def test_frame_inestable_real(self) -> None:
        reading = CznewtonCpb9Driver.parse_frame(_FRAME_UNSTABLE, "B01", _TS)
        self.assertAlmostEqual(reading.weight, 3.62)
        self.assertEqual(reading.stable, WeightStability.UNSTABLE)

    def test_signo_negativo(self) -> None:
        reading = CznewtonCpb9Driver.parse_frame(b"ST,GS,-   1.00kg", "B01", _TS)
        self.assertAlmostEqual(reading.weight, -1.00)

    def test_frame_no_reconocido_falla_explicito(self) -> None:
        with self.assertRaises(ValueError):
            CznewtonCpb9Driver.parse_frame(b"basura", "B01", _TS)


if __name__ == "__main__":
    unittest.main()
