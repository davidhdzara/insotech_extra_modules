"""Fase 4 — contrato común de driver.

Interfaz conceptual literal de la sección 17 del contexto (connect/disconnect/read_weight/
get_status/is_stable). Un driver = un protocolo, no una marca (sección 8). El driver NO conoce
Odoo, Picking ni Preparation Day (sección 16) — solo entrega `ScaleReading`.
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from scale_agent.models import ScaleConnectionState, ScaleReading, SerialPortConfig, WeightStability


class ScaleDriver(ABC):
    protocol_id: str

    @abstractmethod
    def connect(self, port_config: SerialPortConfig) -> None: ...

    @abstractmethod
    def disconnect(self) -> None: ...

    @abstractmethod
    def read_weight(self) -> ScaleReading: ...

    @abstractmethod
    def get_status(self) -> ScaleConnectionState: ...

    @abstractmethod
    def is_stable(self) -> WeightStability: ...
