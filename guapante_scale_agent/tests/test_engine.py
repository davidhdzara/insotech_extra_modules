import time
import unittest
from datetime import datetime

from scale_agent.drivers.base import ScaleDriver
from scale_agent.engine import ScaleEngine
from scale_agent.models import (
    ScaleConnectionState,
    ScaleReading,
    SerialPortConfig,
    WeightStability,
)


class FakeDriver(ScaleDriver):
    """Test double — no habla con hardware, solo simula el contrato de ScaleDriver."""

    protocol_id = "fake_v1"

    def __init__(self) -> None:
        self._status = ScaleConnectionState.DISCONNECTED
        self._stability = WeightStability.UNKNOWN
        self.connect_calls = 0
        self.disconnect_calls = 0
        self.connect_should_fail = False
        self._queue: list[ScaleReading | Exception] = []

    def queue_reading(self, reading: ScaleReading) -> None:
        self._queue.append(reading)

    def queue_error(self, exc: Exception) -> None:
        self._queue.append(exc)

    def connect(self, port_config: SerialPortConfig) -> None:
        self.connect_calls += 1
        if self.connect_should_fail:
            self._status = ScaleConnectionState.ERROR
            raise RuntimeError("conexión simulada fallida")
        self._status = ScaleConnectionState.CONNECTED

    def disconnect(self) -> None:
        self.disconnect_calls += 1
        self._status = ScaleConnectionState.DISCONNECTED

    def read_weight(self) -> ScaleReading:
        if not self._queue:
            self._status = ScaleConnectionState.ERROR
            raise EOFError("sin más frames simulados en cola")
        item = self._queue.pop(0)
        if isinstance(item, Exception):
            self._status = ScaleConnectionState.ERROR
            raise item
        self._stability = item.stable
        return item

    def get_status(self) -> ScaleConnectionState:
        return self._status

    def is_stable(self) -> WeightStability:
        return self._stability


def _reading(scale_id: str = "B01", weight: float = 1.23) -> ScaleReading:
    return ScaleReading(
        scale_id=scale_id,
        weight=weight,
        unit="kg",
        stable=WeightStability.STABLE,
        timestamp=datetime(2026, 8, 24, 12, 0, 0),
    )


class ScaleEnginePollTest(unittest.TestCase):
    """Ejercita el bucle un ciclo a la vez con _poll_once — determinista, sin hilos reales."""

    def setUp(self) -> None:
        # reconnect_interval_seconds=0: estos tests llaman _poll_once() varias veces seguidas
        # esperando que cada una reintente conectar de inmediato, sin esperar el backoff real.
        self.engine = ScaleEngine(reconnect_interval_seconds=0)
        self.driver = FakeDriver()
        self.engine.register_scale("B01", self.driver, SerialPortConfig(port="/dev/fake"))

    def test_scale_id_duplicado_falla(self) -> None:
        with self.assertRaises(ValueError):
            self.engine.register_scale("B01", FakeDriver(), SerialPortConfig(port="/dev/fake"))

    def test_primer_ciclo_conecta_no_lee(self) -> None:
        self.engine._poll_once("B01")
        self.assertEqual(self.driver.connect_calls, 1)
        self.assertEqual(self.engine.get_status("B01"), ScaleConnectionState.CONNECTED)
        self.assertIsNone(self.engine.get_latest_reading("B01"))

    def test_ciclo_conectado_lee_y_cachea(self) -> None:
        self.driver.queue_reading(_reading(weight=0.48))
        self.engine._poll_once("B01")  # conecta
        self.engine._poll_once("B01")  # lee
        reading = self.engine.get_latest_reading("B01")
        self.assertIsNotNone(reading)
        self.assertAlmostEqual(reading.weight, 0.48)
        self.assertEqual(self.engine.is_stable("B01"), WeightStability.STABLE)

    def test_error_de_lectura_dispara_reconexion_automatica(self) -> None:
        self.driver.queue_reading(_reading(weight=1.0))
        self.engine._poll_once("B01")  # conecta
        self.engine._poll_once("B01")  # lee ok
        self.driver.queue_error(EOFError("cable desconectado, simulado"))
        self.engine._poll_once("B01")  # lee -> error -> disconnect()
        self.assertEqual(self.driver.disconnect_calls, 1)
        self.assertEqual(self.engine.get_status("B01"), ScaleConnectionState.DISCONNECTED)
        # sección 26: no hace falta reiniciar nada — el siguiente ciclo reconecta solo
        self.driver.queue_reading(_reading(weight=2.0))
        self.engine._poll_once("B01")  # reconecta
        self.engine._poll_once("B01")  # vuelve a leer
        reading = self.engine.get_latest_reading("B01")
        self.assertAlmostEqual(reading.weight, 2.0)
        self.assertEqual(self.driver.connect_calls, 2)

    def test_fallo_de_conexion_deja_estado_error_no_atascado(self) -> None:
        self.driver.connect_should_fail = True
        self.engine._poll_once("B01")
        self.assertEqual(self.engine.get_status("B01"), ScaleConnectionState.ERROR)
        # el próximo ciclo debe reintentar conectar, no quedarse atascado
        self.driver.connect_should_fail = False
        self.engine._poll_once("B01")
        self.assertEqual(self.driver.connect_calls, 2)
        self.assertEqual(self.engine.get_status("B01"), ScaleConnectionState.CONNECTED)


