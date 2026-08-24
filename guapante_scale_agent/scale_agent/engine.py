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

_RECONNECTABLE_STATES = (ScaleConnectionState.DISCONNECTED, ScaleConnectionState.ERROR)


@dataclass
class ManagedScale:
    scale_id: str
    driver: ScaleDriver
    port_config: SerialPortConfig
    last_reading: ScaleReading | None = field(default=None, init=False)
    last_connected_at: float | None = field(default=None, init=False)


class ScaleEngine:
    def __init__(self) -> None:
        self._scales: dict[str, ManagedScale] = {}
        self._threads: dict[str, threading.Thread] = {}
        self._stop_flags: dict[str, threading.Event] = {}
        self._lock = threading.Lock()

    def register_scale(
        self, scale_id: str, driver: ScaleDriver, port_config: SerialPortConfig
    ) -> None:
        if scale_id in self._scales:
            raise ValueError(f"scale_id ya registrado: {scale_id}")
        self._scales[scale_id] = ManagedScale(
            scale_id=scale_id, driver=driver, port_config=port_config
        )

    def known_scale_ids(self) -> list[str]:
        return list(self._scales.keys())

    def _poll_once(self, scale_id: str) -> None:
        """Un ciclo del bucle de lectura. Público para tests deterministas (sin hilos reales)."""
        managed = self._scales[scale_id]
        driver = managed.driver

        if driver.get_status() in _RECONNECTABLE_STATES:
            try:
                driver.connect(managed.port_config)
                managed.last_connected_at = time.time()
            except Exception:
                pass  # hardware apagado/desconectado — se reintenta en el próximo ciclo
            return

        try:
            reading = driver.read_weight()
        except Exception:
            try:
                driver.disconnect()
            except Exception:
                pass
            return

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

    def stop(self) -> None:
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

    def get_latest_reading(self, scale_id: str) -> ScaleReading | None:
        with self._lock:
            return self._scales[scale_id].last_reading

    def get_status(self, scale_id: str) -> ScaleConnectionState:
        return self._scales[scale_id].driver.get_status()

    def is_stable(self, scale_id: str) -> WeightStability:
        return self._scales[scale_id].driver.is_stable()
