import unittest

from scale_agent.config import AgentConfig, ScaleConfig
from scale_agent.drivers.cznewton_cpb9 import CznewtonCpb9Driver
from scale_agent.main import build_engine
from scale_agent.models import SerialPortConfig


class BuildEngineTest(unittest.TestCase):
    def test_arma_engine_con_las_basculas_de_la_config(self) -> None:
        config = AgentConfig(
            debug=False,
            scales=[
                ScaleConfig(
                    scale_id="B01",
                    protocol_id="cznewton_cpb9_v1",
                    port_config=SerialPortConfig(port="/dev/ttyUSB0"),
                ),
                ScaleConfig(
                    scale_id="B02",
                    protocol_id="moresco_hy918_v1",
                    port_config=SerialPortConfig(port="/dev/ttyUSB1"),
                ),
            ],
        )
        engine = build_engine(config)
        self.assertEqual(sorted(engine.known_scale_ids()), ["B01", "B02"])
        self.assertIsInstance(engine._scales["B01"].driver, CznewtonCpb9Driver)


if __name__ == "__main__":
    unittest.main()
