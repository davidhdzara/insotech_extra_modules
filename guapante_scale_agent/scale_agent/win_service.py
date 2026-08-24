"""Fase 7 — Windows Service, mismo núcleo que el agente Linux (sección 24 del contexto).
Fase 8 — arranca también la API HTTP local (127.0.0.1) igual que el agente Linux.

Reutiliza `scale_agent.main.build_engine`, `scale_agent.config.load_config`,
`scale_agent.logging_setup.setup_logging` y `scale_agent.api_server.LocalApiServer` — el único
código específico de Windows es este wrapper
de `pywin32` (SvcStop/SvcDoRun). Todo lo demás (models, drivers, engine, config) es 100%
compartido con el agente Linux; no hay dos sistemas independientes.

Requiere `pywin32` (ver requirements-windows.txt), solo instalable en Windows — por eso este
archivo importa `win32serviceutil`/`win32service`/`win32event`/`servicemanager` a nivel de módulo
y **fallará al importarse en Linux/macOS**. Eso es esperado: no forma parte de la suite de tests
(`tests/`), igual que `packaging/guapante-scale-agent.service` no se "prueba" en Windows.

⚠️ NO VERIFICADO EN WINDOWS REAL: este código se escribió contra la API pública documentada de
pywin32 (patrón estándar `ServiceFramework`/`SvcDoRun`/`SvcStop`), pero esta sesión no tiene forma
de instalar pywin32 ni de correr un servicio Windows real para probarlo. Falta validación en una
máquina Windows real antes de dar esta fase por cerrada de verdad — ver Plan-de-Trabajo.md.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import servicemanager
import win32event
import win32service
import win32serviceutil

from scale_agent.api_server import LocalApiServer
from scale_agent.config import load_config
from scale_agent.engine import ScaleEngine
from scale_agent.logging_setup import setup_logging
from scale_agent.main import build_engine

DEFAULT_CONFIG_PATH = Path(r"C:\ProgramData\guapante-scale-agent\config.toml")
# Hallazgo de Tech Lead (revisión de código, 2026-08-24): los servicios de Windows leen variables
# de entorno de SISTEMA (HKLM\SYSTEM\CurrentControlSet\Control\Session Manager\Environment), no
# las de la sesión del usuario que las setea. `setx VAR valor` (sin /M) no sirve para overridear
# esto — hace falta `setx VAR valor /M` (Administrador) o el diálogo de variables de entorno del
# sistema, no el de usuario. El instalador no depende de esta variable (usa DEFAULT_CONFIG_PATH),
# así que no bloquea nada — pero documentarlo evita perder tiempo el día que alguien la necesite.
CONFIG_PATH_ENV_VAR = "GUAPANTE_SCALE_AGENT_CONFIG"


class GuapanteScaleAgentService(win32serviceutil.ServiceFramework):
    _svc_name_ = "GuapanteScaleAgent"
    _svc_display_name_ = "Guapante Scale Agent"
    _svc_description_ = (
        "Lee básculas físicas (RS232/USB) y las expone al Scale Engine para Inventario/"
        "Preparation Day de Guapante en Odoo.sh."
    )

    def __init__(self, args) -> None:
        win32serviceutil.ServiceFramework.__init__(self, args)
        self.stop_event = win32event.CreateEvent(None, 0, 0, None)
        self.engine: ScaleEngine | None = None

    def SvcStop(self) -> None:
        self.ReportServiceStatus(win32service.SERVICE_STOP_PENDING)
        win32event.SetEvent(self.stop_event)

    def SvcDoRun(self) -> None:
        servicemanager.LogMsg(
            servicemanager.EVENTLOG_INFORMATION_TYPE,
            servicemanager.PYS_SERVICE_STARTED,
            (self._svc_name_, ""),
        )
        self._run()

    def _run(self) -> None:
        config_path = Path(os.environ.get(CONFIG_PATH_ENV_VAR, str(DEFAULT_CONFIG_PATH)))
        config = load_config(config_path)
        setup_logging(config.debug)

        self.engine = build_engine(config)
        self.engine.start()

        api_server = LocalApiServer(
            self.engine, port=config.api_port, allowed_origin=config.api_allowed_origin
        )
        api_server.start()

        win32event.WaitForSingleObject(self.stop_event, win32event.INFINITE)

        api_server.stop()
        self.engine.stop()
        servicemanager.LogMsg(
            servicemanager.EVENTLOG_INFORMATION_TYPE,
            servicemanager.PYS_SERVICE_STOPPED,
            (self._svc_name_, ""),
        )


if __name__ == "__main__":
    # patrón estándar de pywin32: python win_service.py install|start|stop|remove
    win32serviceutil.HandleCommandLine(GuapanteScaleAgentService, argv=sys.argv)
