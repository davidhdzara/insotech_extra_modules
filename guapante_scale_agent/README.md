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

## Pendiente conocido, no resuelto aquí

- Signo negativo en HY918: no probado con hardware. El parser levanta `ValueError` ante cualquier
  frame que no calce el formato confirmado — no asume.
- Modo `NT` (neto) o comandos soportados por la CPB9: no probado, no bloquea el MVP.
- Fase 5 en adelante (Scale Engine, agente Linux/Windows systemd, comunicación Agent↔Odoo.sh,
  módulo Odoo) — ver tabla de fases en Plan-de-Trabajo.md.
