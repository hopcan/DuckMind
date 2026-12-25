#!/usr/bin/env bash
set -euo pipefail

# Install DuckMind as a boot-time systemd service on Jetson AGX Thor.
# Usage:
#   bash scripts/install_systemd.sh --hotspot
#   bash scripts/install_systemd.sh --duck-ip 192.168.9.5

REPO_DIR=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)
USER_NAME="${SUDO_USER:-$USER}"
ARGS="$*"
if [[ -z "$ARGS" ]]; then
    ARGS="--hotspot"
fi

sudo tee /etc/systemd/system/duckmind.service >/dev/null <<EOF
[Unit]
Description=DuckMind Dual-Model Agent & MicroDuck 0.25.0 Dashboard
After=network-online.target ollama.service
Wants=network-online.target ollama.service

[Service]
Type=simple
User=${USER_NAME}
WorkingDirectory=${REPO_DIR}
Environment=HOME=/home/${USER_NAME}
ExecStart=/usr/bin/env bash ${REPO_DIR}/scripts/run_thor.sh ${ARGS}
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF

sudo systemctl daemon-reload
sudo systemctl enable --now duckmind.service
echo "Installed and started duckmind.service (args: ${ARGS})."
echo "Inspect logs with: journalctl -u duckmind -f"
