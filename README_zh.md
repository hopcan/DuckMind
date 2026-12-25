# DuckMind

[English README](README.md)

**DuckMind** 是专为 **NVIDIA Jetson AGX Thor** 和 **Microduck `0.25.0` 固件** 打造的轻量化双模型智能体与 Web 控制台（参考了 `Microduck-with-Jetson`，彻底去除了 Isaac Sim 仿真包袱和复杂的 Hermes 双虚拟环境）。

---

## 核心特性

- **双模型本地协同（Thor 128 GB 内存全速运行）**：
  - **规划大脑（LLM）**：`Nemotron-3.5-Bolt-E4B-Q4_K_M.gguf`（通过 `llama-server` 运行于 `:18080/v1`，原生 64K 上下文，Thor 全 GPU 卸载）。
  - **视觉眼睛（VLM）**：`qwen2.5vl:7b`（通过 Ollama 运行于 `:11434/v1`，支持在 [config/duckmind.json](config/duckmind.json) 中自由更换为任意 OpenAI 兼容 VLM）。
  - **自动服务托管**：启动时自动检测模型接口，已运行则直接复用，未启动则按需拉起 `llama-server`。
- **零改造兼容 Microduck `0.25.0` 固件**：
  - **自动 SSH 隧道**：自动在本地分配空闲端口转发鸭子的 `127.0.0.1:8080` 和 `127.0.0.1:8443`，彻底告别端口冲突和手动多终端开隧道。
  - **Playwright WebRTC 通道**：支持 720p 实时图传、8×8 ToF 深度网格、遥测状态和受控运动。
  - **严格白名单原生模式控制**：通过免密 SSH 调用 `robotctl`，原生支持 **`theremin`（手距张嘴唱歌）**、**`laser-track`（追红点激光）**、**`flashlight`（脸部补光灯）**、**`quack`（每只鸭子专属叫声）** 以及 **`padd.service` 手柄一键暂停/恢复**。
- **丰富动作与主动 ToF 反射**：
  - **基础动作 + 复合表情**：前进、后退、左右转（已采用真机实测速度 `0.25 / 0.25 / 0.6`）、坐下、起立、5 向转头、**摇头（`shake_head`）**、**点头（`nod`）**、**打招呼（`greet`）**、`chirp`、`quack`。
  - **视觉探索**：看图问答（`inspect_scene`）、环顾四周（`look_around`）、转头找物体（`search_scene`）。
  - **主动手部贴近秒叫反射（Reflex）**：内置低延迟（< 100 ms、绕过大模型）ToF 感应开关，手靠近鸭子脸部 22 cm 以内立刻自动叫，带防抖与冷却。
- **安全护栏与模式互斥**：
  - 浏览器心跳看门狗（断连 3.5 秒自动急停）、ToF 前向防撞刹停（< 20 cm）、单步时长上限（5 秒）、醒目 **STOP** 急停按钮；
  - **模式互斥**：发送移动、转头或急停指令时，自动关闭冲突的 `theremin` / `laser-track`。
- **本地 Mock 模式与一键热点自启**：
  - 支持 `--mock` 本地模拟鸭子，在 Windows / Linux 上无硬件即可直接测试界面、ToF 反射与 Agent；
  - 支持 `--duck-ip`（办公室 Wi-Fi）和 `--hotspot`（Thor 自动开 `ThorDuck` 热点并自动扫描 `10.42.0.x` 发现鸭子 IP），并附带一键 `systemd` 开机自启脚本。

---

## 目录结构

```text
DuckMind/
├── config/duckmind.json          # 模型、速度、ToF 反射、热点等统一配置
├── SOUL.md                       # 鸭子人设与工具使用提示词（中英双语）
├── duckmind/
│   ├── __main__.py               # CLI 启动入口（--duck-ip / --mock）
│   ├── config.py                 # Pydantic 配置校验与环境变量覆盖
│   ├── models/                   # 模型服务管理 (manager.py) 与 VLM 客户端 (vision.py)
│   ├── robot/                    # 机器人抽象、SSH 隧道、WebRTC Peer、真机与 Mock 后端
│   ├── control/                  # 安全护栏 (safety.py)、复合动作 (actions.py)、ToF 反射 (reflex.py)
│   ├── agent/                    # 轻量纯 Python OpenAI Tool-Calling 循环与工具 Schema
│   └── web/                      # FastAPI 后端与现代深色系 Web Dashboard
├── scripts/
│   ├── run_thor.sh               # Thor 一键启动脚本（支持 --duck-ip / --hotspot / --mock）
│   └── install_systemd.sh        # 一键注册 Thor 开机自启服务
└── tests/                        # 17 项 pytest 自动化单元测试
```

