#!/usr/bin/env bash
set -euo pipefail

# All-in-one Jetson AGX Thor launcher:
#   1. Starts Wi-Fi hotspot (ThorDuck / 12345678 / 10.42.0.1)
#   2. Runs scripts/run_thor.sh --hotspot (waits for duck and starts DuckMind)
#   3. Opens the web dashboard in a browser once ready
#
# Usage:
#   bash scripts/start_kiosk.sh
#   DUCKMIND_PORT=8765 DUCKMIND_HOTSPOT_SSID=ThorDuck DUCKMIND_HOTSPOT_PASS=12345678 bash scripts/start_kiosk.sh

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
        run_nmcli connection up Hotspot
    else
        run_nmcli device wifi hotspot ifname "$(nmcli -t -f DEVICE,TYPE device | awk -F: '$2=="wifi"{print $1; exit}')" ssid "$HOTSPOT_SSID" password "$HOTSPOT_PASS"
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

# Ensure hotspot stays up cleanly when this launcher exits
RUN_PID=""
cleanup() {
    if [[ -n "$RUN_PID" ]] && kill -0 "$RUN_PID" 2>/dev/null; then
        kill "$RUN_PID" 2>/dev/null || true
        wait "$RUN_PID" 2>/dev/null || true
    fi
}
trap cleanup INT TERM

echo "[start_kiosk] Starting DuckMind in hotspot mode (log: $LOG_FILE)..."
bash "$REPO_DIR/scripts/run_thor.sh" --hotspot --port "$PORT" >"$LOG_FILE" 2>&1 &
RUN_PID=$!

# Wait for HTTP dashboard to come up (note: run_thor.sh waits for duck first)
echo "[start_kiosk] Waiting for duck & DuckMind dashboard at $URL ..."
for _ in $(seq 1 180); do
    if ! kill -0 "$RUN_PID" 2>/dev/null; then
        echo "[start_kiosk] DuckMind exited early. Last log lines:" >&2
        tail -n 30 "$LOG_FILE" >&2 || true
        exit 1
    fi
    if curl -sf --noproxy '*' "http://127.0.0.1:${PORT}/api/status" >/dev/null 2>&1; then
        echo "[start_kiosk] DuckMind is ready!"
        open_browser
        break
    fi
    sleep 2
done

# Keep foreground alive so Ctrl-C stops DuckMind cleanly
wait "$RUN_PID"
