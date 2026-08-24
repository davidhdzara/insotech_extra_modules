import tempfile
import unittest
from pathlib import Path

from scale_agent.config import load_config

_VALID_TOML = """
[general]
debug = true

[[scales]]
scale_id = "B01"
protocol_id = "cznewton_cpb9_v1"
port = "/dev/ttyUSB0"

[[scales]]
scale_id = "B02"
protocol_id = "moresco_hy918_v1"
port = "/dev/ttyUSB1"
baudrate = 9600
"""

_SIN_BASCULAS_TOML = """
[general]
debug = false
"""

_DUPLICADO_TOML = """
[[scales]]
scale_id = "B01"
protocol_id = "cznewton_cpb9_v1"
port = "/dev/ttyUSB0"

[[scales]]
scale_id = "B01"
protocol_id = "moresco_hy918_v1"
port = "/dev/ttyUSB1"
"""


class LoadConfigTest(unittest.TestCase):
    def _write(self, content: str) -> Path:
        tmp = tempfile.NamedTemporaryFile(suffix=".toml", delete=False, mode="w")
        tmp.write(content)
        tmp.close()
        return Path(tmp.name)

    def test_config_valida_dos_basculas(self) -> None:
        path = self._write(_VALID_TOML)
        config = load_config(path)
        self.assertTrue(config.debug)
        self.assertEqual(len(config.scales), 2)
        b01 = next(s for s in config.scales if s.scale_id == "B01")
        self.assertEqual(b01.protocol_id, "cznewton_cpb9_v1")
        self.assertEqual(b01.port_config.port, "/dev/ttyUSB0")
        self.assertEqual(b01.port_config.baudrate, 9600)  # default

    def test_config_sin_basculas_falla(self) -> None:
        path = self._write(_SIN_BASCULAS_TOML)
        with self.assertRaises(ValueError):
            load_config(path)

    def test_scale_id_duplicado_falla(self) -> None:
        path = self._write(_DUPLICADO_TOML)
        with self.assertRaises(ValueError):
            load_config(path)


if __name__ == "__main__":
    unittest.main()
