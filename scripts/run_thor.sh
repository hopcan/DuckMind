#!/usr/bin/env bash
set -euo pipefail

# Unified Jetson AGX Thor launcher for DuckMind.
# Usage:
#   bash scripts/run_thor.sh --duck-ip 192.168.9.5 [--serial 0eb8f53ce2224176]
#   bash scripts/run_thor.sh --hotspot [--serial 0eb8f53ce2224176]
#   bash scripts/run_thor.sh --mock

REPO_DIR=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)
cd "$REPO_DIR"

# Avoid system/Clash proxies intercepting localhost model APIs or LAN duck traffic
unset http_proxy https_proxy all_proxy HTTP_PROXY HTTPS_PROXY ALL_PROXY

# Put DuckMind's local llama-server runtime on PATH if present
if [[ -d "$REPO_DIR/data/runtime/bin" ]]; then
    export PATH="$REPO_DIR/data/runtime/bin:$PATH"
fi

PYTHON="${DUCKMIND_PYTHON:-$REPO_DIR/.venv/bin/python}"
if [[ ! -x "$PYTHON" ]]; then
    PYTHON=$(command -v python3)
fi

MODE=""
DUCK_IP=""
SERIAL="${DUCKMIND_SERIAL:-0eb8f53ce2224176}"
SSH_USER="${DUCKMIND_SSH_USER:-microduck}"
PORT="${DUCKMIND_PORT:-8765}"
HOTSPOT_SSID="${DUCKMIND_HOTSPOT_SSID:-ThorDuck}"
HOTSPOT_PASS="${DUCKMIND_HOTSPOT_PASS:-12345678}"
HOTSPOT_IP="${DUCKMIND_HOTSPOT_IP:-10.42.0.1}"
HOTSPOT_NO_WAIT=0
EXTRA_ARGS=()

while [[ $# -gt 0 ]]; do
    case "$1" in
        --duck-ip) MODE="lan"; DUCK_IP="$2"; shift 2 ;;
        --hotspot) MODE="hotspot"; shift ;;
        --no-wait) HOTSPOT_NO_WAIT=1; shift ;;
        --mock) MODE="mock"; shift ;;
        --serial) SERIAL="$2"; shift 2 ;;
        --port) PORT="$2"; shift 2 ;;
        *) EXTRA_ARGS+=("$1"); shift ;;
    esac
done

if [[ -z "$MODE" ]]; then
    echo "Usage: $0 (--duck-ip IP | --hotspot | --mock) [--serial SERIAL] [--port 8765]" >&2
    exit 2
fi

if [[ "$MODE" == "mock" ]]; then
    exec "$PYTHON" -m duckmind --mock --port "$PORT" "${EXTRA_ARGS[@]}"
fi

if [[ "$MODE" == "hotspot" ]]; then
    if ! ip -4 addr show | grep -q "$HOTSPOT_IP"; then
        echo "[DuckMind] Starting hotspot $HOTSPOT_SSID ($HOTSPOT_IP)..."
        nmcli connection up Hotspot 2>/dev/null || \
        nmcli device wifi hotspot ssid "$HOTSPOT_SSID" password "$HOTSPOT_PASS"
    fi
    echo "[DuckMind] Scanning hotspot subnet (10.42.0.0/24) for Microduck..."
    while [[ -z "$DUCK_IP" ]]; do
        for ip in $(ip neigh show | awk '/^10\.42\.0\./ {print $1}'); do
            if ssh -o BatchMode=yes -o ConnectTimeout=2 -o StrictHostKeyChecking=accept-new "${SSH_USER}@${ip}" "true" 2>/dev/null; then
                DUCK_IP="$ip"
                break
            fi
        done
        if [[ -n "$DUCK_IP" ]]; then
            echo "[DuckMind] Discovered duck at $DUCK_IP"
            break
        fi
        if [[ "$HOTSPOT_NO_WAIT" -eq 1 ]]; then
            DUCK_IP="${DUCKMIND_DUCK_IP:-10.42.0.2}"
            echo "[DuckMind] Duck not connected yet; starting dashboard immediately (placeholder IP: $DUCK_IP — auto-reconnect/IP box ready)."
            break
        fi
        sleep 3
    done
fi

echo "[DuckMind] Launching against duck $DUCK_IP (serial=$SERIAL) on http://127.0.0.1:${PORT}/"
exec "$PYTHON" -m duckmind --duck-ip "$DUCK_IP" --serial "$SERIAL" --ssh-user "$SSH_USER" --port "$PORT" "${EXTRA_ARGS[@]}"
