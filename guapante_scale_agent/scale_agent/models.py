"""Fase 3 — modelo normalizado de lectura de báscula.

Contrato base tomado literal de la sección 18 de Guapante_Scale_Agent_Contexto_Proyecto.md,
con un ajuste justificado por dato físico real: `stable` es un enum de 3 valores, no booleano,
porque la HY918 (B02) no transmite ningún indicador de estabilidad (ver Plan-de-Trabajo.md,
bitácora B02) — forzar True/False inventaría un dato que el hardware no entrega.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum


class WeightStability(str, Enum):
    STABLE = "STABLE"
    UNSTABLE = "UNSTABLE"
    UNKNOWN = "UNKNOWN"  # protocolo no reporta estabilidad (ej. HY918)


class ScaleConnectionState(str, Enum):
    CONNECTING = "CONNECTING"
    CONNECTED = "CONNECTED"
    DISCONNECTED = "DISCONNECTED"
    ERROR = "ERROR"


@dataclass(frozen=True)
class ScaleReading:
    scale_id: str
    weight: float
    unit: str
    stable: WeightStability
    timestamp: datetime
    raw: bytes | None = None  # solo poblado en modo DEBUG (sección 27 del contexto)


@dataclass(frozen=True)
class SerialPortConfig:
    port: str
    baudrate: int = 9600
    bytesize: int = 8
    parity: str = "N"
    stopbits: int = 1
    timeout: float = 1.0
