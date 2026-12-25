# DuckMind

[English README](README.md)

**DuckMind** 是专为 **NVIDIA Jetson AGX Thor** 和 **Microduck `0.25.0` 固件** 打造的独立轻量化双模型智能体与 Web 控制台（无 Isaac Sim 仿真包袱，单虚拟环境开箱即用）。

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
- **中英文控制台 + 本地 Mock + 一键热点自启**：
  - 网页右上角支持 **中文 / EN** 一键切换；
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
│   └── web/                      # FastAPI 后端与现代深色系 Web Dashboard（中英切换）
├── scripts/
│   ├── run_thor.sh               # Thor 一键启动脚本（支持 --duck-ip / --hotspot / --mock）
│   └── install_systemd.sh        # 一键注册 Thor 开机自启服务
└── tests/                        # 17 项 pytest 自动化单元测试
```

---

## 一、本地 Windows / Linux 体验（`--mock` 模拟模式）

不需要 Thor 和真机鸭子，直接在本机预览整套控制台、ToF 反射和急停逻辑：

```bash
git clone --depth 1 https://github.com/hopcan/DuckMind.git
cd DuckMind
python -m venv .venv
# Windows: .venv\Scripts\activate  |  Linux: source .venv/bin/activate
pip install -r requirements.txt

# 无硬件直接启动（若本地没跑模型服务，加上 --no-models）
python -m duckmind --mock --no-models --port 8765
```

浏览器打开 `http://127.0.0.1:8765/`：
- 右上角可点击 **`中文 / EN`** 切换界面语言；
- 打开 **手近秒叫（Hand Chirp）**，再点 **模拟手靠近（Mock Hand Near）**，即可观察 8×8 ToF 热力图变红并瞬间触发反射计数；
- 点击 **手距唱歌 / 追激光 / 摇头 / 打招呼 / 急停 STOP** 测试模式互斥与急停。

---

## 二、从 0 到 1 部署到 Jetson AGX Thor（真机鸭子）

> **系统要求**：Jetson AGX Thor（aarch64 Ubuntu 24.04 / JetPack 7.x / CUDA 13.x / 可用 NVIDIA Vulkan 驱动）。  
> **注意**：全程不需要开启 conda（如有 `(base)` 请先 `conda deactivate`），所有 Python 依赖隔离在项目 `.venv` 内。

### 第 1 步：克隆项目到 Thor 并安装 Python 依赖
```bash
git clone --depth 1 https://github.com/hopcan/DuckMind.git ~/DuckMind
cd ~/DuckMind

# 若是从 Windows 手动拷贝过来（注意不要拷贝 .venv/），先统一把脚本换行符转为 Linux LF
sed -i 's/\r$//' scripts/*.sh

# 创建独立虚拟环境并安装依赖与无头 Chromium（--with-deps 自动补齐系统库）
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m playwright install --with-deps chromium
```

---

### 第 2 步：安装并准备规划模型（`llama-server` + `Nemotron-3.5-Bolt-E4B`）

#### 2.1 安装 `llama-server` 到项目独立目录 `data/runtime/bin`
```bash
cd ~/DuckMind
mkdir -p data/runtime/bin
curl -L --fail --retry 3 -o /tmp/llama-vulkan-arm64.tar.gz https://github.com/ggml-org/llama.cpp/releases/download/b12556/llama-b12556-bin-ubuntu-vulkan-arm64.tar.gz
tar -xzf /tmp/llama-vulkan-arm64.tar.gz -C data/runtime/bin --strip-components=1
data/runtime/bin/llama-server --list-devices   # 确认能看到 NVIDIA Vulkan 设备
```

#### 2.2 下载 `Nemotron-3.5-Bolt-E4B-Q4_K_M.gguf` 到 `data/runtime/models`（约 5.8 GB，支持断点续传）
```bash
cd ~/DuckMind
mkdir -p data/runtime/models
curl -L -C - --fail --retry 3 -o data/runtime/models/Nemotron-3.5-Bolt-E4B-Q4_K_M.gguf https://huggingface.co/nvidia/NVIDIA-Nemotron-3.5-Bolt-E4B-4GB/resolve/main/Nemotron-3.5-Bolt-E4B-Q4_K_M.gguf

# 校验官方 SHA256
echo "c8af2b8aea10a690a1d9491db744a9446660173cb38fc489612b556615a69612  data/runtime/models/Nemotron-3.5-Bolt-E4B-Q4_K_M.gguf" | sha256sum --check
```
*(若直连 HuggingFace 较慢，可把链接中的 `huggingface.co` 换成 `hf-mirror.com`；若把模型放到其他目录，改 `config/duckmind.json` 的 `llm.model_dir` 或设置 `export DUCKMIND_MODEL_DIR=/你的目录`。)*

---

### 第 3 步：从 0 安装 Ollama 并拉取视觉模型（`qwen2.5vl:7b`）

#### 3.1 安装并启动 Ollama
```bash
curl -fsSL https://ollama.com/install.sh | sh
sudo systemctl enable --now ollama
```

#### 3.2 （如果开了 Clash 透明代理）防止拉模型报 `non-public 198.18.0.x`
如果 Thor 开了 Clash / TUN 代理，Ollama 拉模型时可能报错 `resolves to non-public 198.18.0.x`。给 `ollama` 后台服务加上本地 HTTP 代理端口（把下面 `7890` 换成你代理软件的实际端口）即可解决：
```bash
sudo mkdir -p /etc/systemd/system/ollama.service.d
sudo tee /etc/systemd/system/ollama.service.d/override.conf <<'EOF'
[Service]
Environment="HTTP_PROXY=http://127.0.0.1:7890"
Environment="HTTPS_PROXY=http://127.0.0.1:7890"
Environment="NO_PROXY=127.0.0.1,localhost"
Environment="OLLAMA_KEEP_ALIVE=30m"
EOF
sudo systemctl daemon-reload
sudo systemctl restart ollama
```
*(如果 Thor 网络直连不需要代理，跳过 3.2 即可。)*

