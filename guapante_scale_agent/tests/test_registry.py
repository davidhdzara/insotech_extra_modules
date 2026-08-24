import unittest

from scale_agent.drivers.cznewton_cpb9 import CznewtonCpb9Driver
from scale_agent.drivers.moresco_hy918 import MorescoHy918Driver
from scale_agent.drivers.registry import build_driver


class BuildDriverTest(unittest.TestCase):
    def test_construye_driver_cpb9(self) -> None:
        driver = build_driver("cznewton_cpb9_v1", "B01")
        self.assertIsInstance(driver, CznewtonCpb9Driver)

    def test_construye_driver_hy918(self) -> None:
        driver = build_driver("moresco_hy918_v1", "B02")
        self.assertIsInstance(driver, MorescoHy918Driver)

    def test_protocol_id_desconocido_falla_explicito(self) -> None:
        with self.assertRaises(ValueError):
            build_driver("protocolo_inventado_v1", "B99")


if __name__ == "__main__":
    unittest.main()
