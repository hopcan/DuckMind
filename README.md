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
git clone --depth 1 https://github.com/hopcan/DuckMind.git
cd DuckMind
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
2. Clone the repository and install dependencies inside a clean `.venv`:
   ```bash
   git clone --depth 1 https://github.com/hopcan/DuckMind.git ~/DuckMind
   cd ~/DuckMind
   python3.12 -m venv .venv
   .venv/bin/pip install -r requirements.txt
   .venv/bin/python -m playwright install --with-deps chromium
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

### 3. Model Setup & Configuration

All model settings live in [config/duckmind.json](config/duckmind.json) under `llm` (planner) and `vlm` (vision):

- **Default Planner (`Nemotron-3.5-Bolt-E4B`)**:
  ```bash
  mkdir -p data/runtime/bin data/runtime/models
  curl -L --fail --retry 3 -o /tmp/llama-vulkan-arm64.tar.gz https://github.com/ggml-org/llama.cpp/releases/download/b12556/llama-b12556-bin-ubuntu-vulkan-arm64.tar.gz
  tar -xzf /tmp/llama-vulkan-arm64.tar.gz -C data/runtime/bin --strip-components=1
  curl -L -C - --fail --retry 3 -o data/runtime/models/Nemotron-3.5-Bolt-E4B-Q4_K_M.gguf https://huggingface.co/nvidia/NVIDIA-Nemotron-3.5-Bolt-E4B-4GB/resolve/main/Nemotron-3.5-Bolt-E4B-Q4_K_M.gguf
  ```
  `llm.auto_start: true` automatically starts `llama-server` on `:18080/v1` if not already running, or reuses an existing instance.
- **Default VLM (`qwen2.5vl:7b` via Ollama)**:
  ```bash
  command -v ollama >/dev/null || curl -fsSL https://ollama.com/install.sh | sh
  ollama pull qwen2.5vl:7b
  ```
- **Custom Local / Remote OpenAI-Compatible Models**:
  Update `base_url`, `model`, set `auto_start: false`, and optionally add `api_key_env` (name of an environment variable holding your key) in `config/duckmind.json`, or override via env vars `DUCKMIND_LLM_URL`, `DUCKMIND_LLM_MODEL`, `DUCKMIND_VLM_URL`, `DUCKMIND_VLM_MODEL`, and `DUCKMIND_MODEL_DIR`.

### 4. Run Automated Tests

```bash
pytest -v
```