#### 3.3 拉取并验证 `qwen2.5vl:7b`
```bash
ollama pull qwen2.5vl:7b

# 确认模型已存在且本地 OpenAI 接口可用
ollama list
curl --noproxy '*' --fail http://127.0.0.1:11434/v1/models
```
*(如果暂时不想用视觉问答，可以把 `config/duckmind.json` 里的 `vlm.enabled` 设为 `false`。)*

---

### 第 4 步：配置 Thor 与真机鸭子的连接（只需做一次）

1. **配置免密 SSH**（把 `192.168.9.5` 换成鸭子当前 IP，输最后一次鸭子密码）：
   ```bash
   [[ -f ~/.ssh/id_ed25519 ]] || ssh-keygen -t ed25519 -N "" -f ~/.ssh/id_ed25519
   ssh-copy-id microduck@192.168.9.5

   # 验证免密成功（不问密码直接输出 OK）
   ssh -o BatchMode=yes microduck@192.168.9.5 "echo OK"
   ```
   *(密钥保存在鸭子硬盘上，以后鸭子换网络/换 IP 都无需重复配置。)*

2. **确认鸭子的真实硬件序列号（`serial`）**：
   默认配置写的是 `0eb8f53ce2224176`。如果换了另一台鸭子，在鸭子终端查出真实 `serial` 并填进 `config/duckmind.json` 的 `robot.serial`（或启动时传 `--serial <序列号>`）：
   ```bash
   ssh microduck@192.168.9.5 "sudo journalctl -u mediad -b --no-pager | grep -m1 setPeerStatus"
   ```

3. **（可选）在鸭子上开启 `theremin` 总开关并收紧距离为 5~25 cm**（防止对着空气乱唱）：
   ```bash
   ssh -t microduck@192.168.9.5 'sudo sed -i "/^\[theremin\]/,/^\[/{/^\[theremin\]/d;/^\[/!d}" /var/lib/robot/robotd.toml 2>/dev/null || true; printf "\n[theremin]\nenabled = true\nnear_m = 0.05\nfar_m = 0.25\nmin_zones = 4\nstatuses = [5, 9]\n" | sudo tee -a /var/lib/robot/robotd.toml && sudo systemctl restart robotd'
   ```

---

### 第 5 步：启动 DuckMind 控制鸭子

启动前先把真机鸭子放平地、用遥控/手柄唤醒站稳（如果走路时被手柄零速覆盖，在网页点 **手柄 (padd)** 暂停，或在鸭子上跑 `sudo systemctl stop padd.service`）。

```bash
cd ~/DuckMind

# 方式 A：办公室 / 实验室同一 Wi-Fi
bash scripts/run_thor.sh --duck-ip 192.168.9.5

# 方式 B：离线外出演示（Thor 自动开 ThorDuck 热点，自动扫描发现 10.42.0.x 上的鸭子 IP）
bash scripts/run_thor.sh --hotspot
```

打开浏览器访问 **`http://127.0.0.1:8765/`**：
- 若在 Windows 电脑远程打开，先建一条 SSH 隧道：
  ```powershell
  ssh -N -L 8765:127.0.0.1:8765 seeed@<THOR_IP>
  ```
  然后在 Windows 浏览器打开 `http://127.0.0.1:8765/`。

#### 注册开机自启（可选）
```bash
# 开机自动开热点 + 发现鸭子 + 拉起模型与控制台
bash scripts/install_systemd.sh --hotspot

# 查看实时日志 / 停止 / 取消自启
journalctl -u duckmind -f
sudo systemctl stop duckmind
sudo systemctl disable --now duckmind
```

---

## 三、替换为其他本地或云端模型

所有模型配置都在 [config/duckmind.json](config/duckmind.json) 中，支持任意 OpenAI 兼容 `/v1` 接口：

```json
"llm": {
  "base_url": "https://api.example.com/v1",
  "model": "gpt-4.1-mini",
  "api_key_env": "OPENAI_API_KEY",
  "auto_start": false
}
```
> 密钥只通过环境变量名（`api_key_env`）读取，**不要**把明文 API Key 写进 JSON 文件。

也支持环境变量临时覆盖（无需改文件）：
- `DUCKMIND_LLM_URL` / `DUCKMIND_LLM_MODEL`
- `DUCKMIND_VLM_URL` / `DUCKMIND_VLM_MODEL`
- `DUCKMIND_MODEL_DIR` / `DUCKMIND_SERIAL`

---

## 四、常用对话指令示例

- **视觉观察**：`What do you see in front of you?` / `Look around and describe the room.` / `Search for a bottle.`
- **复合表情**：`Shake your head.` / `Nod your head.` / `Greet me!`
- **运动控制**：`Stand up.` / `Walk forward for 2 seconds.` / `Turn left for 2 seconds.` / `Sit down.`
- **0.25.0 原生模式**：`Turn on theremin mode.` / `Turn off theremin.` / `Turn on laser tracking.` / `Turn on flashlight.`
- **急停**：随时点击右上角红色 **急停 STOP** 按钮，或单独发送 `Stop.`。

---

## 五、运行自动化测试

```bash
pytest -v
```