class ScaleEngineReconnectBackoffTest(unittest.TestCase):
    """Encontrado corriendo el agente sin hardware presente: sin backoff, cada poll_once (por
    defecto cada 50ms) reintenta connect() y satura logs/CPU. El backoff es independiente del
    intervalo de lectura."""

    def test_no_reintenta_conectar_antes_del_backoff(self) -> None:
        engine = ScaleEngine(reconnect_interval_seconds=100)  # backoff largo a propósito
        driver = FakeDriver()
        driver.connect_should_fail = True  # se mantiene en estado reconectable en cada ciclo
        engine.register_scale("B01", driver, SerialPortConfig(port="/dev/fake"))

        engine._poll_once("B01")  # primer intento, cuenta
        engine._poll_once("B01")  # dentro del backoff, no debe reintentar
        engine._poll_once("B01")  # tampoco

        self.assertEqual(driver.connect_calls, 1)

    def test_reintenta_conectar_una_vez_pasado_el_backoff(self) -> None:
        engine = ScaleEngine(reconnect_interval_seconds=0.05)
        driver = FakeDriver()
        engine.register_scale("B01", driver, SerialPortConfig(port="/dev/fake"))
        driver.connect_should_fail = True

        engine._poll_once("B01")
        self.assertEqual(driver.connect_calls, 1)
        time.sleep(0.06)
        engine._poll_once("B01")
        self.assertEqual(driver.connect_calls, 2)


class ScaleEngineMultiScaleTest(unittest.TestCase):
    def test_dos_basculas_independientes(self) -> None:
        engine = ScaleEngine()
        driver_b01 = FakeDriver()
        driver_b02 = FakeDriver()
        engine.register_scale("B01", driver_b01, SerialPortConfig(port="/dev/fake0"))
        engine.register_scale("B02", driver_b02, SerialPortConfig(port="/dev/fake1"))

        driver_b01.queue_reading(_reading("B01", 0.48))
        engine._poll_once("B01")
        engine._poll_once("B01")
        engine._poll_once("B02")  # B02 todavía ni conecta

        self.assertEqual(engine.get_status("B01"), ScaleConnectionState.CONNECTED)
        self.assertEqual(engine.get_status("B02"), ScaleConnectionState.CONNECTED)
        self.assertIsNotNone(engine.get_latest_reading("B01"))
        self.assertIsNone(engine.get_latest_reading("B02"))
        self.assertEqual(sorted(engine.known_scale_ids()), ["B01", "B02"])


class ScaleEngineThreadSmokeTest(unittest.TestCase):
    """Único test con hilos reales — smoke test de start()/stop(), no de lógica de negocio."""

    def test_start_stop_no_revienta_y_lee_en_segundo_plano(self) -> None:
        engine = ScaleEngine()
        driver = FakeDriver()
        for _ in range(20):
            driver.queue_reading(_reading(weight=0.1))
        engine.register_scale("B01", driver, SerialPortConfig(port="/dev/fake"))

        engine.start(poll_interval_seconds=0.01)
        deadline = time.time() + 2.0
        while engine.get_latest_reading("B01") is None and time.time() < deadline:
            time.sleep(0.01)
        engine.stop()

        self.assertIsNotNone(engine.get_latest_reading("B01"))


class ScaleEngineLoggingTest(unittest.TestCase):
    """Sección 27 del contexto: conexión, reconexión y errores deben quedar logueados."""

    def setUp(self) -> None:
        self.engine = ScaleEngine()
        self.driver = FakeDriver()
        self.engine.register_scale("B01", self.driver, SerialPortConfig(port="/dev/fake"))

    def test_conexion_exitosa_se_loguea(self) -> None:
        with self.assertLogs("scale_agent.engine", level="INFO") as cm:
            self.engine._poll_once("B01")
        self.assertTrue(any("conectada" in line for line in cm.output))

    def test_error_de_lectura_se_loguea_como_warning(self) -> None:
        self.engine._poll_once("B01")  # conecta
        self.driver.queue_error(EOFError("cable desconectado, simulado"))
        with self.assertLogs("scale_agent.engine", level="WARNING") as cm:
            self.engine._poll_once("B01")
        self.assertTrue(any("error de lectura" in line for line in cm.output))


if __name__ == "__main__":
    unittest.main()
