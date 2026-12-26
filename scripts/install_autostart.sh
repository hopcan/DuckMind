#!/usr/bin/env bash
set -euo pipefail

# Configure passwordless nmcli for hotspot startup and install desktop autostart entry
# so Thor automatically starts the hotspot, connects to the duck, and opens the dashboard on login.
#
# Usage:
#   bash scripts/install_autostart.sh

REPO_DIR=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)
USER_NAME="${SUDO_USER:-$USER}"
AUTOSTART_DIR="/home/${USER_NAME}/.config/autostart"
DESKTOP_FILE="${AUTOSTART_DIR}/duckmind.desktop"
NMCLI_PATH=$(command -v nmcli)

chmod +x "$REPO_DIR/scripts/start_kiosk.sh" "$REPO_DIR/scripts/run_thor.sh"

# Allow passwordless nmcli only (no plaintext root password stored in scripts)
echo "[install_autostart] Configuring passwordless sudo for ${NMCLI_PATH}..."
printf '%s ALL=(root) NOPASSWD: %s\n' "$USER_NAME" "$NMCLI_PATH" | sudo tee /etc/sudoers.d/duckmind-nmcli >/dev/null
sudo chmod 440 /etc/sudoers.d/duckmind-nmcli

mkdir -p "$AUTOSTART_DIR"
cat >"$DESKTOP_FILE" <<EOF
[Desktop Entry]
Type=Application
Name=DuckMind Kiosk
Comment=Start ThorDuck hotspot, launch DuckMind in a terminal, and open web dashboard
Exec=/usr/bin/env bash -lc '${REPO_DIR}/scripts/start_kiosk.sh; echo ""; read -r -p "DuckMind exited. Press Enter to close..."'
Terminal=true
X-GNOME-Autostart-enabled=true
X-GNOME-Autostart-Delay=5
EOF

echo "[install_autostart] Installed autostart entry: ${DESKTOP_FILE}"
echo "[install_autostart] To test immediately: bash ${REPO_DIR}/scripts/start_kiosk.sh"
echo "[install_autostart] To disable autostart later: rm -f ${DESKTOP_FILE}"
