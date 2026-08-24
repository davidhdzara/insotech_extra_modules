"""Configuración separada del código (sección 25 del contexto).

Formato TOML, leído con `tomllib` (stdlib desde Python 3.11 — sin dependencia extra). Ver
`config/scale_agent.example.toml` para el formato completo.
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path

from scale_agent.models import SerialPortConfig


@dataclass(frozen=True)
class ScaleConfig:
    scale_id: str
    protocol_id: str
    port_config: SerialPortConfig


@dataclass(frozen=True)
class AgentConfig:
    debug: bool
    scales: list[ScaleConfig]
    api_port: int = 8787
    api_allowed_origin: str = "*"


def load_config(path: Path) -> AgentConfig:
    with path.open("rb") as fh:
        data = tomllib.load(fh)

    general = data.get("general", {})
    scales_raw = data.get("scales", [])
    if not scales_raw:
        raise ValueError(f"config sin básculas registradas: {path}")

    scales: list[ScaleConfig] = []
    seen_ids: set[str] = set()
    for entry in scales_raw:
        scale_id = entry["scale_id"]
        if scale_id in seen_ids:
            raise ValueError(f"scale_id duplicado en config: {scale_id!r}")
        seen_ids.add(scale_id)

        port_config = SerialPortConfig(
            port=entry["port"],
            baudrate=entry.get("baudrate", 9600),
            bytesize=entry.get("bytesize", 8),
            parity=entry.get("parity", "N"),
            stopbits=entry.get("stopbits", 1),
            timeout=entry.get("timeout", 1.0),
        )
        scales.append(
            ScaleConfig(
                scale_id=scale_id,
                protocol_id=entry["protocol_id"],
                port_config=port_config,
            )
        )

    return AgentConfig(
        debug=bool(general.get("debug", False)),
        scales=scales,
        api_port=int(general.get("api_port", 8787)),
        api_allowed_origin=str(general.get("api_allowed_origin", "*")),
    )
