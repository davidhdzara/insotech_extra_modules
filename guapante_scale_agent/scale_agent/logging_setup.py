"""Logging estructurado (sección 27 del contexto).

A stdout, no a un archivo propio — es la convención de systemd/journald (ver
packaging/guapante-scale-agent.service), así los logs quedan disponibles con `journalctl` sin que
el agente gestione rotación de archivos.
"""

from __future__ import annotations

import logging
import sys


def setup_logging(debug: bool) -> None:
    level = logging.DEBUG if debug else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        stream=sys.stdout,
    )
