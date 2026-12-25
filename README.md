# DuckMind

[中文文档](README_zh.md)

Lightweight, standalone dual-model robotics agent and Web Dashboard for **Microduck `0.25.0`** running on **NVIDIA Jetson AGX Thor**.

## Features

- **Dual-Model Architecture (Local on Thor)**:
  - **Planner (`llm`)**: `Nemotron-3.5-Bolt-E4B-Q4_K_M.gguf` via `llama-server` (`:18080/v1`, 64K context, full GPU offload)
  - **Vision (`vlm`)**: `qwen2.5vl:7b` via Ollama (`:11434/v1`)
  - Auto-reuses already-running model servers or launches `llama-server` on demand.
- **Zero-Modification `0.25.0` Firmware Support**:
  - Automatic SSH tunnel to duck loopback `127.0.0.1:8080` and `127.0.0.1:8443` using dynamically allocated local ports (no port `8080` conflicts).
  - Playwright Chromium WebRTC peer for live video, 8×8 ToF depth, telemetry, and bounded motion.
  - Strict allowlisted `robotctl` support for **`theremin`**, **`laser-track`**, **`flashlight`**, **`quack`**, and **`padd.service`** toggle.
- **Rich Actions & Proactive ToF Reflex**:
  - Basic actions (`walk`, `back`, `turn`, `stand`, `sit`, 5-way `look`, `chirp`, `quack`) + composite expressions (`shake_head`, `nod`, `greet`) + vision workflows (`inspect_scene`, `look_around`, `search_scene`).
  - Built-in low-latency (< 100 ms) **ToF hand-proximity reflex** that triggers instant `chirp`/`quack` without waiting for LLM inference.
- **Safety Guardrails & Mode Mutex**:
  - Dashboard heartbeat watchdog, ToF forward proximity brake, single-step duration limit (5s), emergency **STOP**, and automatic disabling of `theremin`/`laser-track` before motion or Stop.
- **Local Mock Mode (`--mock`)**:
  - Test the full Dashboard, ToF reflex, safety mutexes, and Agent on Windows/Linux with zero hardware.

---

## Quickstart

### 1. Local Testing with MockRobot (Windows / Linux)

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate  |  Linux: source .venv/bin/activate
pip install -r requirements.txt

# Start with simulated duck (add --no-models if no local LLM/VLM is running)
python -m duckmind --mock --no-models --port 8765
```

Open `http://127.0.0.1:8765/` in your browser. Click **Mock Hand Near** with **Hand Chirp** enabled to watch the ToF heatmap turn red and trigger the instant reflex!

### 2. Deploy on Jetson AGX Thor

1. Ensure passwordless SSH from Thor to your duck:
   ```bash
   ssh-copy-id microduck@192.168.9.5
   ```
2. Install dependencies inside a clean `.venv`:
   ```bash
   python3.12 -m venv .venv
   .venv/bin/pip install -r requirements.txt
   .venv/bin/python -m playwright install chromium
   ```
3. Launch against a LAN duck or via Thor's offline hotspot:
   ```bash
   # Office / Lab Wi-Fi:
   bash scripts/run_thor.sh --duck-ip 192.168.9.5

   # Offline Hotspot (auto-starts ThorDuck AP & discovers duck on 10.42.0.x):
   bash scripts/run_thor.sh --hotspot
   ```
4. Optional: install as boot-time systemd service:
   ```bash
   bash scripts/install_systemd.sh --hotspot
   ```

### 3. Run Automated Tests

```bash
pytest -v
```
