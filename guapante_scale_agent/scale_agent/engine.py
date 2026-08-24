"""Fase 5 — Scale Engine: capa común sobre los drivers (secciones 15 y 17 del contexto).

No conoce Odoo, Picking ni Preparation Day (sección 16) — solo gestiona conexión, lectura
continua y estado de cada báscula registrada, y expone una interfaz de solo-lectura sobre la
última lectura conocida.

Diseño no bloqueante, no por preferencia sino porque así es el hardware real confirmado: ambas
básculas (CPB9, HY918) transmiten continuamente sin comando (bitácora Fase 1/2). El Engine corre
un hilo por báscula que lee en bucle y cachea la última lectura; quien consulte el Engine (futuro
Agent/API) nunca bloquea esperando un frame.

Reconexión automática (sección 26): si `read_weight()` falla, el driver ya queda en estado ERROR
(ver drivers/cznewton_cpb9.py y moresco_hy918.py) — el Engine libera el puerto con `disconnect()`
y en el siguiente ciclo intenta reconectar solo. No hace falta reiniciar el agente ni el equipo.
"""

from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass, field

from scale_agent.drivers.base import ScaleDriver
from scale_agent.models import (
    ScaleConnectionState,
    ScaleReading,
    SerialPortConfig,
    WeightStability,
)

logger = logging.getLogger(__name__)

_RECONNECTABLE_STATES = (ScaleConnectionState.DISCONNECTED, ScaleConnectionState.ERROR)


@dataclass
class ManagedScale:
    scale_id: str
    driver: ScaleDriver
    port_config: SerialPortConfig
    last_reading: ScaleReading | None = field(default=None, init=False)
    last_connected_at: float | None = field(default=None, init=False)
    last_connect_attempt_at: float | None = field(default=None, init=False)


class ScaleEngine:
    def __init__(self, reconnect_interval_seconds: float = 2.0) -> None:
        self._scales: dict[str, ManagedScale] = {}
        self._threads: dict[str, threading.Thread] = {}
        self._stop_flags: dict[str, threading.Event] = {}
        self._lock = threading.Lock()
        # separado del intervalo de lectura: reintentar connect() a la misma frecuencia que se
        # lee (por defecto cada 50ms) satura los logs y el puerto cuando la báscula está apagada
        # o desconectada — se descubrió corriendo el agente sin hardware presente (smoke test).
        self._reconnect_interval_seconds = reconnect_interval_seconds

    def register_scale(
        self, scale_id: str, driver: ScaleDriver, port_config: SerialPortConfig
    ) -> None:
        if scale_id in self._scales:
            raise ValueError(f"scale_id ya registrado: {scale_id}")
        self._scales[scale_id] = ManagedScale(
            scale_id=scale_id, driver=driver, port_config=port_config
        )
        logger.info(
            "báscula registrada: %s (driver=%s, puerto=%s)",
            scale_id,
            driver.protocol_id,
            port_config.port,
        )

    def known_scale_ids(self) -> list[str]:
        return list(self._scales.keys())

    def _poll_once(self, scale_id: str) -> None:
        """Un ciclo del bucle de lectura. Público para tests deterministas (sin hilos reales)."""
        managed = self._scales[scale_id]
        driver = managed.driver

        if driver.get_status() in _RECONNECTABLE_STATES:
            now = time.time()
            if (
                managed.last_connect_attempt_at is not None
                and now - managed.last_connect_attempt_at < self._reconnect_interval_seconds
            ):
                return  # todavía dentro del backoff de reconexión, no reintentar aún
            managed.last_connect_attempt_at = now
            try:
                driver.connect(managed.port_config)
                managed.last_connected_at = now
            except Exception as exc:
                logger.warning(
                    "fallo al conectar báscula %s en %s: %s", scale_id, managed.port_config.port, exc
                )
                return  # hardware apagado/desconectado — se reintenta pasado el backoff
            logger.info("báscula %s conectada en %s", scale_id, managed.port_config.port)
            return

        try:
            reading = driver.read_weight()
        except Exception as exc:
            logger.warning("error de lectura en báscula %s, reconectando: %s", scale_id, exc)
            try:
                driver.disconnect()
            except Exception:
                pass
            return

        logger.debug(
            "lectura báscula %s: %.3f %s (%s) raw=%r",
            scale_id,
            reading.weight,
            reading.unit,
            reading.stable,
            reading.raw,
        )
        with self._lock:
            managed.last_reading = reading

    def _run_loop(self, scale_id: str, poll_interval_seconds: float) -> None:
        stop_flag = self._stop_flags[scale_id]
        while not stop_flag.is_set():
            self._poll_once(scale_id)
            stop_flag.wait(poll_interval_seconds)

    def start(self, poll_interval_seconds: float = 0.05) -> None:
        for scale_id in self._scales:
            if scale_id in self._threads:
                continue
            stop_flag = threading.Event()
            self._stop_flags[scale_id] = stop_flag
            thread = threading.Thread(
                target=self._run_loop,
                args=(scale_id, poll_interval_seconds),
                name=f"scale-engine-{scale_id}",
                daemon=True,
            )
            self._threads[scale_id] = thread
            thread.start()
        logger.info("Scale Engine iniciado (%d báscula(s))", len(self._scales))

    def stop(self) -> None:
        logger.info("Scale Engine deteniéndose...")
        for stop_flag in self._stop_flags.values():
            stop_flag.set()
        for thread in self._threads.values():
            thread.join(timeout=2.0)
        for managed in self._scales.values():
            try:
                managed.driver.disconnect()
            except Exception:
                pass
        self._threads.clear()
        self._stop_flags.clear()
        logger.info("Scale Engine detenido")

    def get_latest_reading(self, scale_id: str) -> ScaleReading | None:
        with self._lock:
            return self._scales[scale_id].last_reading

    def get_status(self, scale_id: str) -> ScaleConnectionState:
        return self._scales[scale_id].driver.get_status()

    def is_stable(self, scale_id: str) -> WeightStability:
        return self._scales[scale_id].driver.is_stable()
