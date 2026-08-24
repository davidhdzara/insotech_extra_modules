"""Registro de drivers disponibles por `protocol_id` — solo los 2 confirmados (sección 8: uno por
protocolo, no por marca). Agregar una báscula nueva fuera de este alcance implica sumar una entrada
aquí con su propio driver, no tocar el core (Scale Engine)."""

from __future__ import annotations

from scale_agent.drivers.base import ScaleDriver
from scale_agent.drivers.cznewton_cpb9 import CznewtonCpb9Driver
from scale_agent.drivers.moresco_hy918 import MorescoHy918Driver

_REGISTRY: dict[str, type[ScaleDriver]] = {
    CznewtonCpb9Driver.protocol_id: CznewtonCpb9Driver,
    MorescoHy918Driver.protocol_id: MorescoHy918Driver,
}


def build_driver(protocol_id: str, scale_id: str) -> ScaleDriver:
    try:
        driver_cls = _REGISTRY[protocol_id]
    except KeyError:
        disponibles = ", ".join(sorted(_REGISTRY))
        raise ValueError(
            f"protocol_id desconocido: {protocol_id!r} (disponibles: {disponibles})"
        ) from None
    return driver_cls(scale_id)
