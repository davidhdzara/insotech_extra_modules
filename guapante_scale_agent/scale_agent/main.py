"""Fase 6 — Agente Linux: punto de entrada para correr como servicio systemd.
Fase 8 — expone la API HTTP local (127.0.0.1) para el JS de theme_guapante.

Arma el Scale Engine desde config.toml, lo arranca junto con la API local, y se mantiene vivo hasta
recibir SIGTERM/SIGINT (sección 23: iniciar, mantenerse ejecutando, reconectar, loguear, operar sin
interfaz gráfica). El Agent no conoce Odoo (sección 16) — la API solo serializa lecturas de báscula.
"""

from __future__ import annotations

import argparse
import logging
import signal
import threading
from pathlib import Path

from scale_agent.api_server import LocalApiServer
from scale_agent.config import AgentConfig, load_config
from scale_agent.drivers.registry import build_driver
from scale_agent.engine import ScaleEngine
from scale_agent.logging_setup import setup_logging

logger = logging.getLogger("scale_agent")

DEFAULT_CONFIG_PATH = Path("/etc/guapante-scale-agent/config.toml")


def build_engine(config: AgentConfig) -> ScaleEngine:
    engine = ScaleEngine()
    for scale_cfg in config.scales:
        driver = build_driver(scale_cfg.protocol_id, scale_cfg.scale_id)
        engine.register_scale(scale_cfg.scale_id, driver, scale_cfg.port_config)
    return engine


def run(config_path: Path) -> None:
    config = load_config(config_path)
    setup_logging(config.debug)
    logger.info(
        "iniciando Guapante Scale Agent — config: %s, básculas: %d", config_path, len(config.scales)
    )

    engine = build_engine(config)
    engine.start()

    api_server = LocalApiServer(
        engine, port=config.api_port, allowed_origin=config.api_allowed_origin
    )
    api_server.start()

    stop_event = threading.Event()

    def _handle_signal(signum: int, _frame: object) -> None:
        logger.info("señal recibida (%s) — deteniendo", signal.Signals(signum).name)
        stop_event.set()

    signal.signal(signal.SIGTERM, _handle_signal)
    signal.signal(signal.SIGINT, _handle_signal)

    stop_event.wait()
    api_server.stop()
    engine.stop()
    logger.info("agente detenido limpio")


def main() -> None:
    parser = argparse.ArgumentParser(description="Guapante Scale Agent")
    parser.add_argument(
        "--config",
        type=Path,
        default=DEFAULT_CONFIG_PATH,
        help=f"ruta al config.toml (default: {DEFAULT_CONFIG_PATH})",
    )
    args = parser.parse_args()
    run(args.config)


if __name__ == "__main__":
    main()
