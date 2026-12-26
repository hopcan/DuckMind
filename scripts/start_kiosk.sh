#!/usr/bin/env bash
set -euo pipefail

# All-in-one Jetson AGX Thor launcher (visible terminal + instant web dashboard):
#   1. Starts Wi-Fi hotspot (ThorDuck / 12345678 / 10.42.0.1)
#   2. Opens the web dashboard in a browser as soon as the server responds
#      (does NOT block waiting for the duck to connect first)
#   3. Runs scripts/run_thor.sh --hotspot --no-wait in the foreground so live logs are visible
#
# Usage:
#   bash scripts/start_kiosk.sh

REPO_DIR=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)
cd "$REPO_DIR"

PORT="${DUCKMIND_PORT:-8765}"
HOTSPOT_SSID="${DUCKMIND_HOTSPOT_SSID:-ThorDuck}"
HOTSPOT_PASS="${DUCKMIND_HOTSPOT_PASS:-12345678}"
HOTSPOT_IP="${DUCKMIND_HOTSPOT_IP:-10.42.0.1}"
URL="http://127.0.0.1:${PORT}/"
LOG_DIR="$REPO_DIR/data/runtime"
LOG_FILE="$LOG_DIR/duckmind.log"
mkdir -p "$LOG_DIR"

# Avoid proxies intercepting local health checks
unset http_proxy https_proxy all_proxy HTTP_PROXY HTTPS_PROXY ALL_PROXY

run_nmcli() {
    if nmcli "$@" 2>/dev/null; then
        return 0
    fi
    if sudo -n nmcli "$@" 2>/dev/null; then
        return 0
    fi
    sudo nmcli "$@"
}

ensure_hotspot() {
    if ip -4 addr show | grep -q "$HOTSPOT_IP"; then
        echo "[start_kiosk] Hotspot already active ($HOTSPOT_IP)."
        return 0
    fi
    echo "[start_kiosk] Starting Wi-Fi hotspot '${HOTSPOT_SSID}' (${HOTSPOT_IP})..."
    if nmcli -t -f NAME connection show | grep -qx "Hotspot"; then
        run_nmcli connection up Hotspot || true
    else
        local wifi_if
        wifi_if=$(nmcli -t -f DEVICE,TYPE device | awk -F: '$2=="wifi"{print $1; exit}')
        if [[ -n "$wifi_if" ]]; then
            run_nmcli device wifi hotspot ifname "$wifi_if" ssid "$HOTSPOT_SSID" password "$HOTSPOT_PASS" || true
        else
            echo "[start_kiosk] WARNING: No Wi-Fi interface found for hotspot."
        fi
    fi
}

open_browser() {
    if [[ -z "${DISPLAY:-}" && -z "${WAYLAND_DISPLAY:-}" ]]; then
        echo "[start_kiosk] No desktop display detected; open $URL manually."
        return 0
    fi
    echo "[start_kiosk] Opening dashboard in browser: $URL"
    if command -v google-chrome >/dev/null 2>&1; then
        nohup google-chrome --new-window "$URL" >/dev/null 2>&1 &
    elif command -v chromium >/dev/null 2>&1; then
        nohup chromium --new-window "$URL" >/dev/null 2>&1 &
    elif command -v chromium-browser >/dev/null 2>&1; then
        nohup chromium-browser --new-window "$URL" >/dev/null 2>&1 &
    elif command -v xdg-open >/dev/null 2>&1; then
        nohup xdg-open "$URL" >/dev/null 2>&1 &
    else
        echo "[start_kiosk] No browser found; open $URL manually."
    fi
}

# Stop any stale DuckMind server before starting
pkill -f "python.*duckmind" 2>/dev/null || true

ensure_hotspot

# Background helper: open the browser right away once HTTP server is listening
(
    for _ in $(seq 1 60); do
        if curl -sf --noproxy '*' "http://127.0.0.1:${PORT}/api/status" >/dev/null 2>&1; then
            open_browser
            exit 0
        fi
        sleep 1
    done
) &

echo "[start_kiosk] Starting DuckMind in foreground (also logged to $LOG_FILE)..."
echo "[start_kiosk] Web dashboard: $URL"
bash "$REPO_DIR/scripts/run_thor.sh" --hotspot --no-wait --port "$PORT" 2>&1 | tee "$LOG_FILE"
