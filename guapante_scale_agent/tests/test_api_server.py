import json
import unittest
import urllib.error
import urllib.request
from datetime import datetime

from scale_agent.api_server import LOOPBACK_HOST, LocalApiServer
from scale_agent.drivers.base import ScaleDriver
from scale_agent.engine import ScaleEngine
from scale_agent.models import (
    ScaleConnectionState,
    ScaleReading,
    SerialPortConfig,
    WeightStability,
)


class FakeDriver(ScaleDriver):
    protocol_id = "fake_v1"

    def __init__(self) -> None:
        self._status = ScaleConnectionState.DISCONNECTED
        self._stability = WeightStability.UNKNOWN
        self._queue: list[ScaleReading] = []

    def queue_reading(self, reading: ScaleReading) -> None:
        self._queue.append(reading)

    def connect(self, port_config: SerialPortConfig) -> None:
        self._status = ScaleConnectionState.CONNECTED

    def disconnect(self) -> None:
        self._status = ScaleConnectionState.DISCONNECTED

    def read_weight(self) -> ScaleReading:
        if not self._queue:
            raise EOFError("sin más frames simulados")
        reading = self._queue.pop(0)
        self._stability = reading.stable
        return reading

    def get_status(self) -> ScaleConnectionState:
        return self._status

    def is_stable(self) -> WeightStability:
        return self._stability


def _get_json(url: str) -> tuple[int, dict | list]:
    try:
        with urllib.request.urlopen(url, timeout=2) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode("utf-8"))


class LocalApiServerTest(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = ScaleEngine(reconnect_interval_seconds=0)
        self.server = LocalApiServer(self.engine, port=0)  # puerto efímero, libre del SO
        self.server.start()
        self.base_url = f"http://{LOOPBACK_HOST}:{self.server.port}"

    def tearDown(self) -> None:
        self.server.stop()

    def test_solo_escucha_en_loopback(self) -> None:
        self.assertEqual(LOOPBACK_HOST, "127.0.0.1")

    def test_health(self) -> None:
        status, body = _get_json(f"{self.base_url}/health")
        self.assertEqual(status, 200)
        self.assertEqual(body, {"status": "ok"})

    def test_scales_vacio_sin_basculas_registradas(self) -> None:
        status, body = _get_json(f"{self.base_url}/scales")
        self.assertEqual(status, 200)
        self.assertEqual(body, [])

    def test_scales_bascula_registrada_sin_lectura_todavia(self) -> None:
        driver = FakeDriver()
        self.engine.register_scale("B01", driver, SerialPortConfig(port="/dev/fake"))
        status, body = _get_json(f"{self.base_url}/scales")
        self.assertEqual(status, 200)
        self.assertEqual(len(body), 1)
        entry = body[0]
        self.assertEqual(entry["scale_id"], "B01")
        self.assertEqual(entry["connection_status"], "DISCONNECTED")
        self.assertEqual(entry["stable"], "UNKNOWN")
        self.assertIsNone(entry["weight"])
        self.assertIsNone(entry["unit"])
        self.assertIsNone(entry["timestamp"])

    def test_scales_con_lectura_real_cacheada(self) -> None:
        driver = FakeDriver()
        driver.queue_reading(
            ScaleReading(
                scale_id="B01",
                weight=0.48,
                unit="kg",
                stable=WeightStability.STABLE,
                timestamp=datetime(2026, 8, 24, 12, 0, 0),
            )
        )
        self.engine.register_scale("B01", driver, SerialPortConfig(port="/dev/fake"))
        self.engine._poll_once("B01")  # conecta
        self.engine._poll_once("B01")  # lee

        status, body = _get_json(f"{self.base_url}/scales")
        self.assertEqual(status, 200)
        entry = body[0]
        self.assertEqual(entry["connection_status"], "CONNECTED")
        self.assertEqual(entry["stable"], "STABLE")
        self.assertAlmostEqual(entry["weight"], 0.48)
        self.assertEqual(entry["unit"], "kg")
        self.assertEqual(entry["timestamp"], "2026-08-24T12:00:00")

    def test_cors_header_presente(self) -> None:
        with urllib.request.urlopen(f"{self.base_url}/health", timeout=2) as resp:
            self.assertEqual(resp.headers.get("Access-Control-Allow-Origin"), "*")

    def test_cors_header_respeta_origin_configurado(self) -> None:
        engine = ScaleEngine()
        server = LocalApiServer(engine, port=0, allowed_origin="https://guapante-staging-dev.example.com")
        server.start()
        try:
            base = f"http://{LOOPBACK_HOST}:{server.port}"
            with urllib.request.urlopen(f"{base}/health", timeout=2) as resp:
                self.assertEqual(
                    resp.headers.get("Access-Control-Allow-Origin"),
                    "https://guapante-staging-dev.example.com",
                )
        finally:
            server.stop()

    def test_ruta_desconocida_404(self) -> None:
        status, body = _get_json(f"{self.base_url}/algo-que-no-existe")
        self.assertEqual(status, 404)
        self.assertIn("error", body)

    def test_no_expone_endpoint_por_scale_id(self) -> None:
        # Acordado con Odoo Engineer (2026-08-24): no se construye este endpoint sin un caso real
        # que lo necesite — el layout es 1 PC = 1 estación = 1 báscula.
        driver = FakeDriver()
        self.engine.register_scale("B01", driver, SerialPortConfig(port="/dev/fake"))
        status, _ = _get_json(f"{self.base_url}/scales/B01")
        self.assertEqual(status, 404)


if __name__ == "__main__":
    unittest.main()
