# Guapante Scale Agent

Agente local multiplataforma (Windows/Linux) que lee básculas físicas (RS232/USB), normaliza el
peso y lo entrega a Odoo.sh para uso en **Inventario** y **Preparation Day** del proyecto Guapante
— sin IoT Box, sin POS. Servicio Python standalone, no un addon Odoo.

Ubicación decidida por David (2026-08-24): rama dedicada `guapante-scale-agent` de este repo
(`insotech_extra_modules`), no un repo nuevo independiente.

Fuente de verdad funcional/técnica y bitácora de descubrimiento de hardware:
`~/GoogleDrive/insotech/Mi unidad/05. Obsidian Notes/davidhdzara/InSoTech/obsidian_guapante/proyecto basculas/`
(`Guapante_Scale_Agent_Contexto_Proyecto.md` + `Plan-de-Trabajo.md`).

## Alcance de hardware confirmado (Fase 0-2, cerradas)

- **B01 — CZNEWTON/MAVIN CPB9**: 9600 8N1, protocolo `[ST|US],GS,[+|-]   D.DDkg\r\n`.
- **B02 — Moresco/Mavin HY918**: 9600 8N1, protocolo `DD.DDD\n\r` (sin estado/signo/unidad).

Ambos protocolos confirmados con captura RAW real, documentados en la bitácora — ninguno inventado.

## Qué hay aquí (Fase 3 — modelo normalizado, Fase 4 — drivers, Fase 5 — Scale Engine)

- `scale_agent/models.py` — `ScaleReading`, `WeightStability` (3 estados: STABLE/UNSTABLE/UNKNOWN
  — no booleano, porque la HY918 no reporta estabilidad), `ScaleConnectionState`, `SerialPortConfig`.
- `scale_agent/io_reader.py` — `SerialLineReader`: framing por terminador configurable, compartido
  entre drivers (I/O común, cero parsing compartido — confirmado por Tech Lead).
- `scale_agent/drivers/base.py` — `ScaleDriver` (ABC): `connect/disconnect/read_weight/
  get_status/is_stable`.
- `scale_agent/drivers/cznewton_cpb9.py` — driver del protocolo de B01.
- `scale_agent/drivers/moresco_hy918.py` — driver del protocolo de B02.
- `scale_agent/engine.py` — `ScaleEngine` (Fase 5): capa común, un hilo de lectura continua por
  báscula registrada (no bloqueante — las dos básculas confirmadas transmiten sin comando),
  reconexión automática (sección 26) cuando un driver entra en `ERROR`, soporte multi-báscula
  (sección 22).
- `tests/` — parsers verificados contra los bytes RAW reales capturados y documentados en la
  bitácora (no bytes inventados), incluye casos de frame no reconocido que deben fallar explícito.
  `test_engine.py` ejercita el Engine con un driver falso (determinista, sin hardware) más un smoke
  test con hilos reales para `start()`/`stop()`.

### Corrección aplicada a los drivers de Fase 4 (necesaria para Fase 5)

Si `serial.Serial(...)` fallaba dentro de `connect()`, el estado se quedaba atascado en
`CONNECTING` para siempre — el Scale Engine nunca reintentaba porque solo reconecta desde
`DISCONNECTED`/`ERROR`. Se corrigió en ambos drivers: un fallo de conexión ahora deja el estado en
`ERROR` antes de relanzar la excepción.

## Cómo correr las pruebas

```
python3 -m unittest discover -s tests -v
```

No requiere `pyserial` instalado — los tests ejercitan `parse_frame()` (puro, sin I/O) y
`SerialLineReader` contra un stream en memoria. `pyserial` solo se importa de forma perezosa dentro
de `ScaleDriver.connect()`, cuando se conecta a hardware real.

## Fase 6 — Agente Linux (systemd)

- `scale_agent/config.py` — config separada del código (sección 25), formato TOML vía `tomllib`
  (stdlib, sin dependencia extra). Ver `config/scale_agent.example.toml`.
- `scale_agent/drivers/registry.py` — mapea `protocol_id` → clase de driver, para construirlos
  desde config sin que el core conozca las clases concretas.
- `scale_agent/logging_setup.py` — logging estructurado a stdout (sección 27), para que
  `journalctl` lo capture sin que el agente gestione sus propios archivos/rotación.
- `scale_agent/main.py` — punto de entrada (`python3 -m scale_agent.main --config ...`): arma el
  Scale Engine desde config, lo arranca, y se mantiene vivo hasta SIGTERM/SIGINT (apagado limpio,
  verificado con smoke test manual).
- `packaging/guapante-scale-agent.service` — unit de systemd con `Restart=on-failure` (sección 23:
  mantenerse ejecutando, detectar errores) e instrucciones de instalación en el propio archivo.

### Instalación rápida (plug-and-play)

```bash
sudo bash packaging/install-linux.sh
```

Automatiza: usuario de servicio, venv aislado, config de ejemplo, y registro del servicio systemd
(sin arrancarlo — falta editar la config con los puertos reales). Ver mensaje final del script.

Solo para correr los tests (sin instalar el servicio) hace falta pyserial:
```
pip install -r requirements.txt
```

## Fase 7 — Windows Service

