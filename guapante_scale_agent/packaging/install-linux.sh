#!/usr/bin/env bash
# Guapante Scale Agent — instalador Linux (plug-and-play). Requiere sudo/root.
#
# Uso:
#   sudo bash packaging/install-linux.sh
#
# Qué hace: crea el usuario de servicio, un venv aislado con las dependencias, copia una config
# de ejemplo si no existe, y registra + habilita el servicio systemd (sin arrancarlo — falta
# editar la config con los puertos /dev/ttyUSBx reales, ver el mensaje final).

set -euo pipefail

if [[ $EUID -ne 0 ]]; then
    echo "Corre este script con sudo: sudo bash packaging/install-linux.sh" >&2
    exit 1
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"           # .../guapante_scale_agent
DEST_DIR="/opt/guapante-scale-agent/guapante_scale_agent"
CONFIG_DIR="/etc/guapante-scale-agent"
SERVICE_USER="guapante-scale-agent"
SERVICE_UNIT="/etc/systemd/system/guapante-scale-agent.service"

echo "== Guapante Scale Agent — instalador Linux =="

if ! id "$SERVICE_USER" &>/dev/null; then
    echo "Creando usuario de servicio $SERVICE_USER..."
    useradd --system --no-create-home --shell /usr/sbin/nologin "$SERVICE_USER"
fi
usermod -aG dialout "$SERVICE_USER"

echo "Copiando código a $DEST_DIR..."
mkdir -p "$DEST_DIR"
cp -r "$PROJECT_DIR"/. "$DEST_DIR"/
find "$DEST_DIR" -name "__pycache__" -type d -exec rm -rf {} + 2>/dev/null || true

echo "Creando entorno virtual e instalando dependencias..."
python3 -m venv "$DEST_DIR/venv"
"$DEST_DIR/venv/bin/pip" install --upgrade pip --quiet
"$DEST_DIR/venv/bin/pip" install -r "$DEST_DIR/requirements.txt" --quiet

mkdir -p "$CONFIG_DIR"
if [[ ! -f "$CONFIG_DIR/config.toml" ]]; then
    cp "$DEST_DIR/config/scale_agent.example.toml" "$CONFIG_DIR/config.toml"
    echo "Config creada en $CONFIG_DIR/config.toml (sin editar todavía)."
else
    echo "Config existente en $CONFIG_DIR/config.toml — no se sobreescribe."
fi

chown -R "$SERVICE_USER":"$SERVICE_USER" "$DEST_DIR"
chown -R root:"$SERVICE_USER" "$CONFIG_DIR"
chmod 750 "$CONFIG_DIR"

echo "Registrando el servicio systemd..."
sed -e "s#__PYTHON_BIN__#$DEST_DIR/venv/bin/python3#g" \
    -e "s#__INSTALL_DIR__#$DEST_DIR#g" \
    "$DEST_DIR/packaging/guapante-scale-agent.service.template" > "$SERVICE_UNIT"
systemctl daemon-reload
systemctl enable guapante-scale-agent

echo ""
echo "== Instalación completa. Antes de iniciar el servicio: =="
echo "  1. Edita $CONFIG_DIR/config.toml con los puertos /dev/ttyUSBx reales (ver 'ls /dev/serial/by-id/')."
echo "  2. Arranca con: sudo systemctl start guapante-scale-agent"
echo "  3. Logs: journalctl -u guapante-scale-agent -f"
