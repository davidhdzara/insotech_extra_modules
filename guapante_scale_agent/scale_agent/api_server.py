"""Fase 8 — API HTTP local del Agent (sección 28/16 del contexto).

Expone las lecturas del Scale Engine a `127.0.0.1` únicamente — **nunca** un puerto público, el
host está hardcodeado, no es un parámetro de config, justo para que un error de configuración no
pueda exponerlo por accidente. Contrato cerrado con Tech Lead + Odoo Engineer: el consumidor es el
JS de `theme_guapante` corriendo en el navegador del operario, en la misma máquina — no Odoo.sh
directamente, no hay auth de agente que construir (evita el trabajo de sección 39 para esta capa).

El Agent NO conoce Odoo/Picking/Preparation Day (sección 16) — este servidor solo serializa
`ScaleReading`/estado de conexión/estabilidad, nada de lógica de negocio.

Nota real (investigado agosto 2026, ver Plan-de-Trabajo.md): desde Chrome 141/142 existe un
permiso de navegador nuevo ("Local Network Access") que el usuario debe aceptar la primera vez
para que una página HTTPS pública pueda hacer fetch a `127.0.0.1` — es enteramente del lado del
navegador, este servidor no necesita headers especiales para eso (a diferencia de la propuesta
anterior de Private Network Access, que sí los pedía).
"""

from __future__ import annotations

import json
import logging
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from scale_agent.engine import ScaleEngine
from scale_agent.models import ScaleReading

logger = logging.getLogger(__name__)

LOOPBACK_HOST = "127.0.0.1"


def _scale_to_dict(engine: ScaleEngine, scale_id: str) -> dict:
    reading: ScaleReading | None = engine.get_latest_reading(scale_id)
    return {
        "scale_id": scale_id,
        "connection_status": engine.get_status(scale_id).value,
        "stable": engine.is_stable(scale_id).value,
        "weight": reading.weight if reading else None,
        "unit": reading.unit if reading else None,
        "timestamp": reading.timestamp.isoformat() if reading else None,
    }


class _ApiRequestHandler(BaseHTTPRequestHandler):
    server: "_ApiHTTPServer"  # anotación para el type checker, se asigna en tiempo real por BaseHTTPServer

    def _send_json(self, status_code: int, payload) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", self.server.allowed_origin)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802 — nombre exigido por BaseHTTPRequestHandler
        engine = self.server.engine
        if self.path == "/health":
            self._send_json(200, {"status": "ok"})
        elif self.path == "/scales":
            # Sin endpoint por scale_id a propósito (acordado con Odoo Engineer, 2026-08-24): el
            # layout físico es 1 PC = 1 estación = 1 báscula, el JS no necesita elegir entre
            # varias — filtra esta lista del lado del cliente si algún día hiciera falta. Agregar
            # ya un endpoint por id sería construir para un caso fuera del alcance actual.
            payload = [_scale_to_dict(engine, sid) for sid in engine.known_scale_ids()]
            self._send_json(200, payload)
        else:
            self._send_json(404, {"error": "not found"})

    def log_message(self, format: str, *args) -> None:  # noqa: A002 — firma exigida por la stdlib
        # OJO: NO usar self.address_string() acá — hace un reverse DNS lookup (getfqdn) en cada
        # request, evaluado siempre (Python evalúa los argumentos antes de pasarlos a
        # logger.debug, sin importar el nivel de log activo). Server solo escucha en loopback,
        # el cliente siempre es 127.0.0.1 — client_address ya lo da sin tocar la red.
        logger.debug("%s - %s", self.client_address[0], format % args)


class _ApiHTTPServer(ThreadingHTTPServer):
    engine: ScaleEngine
    allowed_origin: str


class LocalApiServer:
    def __init__(self, engine: ScaleEngine, port: int = 8787, allowed_origin: str = "*") -> None:
        self._httpd = _ApiHTTPServer((LOOPBACK_HOST, port), _ApiRequestHandler)
        self._httpd.engine = engine
        self._httpd.allowed_origin = allowed_origin
        self._thread: threading.Thread | None = None

    @property
    def port(self) -> int:
        return self._httpd.server_port

    def start(self) -> None:
        # poll_interval bajo (default de la stdlib es 0.5s): sin esto, stop() puede tardar hasta
        # medio segundo en volver — shutdown() bloquea hasta que serve_forever() revisa el flag
        # de apagado en su próximo ciclo de select(). Se descubrió midiendo el tiempo real de
        # stop() en los tests (0.5s por corrida, no explicado hasta revisar la stdlib).
        self._thread = threading.Thread(
            target=self._httpd.serve_forever,
            kwargs={"poll_interval": 0.05},
            name="scale-agent-api",
            daemon=True,
        )
        self._thread.start()
        logger.info("API local escuchando en http://%s:%d (solo loopback)", LOOPBACK_HOST, self.port)

    def stop(self) -> None:
        self._httpd.shutdown()
        self._httpd.server_close()
        if self._thread is not None:
            self._thread.join(timeout=2.0)
        logger.info("API local detenida")