`scale_agent/win_service.py` — mismo núcleo que el agente Linux (sección 24: "no desarrollar dos
sistemas independientes"). Reutiliza `build_engine`/`load_config`/`setup_logging` tal cual —
`models.py`, `drivers/`, `engine.py`, `config.py` son 100% compartidos. Lo único específico de
Windows es el wrapper de `pywin32` (`ServiceFramework`, `SvcStop`/`SvcDoRun`), patrón estándar
documentado de esa librería.

**⚠️ NO VERIFICADO EN WINDOWS REAL.** Esta sesión corre en Linux — no hay forma de instalar
`pywin32` ni de correr/probar un servicio Windows real desde aquí. El código se escribió contra la
API pública documentada de pywin32, pero **falta la validación real en una máquina Windows** antes
de dar esta fase por cerrada de verdad. No es lo mismo que Fases 3-6, donde todo se corrió y se
verificó con tests reales.

### Instalación rápida (plug-and-play, sin verificar)

PowerShell como Administrador:
```powershell
powershell -ExecutionPolicy Bypass -File packaging\install-windows.ps1
```

Automatiza: pip install de pyserial+pywin32, el post-install de pywin32 (obligatorio, pip no lo
hace solo), config de ejemplo con puertos `COMx`, registro del servicio, y lo reconfigura para
correr como cuenta de servicio virtual dedicada (`NT SERVICE\GuapanteScaleAgent`) en vez de
`LocalSystem` — hallazgo de revisión de Tech Lead: pywin32 registra el servicio como `LocalSystem`
(la cuenta más privilegiada de Windows) por defecto si no se le indica otra cosa; una cuenta
virtual es el equivalente Windows del usuario de sistema sin privilegios que `install-linux.sh` ya
crea del lado Linux. Ver el `.md` paso a paso en el vault del proyecto (Obsidian) para la guía
completa con capturas de contexto — es la primera vez que esto se corre fuera de esta sesión
(Linux), así que puede fallar en pasos no anticipados.

Logs: Visor de eventos de Windows (Event Viewer → Application), vía `servicemanager`.

**Variable de entorno `GUAPANTE_SCALE_AGENT_CONFIG` (override del path de config):** los servicios
de Windows leen variables de entorno de *sistema*, no las de la sesión de un usuario — `setx VAR
valor` normal no la va a exponer al servicio, hace falta `setx VAR valor /M` (Administrador). El
instalador no depende de esta variable (usa el path por defecto), así que no bloquea nada hoy.

### Diferencia real pendiente de descubrir: puertos serie en Windows

Los dos drivers (`cznewton_cpb9_v1`, `moresco_hy918_v1`) no cambian — el protocolo de cada báscula
es el mismo sin importar el sistema operativo. Lo que sí cambia es cómo el SO nombra el puerto:
en Linux es `/dev/ttyUSBx` (confirmado, ver bitácora), en Windows es `COMx`. **No se ha hecho
descubrimiento de hardware en Windows** — cuál `COMx` le toca a cada báscula se determina
conectando el hardware real a la estación Windows real, siguiendo el mismo método de Fase 0-2 (no
se inventa ni se asume un número de puerto).

## Fase 8 — API HTTP local (127.0.0.1)

`scale_agent/api_server.py` — `LocalApiServer`, arrancado junto con el Scale Engine tanto en Linux
(`main.py`) como en Windows (`win_service.py`). Host `127.0.0.1` **hardcodeado** (no es parámetro
de config, a propósito — sección 28/39: nunca un puerto público). Contrato cerrado con Tech Lead
(arquitectura: Agent solo local, sin auth de agente contra Odoo.sh) y Odoo Engineer (forma de la
respuesta, sin endpoint por `scale_id` — el layout es 1 PC = 1 estación = 1 báscula, filtrar del
lado del cliente si algún día hace falta más):

```
GET /health  → {"status": "ok"}
GET /scales  → [{"scale_id", "connection_status", "stable", "weight", "unit", "timestamp"}, ...]
```

Config nueva en `[general]`: `api_port` (default 8787), `api_allowed_origin` (default `*` — CORS,
ajustar al dominio real de Odoo.sh cuando se despliegue).

**Verificado con tests reales (a diferencia de Fase 7):** 38/38 tests, incluye requests HTTP reales
contra un puerto efímero (`urllib.request`), y un smoke test manual end-to-end (`curl` contra el
agente completo corriendo, incluida la config de `api_allowed_origin`).

**Dos hallazgos de rendimiento reales, corregidos, encontrados corriendo el smoke test:**
1. El `log_message` inicial llamaba `self.address_string()`, que hace un reverse DNS lookup en
   cada request — se evalúa siempre (Python evalúa argumentos antes de pasarlos a `logger.debug`,
   sin importar el nivel de log activo), no solo en modo DEBUG. Corregido a usar `client_address`
   directo (el servidor solo escucha loopback, siempre es `127.0.0.1`, no hace falta resolver nada).
2. `stop()` tardaba 0.5s por el `poll_interval` default de `socketserver.serve_forever()`. Bajado
   a 0.05s para que el apagado sea instantáneo, igual que ya se hizo con `ScaleEngine`.

**Investigado (agosto 2026), afecta a quien construya el JS consumidor, no a este servidor:**
desde Chrome 141/142 existe un permiso de navegador nuevo — "Local Network Access" — separado de
mixed-content, que el usuario debe aceptar la primera vez para que una página HTTPS pública
(Odoo.sh) pueda hacer fetch a `127.0.0.1`. No requiere headers especiales de este servidor (a
diferencia de la propuesta anterior de Private Network Access) — es enteramente del lado del
navegador. Existe policy enterprise de Chrome (`LocalNetworkAccessAllowedForUrls`) para
pre-autorizar el origen y que el operario nunca vea el prompt, si las estaciones están bajo
gestión centralizada.

## Pendiente conocido, no resuelto aquí

- Signo negativo en HY918: no probado con hardware. El parser levanta `ValueError` ante cualquier
  frame que no calce el formato confirmado — no asume.
- Modo `NT` (neto) o comandos soportados por la CPB9: no probado, no bloquea el MVP.
- Fase 7 en adelante (agente Windows, comunicación Agent↔Odoo.sh, módulo Odoo) — ver tabla de
  fases en Plan-de-Trabajo.md.