---

## 快速开始

### 1. 本地 Windows / Linux 体验（`--mock` 模拟模式）

```bash
cd DuckMind
python -m venv .venv
# Windows: .venv\Scripts\activate  |  Linux: source .venv/bin/activate
pip install -r requirements.txt

# 无硬件直接启动（若本地没跑模型服务，加上 --no-models）
python -m duckmind --mock --no-models --port 8765
```

浏览器打开 `http://127.0.0.1:8765/`：
- 可实时查看模拟第一视角画面和 8×8 ToF 热力图；
- 打开 **Hand Chirp**，再点 **Mock Hand Near**，即可观察 ToF 变红并瞬间触发手部反射计数；
- 点击 **Theremin / Laser Track / Shake Head / STOP** 测试模式互斥与急停。

---

### 2. 部署到 Jetson AGX Thor 控制真机鸭子

#### 前置准备（只需做一次）
1. **配好 Thor 到鸭子的免密 SSH**（用于自动隧道和 `robotctl` 原生模式）：
   ```bash
   [[ -f ~/.ssh/id_ed25519 ]] || ssh-keygen -t ed25519 -N "" -f ~/.ssh/id_ed25519
   ssh-copy-id microduck@192.168.9.5
   ```
2. **确认模型已就绪**：
   - `Nemotron-3.5-Bolt-E4B-Q4_K_M.gguf` 已位于 `config/duckmind.json` 指定的 `model_dir`（默认复用 `~/microduck/Microduck-with-Jetson/data/jetson-runtime/models`）；
   - Ollama 已拉取 `qwen2.5vl:7b`（`ollama list` 可见）。
3. **安装 DuckMind 独立虚拟环境**（不污染系统或 conda）：
   ```bash
   cd ~/microduck/DuckMind
   python3.12 -m venv .venv
   .venv/bin/pip install -r requirements.txt
   .venv/bin/python -m playwright install chromium
   ```
   *(若从 Windows 拷贝代码到 Thor，请确保脚本换行符为 LF：`sed -i 's/\r$//' scripts/*.sh`。)*

#### 启动方式
```bash
# 方式 A：办公室 / 实验室同一 Wi-Fi
bash scripts/run_thor.sh --duck-ip 192.168.9.5

# 方式 B：离线外出演示（Thor 自动开 ThorDuck 热点并扫描发现鸭子 IP）
bash scripts/run_thor.sh --hotspot
```

打开浏览器访问 **`http://127.0.0.1:8765/`**（若从 Windows 远程访问，先在电脑执行 `ssh -N -L 8765:127.0.0.1:8765 seeed@<THOR_IP>`）。

#### 注册开机自启（可选）
```bash
# 开机自动开热点 + 连鸭子 + 启动双模型与控制台
bash scripts/install_systemd.sh --hotspot

# 查看实时日志
journalctl -u duckmind -f
```

---

## 常用对话指令示例

- **视觉观察**：`What do you see in front of you?` / `Look around and describe the room.` / `Search for a bottle.`
- **复合表情**：`Shake your head.` / `Nod your head.` / `Greet me!`
- **运动控制**：`Stand up.` / `Walk forward for 2 seconds.` / `Turn left for 2 seconds.` / `Sit down.`
- **0.25.0 原生模式**：`Turn on theremin mode.` / `Turn off theremin.` / `Turn on laser tracking.` / `Turn on flashlight.`
- **急停**：随时点击右上角红色 **STOP** 按钮，或单独发送 `Stop.`。

---

## 运行自动化测试

```bash
pytest -v
```
