const I18N = {
  en: {
    subtitle: "Nemotron-E4B Planner · Qwen2.5-VL Vision · MicroDuck 0.25.0",
    stop: "STOP",
    camera_title: "Robot POV Camera",
    camera_wait: "Waiting for frames…",
    camera_placeholder: "Waiting for camera stream…",
    camera_live: "Live · MJPEG",
    thinking: (sec) => `Thinking & executing… (${sec}s)`,
    sending_cmd: (label) => `⏳ Sending: ${label}…`,
    cmd_ok: (label) => `✅ ${label} sent`,
    cmd_err: (label, err) => `❌ ${label} failed: ${err}`,
    logs_title: "Live Logs",
    clear_logs: "Clear",
    manual_title: "Manual Control Pad",
    mode_limp: "💤 Limp",
    mode_held: "🧊 Hold",
    mode_walk: "🧍 Walk",
    mode_sit: "🪑 Sit",
    pad_move: "Drive Stick",
    pad_head: "Head Stick",
    dir_fwd: "FWD",
    dir_back: "BACK",
    dir_left: "L",
    dir_right: "R",
    dir_up: "UP",
    dir_down: "DOWN",
    mode_badge: (m) => `Mode: ${m}`,
    hint_move_ok: "Drag & hold to walk continuously",
    hint_move_lock: (m) => `Locked in ${m} — switch to Walk`,
    hint_head_ok: "Drag to aim head (🎯 to center)",
    hint_head_lock: (m) => `Locked in ${m} — switch to Walk or Sit`,
    hint_duckctl: "Paused while duckctl is active",
    tof_title: "8×8 ToF Depth",
    tof_offline: "ToF offline",
    tof_no_target: "No target",
    tof_nearest: (cm) => `Nearest: ${cm} cm`,
    native_title: "0.25.0 Native & Reflex",
    reflex_count: (n) => `Reflex: ${n}`,
    btn_reconnect: "🔄 Reconnect",
    reconnecting: "🔄 Reconnecting…",
    reconnect_ok: (ip) => `✅ Reconnected to ${ip}`,
    reconnect_err: (err) => `❌ Reconnect failed: ${err}`,
    btn_theremin: "🎵 Theremin",
    btn_flashlight: "🔦 Flashlight",
    btn_reflex: "✋ Hand Chirp",
    btn_padd: "🎮 Gamepad (padd)",
    btn_wake: "⚡ Wake (Init)",
    btn_stand: "🧍 Stand (Walk)",
    btn_hold: "🧊 Hold Pose",
    btn_sit: "🪑 Sit",
    btn_relax: "💤 Relax Motors",
    btn_quack: "🦆 Quack",
    btn_shake: "↔️ Shake Head",
    btn_greet: "👋 Greet",
    btn_duckctl: "🕹️ duckctl Console",
    btn_mock_hand: "🧪 Mock Hand Near",
    duckctl_opened: (url) => `Native duckctl console started at ${url} (DuckMind WebRTC paused to prevent disconnect).`,
    duckctl_external: (cmd) => `DuckMind WebRTC paused. Run \`${cmd}\` on your PC now, then click this button again to reconnect DuckMind.`,
    duckctl_closed: "Closed duckctl console and reconnected DuckMind.",
    on: "ON",
    off: "OFF",
    paused: "PAUSED",
    chat_title: "Agent Console",
    new_chat: "New Chat",
    new_chat_msg: "Started a new chat session.",
    welcome: "Hi! I'm DuckMind. Ask me to look around, shake my head, walk, or switch on theremin mode.",
    input_placeholder: "Tell DuckMind what to do (English or 中文)…",
    send: "Send",
    pill_robot: (connected, name) => `Robot: ${connected ? (name || "connected") : "disconnected"}`,
    pill_battery: (v) => `Battery: ${v}`,
    pill_posture: (p, g) => `Posture: ${p} · ${g}`,
    tool_activity: (n, names) => `Tool activity (${n}): ${names}`,
    stop_executed: (reason) => `STOP executed (${reason || "stopped"}).`,
    lang_btn: "中文",
    chips: {
      see: { label: "👀 What do you see?", prompt: "What do you see in front of you?" },
      around: { label: "🧭 Look around", prompt: "Look around and describe the room." },
      shake: { label: "🦆 Shake & Quack", prompt: "Shake your head and quack!" },
      walk: { label: "🐾 Walk 2s", prompt: "Walk forward for 2 seconds." },
      theremin: { label: "🎵 Theremin On", prompt: "Turn on theremin mode." },
      status: { label: "📊 Status", prompt: "What is your status?" },
    },
  },
  zh: {
    subtitle: "Nemotron-E4B 规划 · Qwen2.5-VL 视觉 · MicroDuck 0.25.0",
    stop: "急停 STOP",
    camera_title: "机器人第一视角",
    camera_wait: "等待画面…",
    camera_placeholder: "等待摄像头视频流…",
    camera_live: "实时 · MJPEG 流",
    thinking: (sec) => `模型思考与执行中… (${sec}s)`,
    sending_cmd: (label) => `⏳ 正在发送：${label}…`,
    cmd_ok: (label) => `✅ ${label} 已完成`,
    cmd_err: (label, err) => `❌ ${label} 失败：${err}`,
    logs_title: "实时日志",
    clear_logs: "清空",
    manual_title: "手动摇杆控制台（模式联动）",
    mode_limp: "💤 断电",
    mode_held: "🧊 保持姿态",
    mode_walk: "🧍 行走站立",
    mode_sit: "🪑 坐下",
    pad_move: "行走摇杆",
    pad_head: "头部摇杆",
    dir_fwd: "前",
    dir_back: "后",
    dir_left: "左",
    dir_right: "右",
    dir_up: "上",
    dir_down: "下",
    mode_badge: (m) => `当前模式: ${m}`,
    hint_move_ok: "拖动并按住可持续行走/转向，松手即停",
    hint_move_lock: (m) => `${m} 模式下锁定，请先切到「行走站立」`,
    hint_head_ok: "拖动实时控制头部朝向（点 🎯 回正）",
    hint_head_lock: (m) => `${m} 模式下锁定，请切到「行走站立」或「坐下」`,
    hint_duckctl: "duckctl 接管中，已锁定",
    tof_title: "8×8 ToF 深度图",
    tof_offline: "ToF 未连接",
    tof_no_target: "无目标",
    tof_nearest: (cm) => `最近: ${cm} cm`,
    native_title: "0.25.0 原生与反射",
    reflex_count: (n) => `反射触发: ${n}`,
    btn_reconnect: "🔄 重连",
    reconnecting: "🔄 重连中…",
    reconnect_ok: (ip) => `✅ 已重连至 ${ip}`,
    reconnect_err: (err) => `❌ 重连失败：${err}`,
    btn_theremin: "🎵 手距唱歌",
    btn_flashlight: "🔦 补光灯",
    btn_reflex: "✋ 手近秒叫",
    btn_padd: "🎮 手柄 (padd)",
    btn_wake: "⚡ 唤醒初始化",
    btn_stand: "🧍 站立 (Walk)",
    btn_hold: "🧊 保持姿态",
    btn_sit: "🪑 坐下",
    btn_relax: "💤 放松断电",
    btn_quack: "🦆 呱呱叫",
    btn_shake: "↔️ 摇头",
    btn_greet: "👋 打招呼",
    btn_duckctl: "🕹️ 原生控制台",
    btn_mock_hand: "🧪 模拟手靠近",
    duckctl_opened: (url) => `已启动 duckctl 原生控制台：${url}（已自动暂停 DuckMind 连接以防断连）。`,
    duckctl_external: (cmd) => `已暂停 DuckMind 连接释放鸭子！现在可在你电脑终端运行：${cmd}（用完再点此按钮自动重连 DuckMind）。`,
    duckctl_closed: "已关闭 duckctl 原生控制台，并自动重连 DuckMind。",
    on: "开",
    off: "关",
    paused: "已暂停",
    chat_title: "智能体控制台",
    new_chat: "新对话",
    new_chat_msg: "已开启新的对话会话。",
    welcome: "你好！我是 DuckMind。你可以让我环顾四周、摇头、走路，或者开启手距唱歌（Theremin）模式。",
    input_placeholder: "输入指令控制鸭子（支持英文或中文）…",
    send: "发送",
    pill_robot: (connected, name) => `机器人: ${connected ? (name || "已连接") : "未连接"}`,
    pill_battery: (v) => `电量: ${v}`,
    pill_posture: (p, g) => `姿态: ${p} · ${g}`,
    tool_activity: (n, names) => `工具调用 (${n}): ${names}`,
    stop_executed: (reason) => `已执行急停 (${reason || "已停止"})。`,
    lang_btn: "EN",
    chips: {
      see: { label: "👀 前面有什么？", prompt: "What do you see in front of you?" },
      around: { label: "🧭 环顾四周", prompt: "Look around and describe the room." },
      shake: { label: "🦆 摇头并叫一声", prompt: "Shake your head and quack!" },
      walk: { label: "🐾 往前走 2 秒", prompt: "Walk forward for 2 seconds." },
      theremin: { label: "🎵 开启手距唱歌", prompt: "Turn on theremin mode." },
      status: { label: "📊 查询状态", prompt: "What is your status?" },
    },
  },
};

function detectInitialLang() {
  const saved = localStorage.getItem("duckmind_lang");
  if (saved === "zh" || saved === "en") return saved;
  return (navigator.language || "").toLowerCase().startsWith("zh") ? "zh" : "en";
}

const state = {
  lang: detectInitialLang(),
  modes: { theremin: false, flashlight: false, reflex: false, padd: null, duckctl: false },
  controlMode: "offline",
  mockHand: false,
  busy: false,
  frameCount: 0,
  lastFpsAt: performance.now(),
  lastStatus: null,
};

const el = (id) => document.getElementById(id);
const t = () => I18N[state.lang];

function applyLanguage() {
  const dict = t();
  document.documentElement.lang = state.lang;
  document.querySelectorAll("[data-i18n]").forEach((node) => {
    const key = node.dataset.i18n;
    if (typeof dict[key] === "string") node.textContent = dict[key];
  });
  el("chat-input").placeholder = dict.input_placeholder;
  el("btn-lang").textContent = dict.lang_btn;

  document.querySelectorAll("#quick-chips .chip").forEach((chip) => {
    const info = dict.chips[chip.dataset.chip];
    if (info) {
      chip.textContent = info.label;
      chip.dataset.prompt = info.prompt;
    }
  });

  if (state.lastStatus) {
    renderStatus(state.lastStatus);
  }
}

function initTofGrid() {
  const grid = el("tof-grid");
  grid.innerHTML = "";
  for (let i = 0; i < 64; i++) {
    const cell = document.createElement("div");
    cell.className = "tof-cell";
    cell.textContent = "--";
    grid.appendChild(cell);
  }
}

function tofColor(m) {
  if (m === null || m === undefined) return "#1b2538";
  if (m < 0.22) return "#dc2626";
  if (m < 0.45) return "#ea580c";
  if (m < 0.90) return "#ca8a04";
  return "#15803d";
}

function renderTof(tof) {
  const dict = t();
  const cells = el("tof-grid").children;
  if (!tof || !tof.available || !Array.isArray(tof.zones) || tof.zones.length !== 64) {
    el("tof-nearest").textContent = dict.tof_offline;
    return;
  }
  const nearest = tof.nearest_m;
  el("tof-nearest").textContent = nearest != null ? dict.tof_nearest((nearest * 100).toFixed(0)) : dict.tof_no_target;
  for (let i = 0; i < 64; i++) {
    const z = tof.zones[i];
    const d = z && z.kind === "range" ? z.distance_m : null;
    cells[i].style.background = tofColor(d);
    cells[i].textContent = d != null ? Math.round(d * 100) : "·";
  }
}

function setPill(id, text, ok) {
  const p = el(id);
  p.textContent = text;
  p.classList.remove("ok", "err");
  if (ok === true) p.classList.add("ok");
  if (ok === false) p.classList.add("err");
}

function updateToggleButtons(robot, reflex, duckctl, isMock) {
  const dict = t();
  const nm = robot.native_modes || {};
  state.modes.theremin = !!nm.theremin;
  state.modes.flashlight = !!nm.flashlight;
  state.modes.reflex = !!(reflex && reflex.enabled);
  state.modes.padd = robot.padd_enabled;
  state.modes.duckctl = !!(duckctl && duckctl.running);

  const setBtn = (id, label, active) => {
    const b = el(id);
    b.textContent = `${label}: ${active ? dict.on : dict.off}`;
    b.classList.toggle("active", !!active);
  };
  setBtn("btn-theremin", dict.btn_theremin, state.modes.theremin);
  setBtn("btn-flashlight", dict.btn_flashlight, state.modes.flashlight);
  setBtn("btn-reflex", dict.btn_reflex, state.modes.reflex);
  setBtn("btn-duckctl", dict.btn_duckctl, state.modes.duckctl);

  const paddBtn = el("btn-padd");
  const paddState = state.modes.padd === null ? "--" : (state.modes.padd ? dict.on : dict.paused);
  paddBtn.textContent = `${dict.btn_padd}: ${paddState}`;
  paddBtn.classList.toggle("active", state.modes.padd === true);

  el("reflex-count").textContent = dict.reflex_count(reflex ? reflex.trigger_count : 0);

  if (isMock) {
    const mh = el("btn-mock-hand");
    mh.classList.remove("hidden");
    state.mockHand = !!robot.hand_near;
    mh.textContent = `${dict.btn_mock_hand}: ${state.mockHand ? dict.on : dict.off}`;
    mh.classList.toggle("active", state.mockHand);
  }
}

function updateManualPad(robot, duckctl) {
  const dict = t();
  const connected = !!robot.connected;
  const duckctlOn = !!(duckctl && duckctl.running);
  const mode = connected ? (robot.control_mode || "walk") : "offline";
  state.controlMode = mode;

  el("manual-mode-badge").textContent = dict.mode_badge(mode);
  el("head-gaze-badge").textContent = robot.gaze || "center";

  document.querySelectorAll("#mode-bar .mode-pill").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.target === mode);
    btn.disabled = !connected || duckctlOn;
  });

  const canMove = connected && !duckctlOn && mode === "walk";
  const canHead = connected && !duckctlOn && (mode === "walk" || mode === "sit");

  const joyMove = el("joy-move");
  const joyHead = el("joy-head");
  joyMove.classList.toggle("disabled", !canMove);
  joyHead.classList.toggle("disabled", !canHead);
  el("btn-head-center").disabled = !canHead;

  if (!canMove && state.moveStickCancel) state.moveStickCancel();
  if (!canHead && state.headStickCancel) state.headStickCancel();

  if (duckctlOn) {
    el("hint-move").textContent = dict.hint_duckctl;
    el("hint-head").textContent = dict.hint_duckctl;
  } else {
    el("hint-move").textContent = canMove ? dict.hint_move_ok : dict.hint_move_lock(mode);
    el("hint-head").textContent = canHead ? dict.hint_head_ok : dict.hint_head_lock(mode);
  }
}

function renderStatus(data) {
  const dict = t();
  const r = data.robot || {};
  const m = data.models || {};
  const rc = data.reconnect || {};
  const duckctlOn = !!(data.duckctl && data.duckctl.running);
  setPill("pill-robot", dict.pill_robot(!!r.connected, r.name), !!r.connected);
  const ipInput = el("duck-ip-input");
  if (ipInput && document.activeElement !== ipInput && r.duck_ip) {
    ipInput.value = r.duck_ip;
  }
  const rcBtn = el("btn-reconnect");
  if (rcBtn) {
    const busy = !!rc.reconnecting || rcBtn.classList.contains("loading");
    rcBtn.textContent = busy ? dict.reconnecting : dict.btn_reconnect;
    rcBtn.disabled = duckctlOn || rcBtn.classList.contains("loading");
    rcBtn.classList.toggle("disconnected", !r.connected && !duckctlOn);
    if (!r.connected && rc.next_retry_s != null && !duckctlOn) {
      rcBtn.title = `Auto-retry in ${rc.next_retry_s}s`;
    } else if (r.error) {
      rcBtn.title = r.error;
    } else {
      rcBtn.title = dict.btn_reconnect;
    }
  }
  setPill("pill-llm", `LLM: ${m.llm?.model || "?"} ${m.llm?.ready ? "✓" : "✗"}`, !!m.llm?.ready);
  setPill("pill-vlm", `VLM: ${m.vlm?.model || "off"} ${m.vlm?.ready ? "✓" : "✗"}`, m.vlm?.enabled ? !!m.vlm?.ready : null);
  setPill("pill-battery", dict.pill_battery(r.battery_percent != null ? r.battery_percent.toFixed(0) + "%" : "--"), null);
  setPill("pill-posture", dict.pill_posture(r.control_mode || r.policy || r.posture || "--", r.gaze || "--"), null);
  renderTof(r.tof);
  updateToggleButtons(r, data.reflex, data.duckctl, data.mock);
  updateManualPad(r, data.duckctl);
}

async function pollLogs() {
  try {
    const res = await fetch("/api/logs?limit=80");
    if (!res.ok) return;
    const data = await res.json();
    const box = el("log-box");
    const entries = data.entries || [];
    const atBottom = box.scrollHeight - box.scrollTop - box.clientHeight < 28;
    box.innerHTML = "";
    for (const item of entries) {
      const line = document.createElement("div");
      line.className = `log-line ${item.level || "INFO"}`;
      const ts = document.createElement("span");
      ts.className = "log-ts";
      ts.textContent = item.time || "";
      const src = document.createElement("span");
      src.className = "log-src";
      src.textContent = `[${item.logger || "app"}]`;
      const msg = document.createElement("span");
      msg.textContent = item.message || "";
      line.append(ts, src, msg);
      box.appendChild(line);
    }
    if (atBottom) box.scrollTop = box.scrollHeight;
  } catch (_) {}
}

async function pollStatus() {
  try {
    const res = await fetch("/api/status");
    const data = await res.json();
    state.lastStatus = data;
    renderStatus(data);
  } catch (_) {}
}

async function sendHeartbeat() {
  try {
    await fetch("/api/heartbeat", { method: "POST" });
  } catch (_) {}
}

function showToast(text, kind = "info", ttlMs = 2600) {
  const container = el("toast-container");
  if (!container) return;
  const node = document.createElement("div");
  node.className = `toast ${kind}`;
  node.textContent = text;
  container.appendChild(node);
  setTimeout(() => {
    node.remove();
  }, ttlMs);
}

function startCameraStream() {
  const img = el("camera-img");
  const placeholder = el("camera-placeholder");
  let retryTimer = null;

  const connect = () => {
    img.src = `/api/camera/stream?t=${Date.now()}`;
  };

  img.onload = () => {
    img.classList.add("live");
    placeholder.style.display = "none";
    el("camera-meta").textContent = t().camera_live;
  };
  img.onerror = () => {
    img.classList.remove("live");
    placeholder.style.display = "flex";
    el("camera-meta").textContent = t().camera_wait;
    if (!retryTimer) {
      retryTimer = setTimeout(() => {
        retryTimer = null;
        connect();
      }, 1200);
    }
  };
  connect();
}

function appendMessage(role, text, toolEvents = []) {
  const log = el("chat-log");
  const wrap = document.createElement("div");
  wrap.className = `msg ${role}`;

  const bubble = document.createElement("div");
  bubble.className = "bubble";
  bubble.textContent = text;
  wrap.appendChild(bubble);

  if (toolEvents && toolEvents.length > 0) {
    const details = document.createElement("details");
    details.className = "tools";
    const summary = document.createElement("summary");
    summary.textContent = t().tool_activity(toolEvents.length, toolEvents.map((e) => e.name).join(", "));
    details.appendChild(summary);
    const pre = document.createElement("pre");
    pre.textContent = JSON.stringify(toolEvents, null, 2);
    details.appendChild(pre);
    wrap.appendChild(details);
  }

  log.appendChild(wrap);
  log.scrollTop = log.scrollHeight;
}

async function sendPrompt(message) {
  const text = message.trim();
  if (!text || state.busy) return;
  state.busy = true;
  el("btn-send").disabled = true;
  appendMessage("user", text);

  // Live thinking indicator with elapsed timer
  const log = el("chat-log");
  const pendingWrap = document.createElement("div");
  pendingWrap.className = "msg assistant";
  const pendingBubble = document.createElement("div");
  pendingBubble.className = "bubble thinking-bubble";
  const spinner = document.createElement("span");
  spinner.className = "spinner";
  const label = document.createElement("span");
  const startedAt = performance.now();
  label.textContent = t().thinking("0.0");
  pendingBubble.appendChild(spinner);
  pendingBubble.appendChild(label);
  pendingWrap.appendChild(pendingBubble);
  log.appendChild(pendingWrap);
  log.scrollTop = log.scrollHeight;

  const timer = setInterval(() => {
    const sec = ((performance.now() - startedAt) / 1000).toFixed(1);
    label.textContent = t().thinking(sec);
  }, 200);

  try {
    const res = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message: text }),
    });
    const data = await res.json();
    clearInterval(timer);
    pendingWrap.remove();
    if (!res.ok) {
      const msg = data.detail || res.statusText;
      appendMessage("assistant", `Error: ${msg}`);
      showToast(t().cmd_err("Chat", msg), "err", 4000);
    } else {
      appendMessage("assistant", data.reply, data.tool_events);
    }
  } catch (err) {
    clearInterval(timer);
    pendingWrap.remove();
    appendMessage("assistant", `Request failed: ${err.message}`);
    showToast(t().cmd_err("Chat", err.message), "err", 4000);
  } finally {
    state.busy = false;
    el("btn-send").disabled = false;
    pollStatus();
  }
}

async function withButtonFeedback(btnId, displayLabel, fn) {
  const btn = el(btnId);
  if (btn) {
    btn.classList.add("loading");
    btn.disabled = true;
  }
  showToast(t().sending_cmd(displayLabel), "info", 1600);
  try {
    await fn();
    showToast(t().cmd_ok(displayLabel), "ok", 2200);
  } catch (err) {
    showToast(t().cmd_err(displayLabel, err.message), "err", 4500);
    appendMessage("assistant", `${displayLabel} error: ${err.message}`);
  } finally {
    if (btn) {
      btn.classList.remove("loading");
      btn.disabled = false;
    }
    pollStatus();
  }
}

async function toggleMode(mode, enabled, btnId, displayLabel) {
  await withButtonFeedback(btnId, displayLabel, async () => {
    const res = await fetch("/api/mode", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ mode, enabled }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || res.statusText);
  });
}

async function quickAction(action, btnId, displayLabel, durationSeconds = null) {
  await withButtonFeedback(btnId, displayLabel, async () => {
    const body = { action };
    if (durationSeconds != null) body.duration_seconds = durationSeconds;
    const res = await fetch("/api/action", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || res.statusText);
  });
}

window.addEventListener("DOMContentLoaded", () => {
  initTofGrid();
  applyLanguage();

  el("btn-lang").addEventListener("click", () => {
    state.lang = state.lang === "zh" ? "en" : "zh";
    localStorage.setItem("duckmind_lang", state.lang);
    applyLanguage();
  });

  el("chat-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const input = el("chat-input");
    const val = input.value;
    input.value = "";
    sendPrompt(val);
  });

  document.querySelectorAll("#quick-chips .chip").forEach((chip) => {
    chip.addEventListener("click", () => sendPrompt(chip.dataset.prompt));
  });

  el("btn-stop").addEventListener("click", async () => {
    await withButtonFeedback("btn-stop", t().stop, async () => {
      const res = await fetch("/api/stop", { method: "POST" });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || res.statusText);
      appendMessage("assistant", t().stop_executed(data.reason));
    });
  });

  el("btn-reset").addEventListener("click", async () => {
    await fetch("/api/chat/reset", { method: "POST" });
    el("chat-log").innerHTML = "";
    appendMessage("assistant", t().new_chat_msg);
  });

  el("btn-reconnect").addEventListener("click", async () => {
    const btn = el("btn-reconnect");
    const ipVal = (el("duck-ip-input").value || "").trim();
    btn.classList.add("loading");
    btn.disabled = true;
    btn.textContent = t().reconnecting;
    showToast(t().reconnecting, "info", 1800);
    try {
      const body = ipVal && ipVal !== "mock://local" ? { duck_ip: ipVal } : {};
      const res = await fetch("/api/robot/reconnect", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || res.statusText);
      if (data.connected) {
        showToast(t().reconnect_ok(data.duck_ip || ipVal), "ok", 2500);
      } else {
        showToast(t().reconnect_err(data.error || "still disconnected"), "err", 4500);
      }
    } catch (err) {
      showToast(t().reconnect_err(err.message), "err", 4500);
    } finally {
      btn.classList.remove("loading");
      btn.disabled = false;
      pollStatus();
    }
  });

  el("btn-theremin").addEventListener("click", () => toggleMode("theremin", !state.modes.theremin, "btn-theremin", t().btn_theremin));
  el("btn-flashlight").addEventListener("click", () => toggleMode("flashlight", !state.modes.flashlight, "btn-flashlight", t().btn_flashlight));
  el("btn-reflex").addEventListener("click", () => toggleMode("reflex", !state.modes.reflex, "btn-reflex", t().btn_reflex));
  el("btn-padd").addEventListener("click", () => toggleMode("padd", !(state.modes.padd === true), "btn-padd", t().btn_padd));

  el("btn-wake").addEventListener("click", () => quickAction("wake", "btn-wake", t().btn_wake));
  el("btn-stand").addEventListener("click", () => quickAction("stand", "btn-stand", t().btn_stand));
  el("btn-hold").addEventListener("click", () => quickAction("hold", "btn-hold", t().btn_hold));
  el("btn-sit").addEventListener("click", () => quickAction("sit", "btn-sit", t().btn_sit));
  el("btn-relax").addEventListener("click", () => quickAction("relax", "btn-relax", t().btn_relax));
  el("btn-quack").addEventListener("click", () => toggleMode("quack", true, "btn-quack", t().btn_quack));
  el("btn-shake").addEventListener("click", () => quickAction("shake_head", "btn-shake", t().btn_shake));
  el("btn-greet").addEventListener("click", () => quickAction("greet", "btn-greet", t().btn_greet));

  el("btn-duckctl").addEventListener("click", async () => {
    const opening = !state.modes.duckctl;
    await withButtonFeedback("btn-duckctl", t().btn_duckctl, async () => {
      const res = await fetch(opening ? "/api/duckctl/open" : "/api/duckctl/close", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: "{}",
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || res.statusText);
      if (opening) {
        if (data.external) {
          appendMessage("assistant", t().duckctl_external(data.command || "duckctl --name duck-86c4 open"));
        } else {
          appendMessage("assistant", t().duckctl_opened(data.url || "(started)"));
          if (data.url) window.open(data.url, "_blank", "noopener");
        }
      } else {
        appendMessage("assistant", t().duckctl_closed);
      }
    });
  });

  el("btn-mock-hand").addEventListener("click", async () => {
    await fetch("/api/mock/hand", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ near: !state.mockHand }),
    });
    pollStatus();
  });

  el("btn-clear-logs").addEventListener("click", async () => {
    await fetch("/api/logs/clear", { method: "POST" });
    el("log-box").innerHTML = "";
  });

  // Mode switcher bar
  el("mode-limp").addEventListener("click", () => quickAction("relax", "mode-limp", t().mode_limp));
  el("mode-held").addEventListener("click", () => {
    const act = state.controlMode === "limp" ? "wake" : "hold";
    quickAction(act, "mode-held", t().mode_held);
  });
  el("mode-walk").addEventListener("click", () => quickAction("stand", "mode-walk", t().mode_walk));
  el("mode-sit").addEventListener("click", () => quickAction("sit", "mode-sit", t().mode_sit));

  // Virtual analog joystick helper (mouse + touch via Pointer Events)
  function bindJoystick(padId, knobId, { onAxis, onRelease, continuousMs = 0 }) {
    const pad = el(padId);
    const knob = el(knobId);
    let activePointer = null;
    let axisX = 0;
    let axisY = 0;
    let timer = null;
    let lastSentAt = 0;

    const maxRadius = () => (pad.clientWidth - knob.offsetWidth) / 2;

    const setKnob = (nx, ny) => {
      const r = maxRadius();
      knob.style.transform = `translate(${(nx * r).toFixed(1)}px, ${(-ny * r).toFixed(1)}px)`;
    };

    const updateFromEvent = (e) => {
      const rect = pad.getBoundingClientRect();
      const cx = rect.left + rect.width / 2;
      const cy = rect.top + rect.height / 2;
      const r = Math.max(1, maxRadius());
      let dx = e.clientX - cx;
      let dy = e.clientY - cy;
      const dist = Math.hypot(dx, dy);
      if (dist > r) {
        dx = (dx / dist) * r;
        dy = (dy / dist) * r;
      }
      axisX = Math.max(-1, Math.min(1, dx / r));
      axisY = Math.max(-1, Math.min(1, -dy / r));
      setKnob(axisX, axisY);
    };

    const stopDrag = (notify = true) => {
      if (activePointer === null && !timer) return;
      activePointer = null;
      if (timer) {
        clearInterval(timer);
        timer = null;
      }
      axisX = 0;
      axisY = 0;
      pad.classList.remove("dragging");
      setKnob(0, 0);
      if (notify && onRelease) onRelease();
    };

    pad.addEventListener("pointerdown", (e) => {
      if (pad.classList.contains("disabled")) return;
      e.preventDefault();
      activePointer = e.pointerId;
      pad.setPointerCapture(e.pointerId);
      pad.classList.add("dragging");
      updateFromEvent(e);
      onAxis(axisX, axisY);
      lastSentAt = performance.now();
      if (continuousMs > 0) {
        if (timer) clearInterval(timer);
        timer = setInterval(() => {
          if (activePointer !== null) onAxis(axisX, axisY);
        }, continuousMs);
      }
    });

    pad.addEventListener("pointermove", (e) => {
      if (activePointer !== e.pointerId) return;
      e.preventDefault();
      updateFromEvent(e);
      const now = performance.now();
      if (now - lastSentAt >= 85) {
        lastSentAt = now;
        onAxis(axisX, axisY);
      }
    });

    const endHandler = (e) => {
      if (activePointer !== e.pointerId) return;
      stopDrag(true);
    };
    pad.addEventListener("pointerup", endHandler);
    pad.addEventListener("pointercancel", endHandler);
    window.addEventListener("blur", () => stopDrag(true));

    return () => stopDrag(true);
  }

  let moveInFlight = false;
  state.moveStickCancel = bindJoystick("joy-move", "joy-move-knob", {
    continuousMs: 100,
    onAxis: async (x, y) => {
      el("move-stick-val").textContent = `${y.toFixed(2)}, ${x.toFixed(2)}`;
      if (moveInFlight) return;
      moveInFlight = true;
      try {
        const res = await fetch("/api/joystick/move", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ x, y }),
        });
        if (res.ok) {
          const data = await res.json();
          el("move-stick-val").textContent = data.braked
            ? "BRAKE!"
            : `v:${data.vx.toFixed(2)} ω:${data.vyaw.toFixed(2)}`;
        }
      } catch (_) {
      } finally {
        moveInFlight = false;
      }
    },
    onRelease: async () => {
      el("move-stick-val").textContent = "0.00, 0.00";
      try {
        await fetch("/api/joystick/stop", { method: "POST" });
      } catch (_) {}
    },
  });

  let headInFlight = false;
  state.headStickCancel = bindJoystick("joy-head", "joy-head-knob", {
    continuousMs: 0,
    onAxis: async (x, y) => {
      if (headInFlight) return;
      headInFlight = true;
      try {
        const res = await fetch("/api/joystick/head", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ x, y }),
        });
        if (res.ok) {
          const data = await res.json();
          if (data.gaze) el("head-gaze-badge").textContent = data.gaze;
        }
      } catch (_) {
      } finally {
        headInFlight = false;
      }
    },
    onRelease: () => {},
  });

  el("btn-head-center").addEventListener("click", async () => {
    try {
      const res = await fetch("/api/joystick/head", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ x: 0, y: 0 }),
      });
      if (res.ok) el("head-gaze-badge").textContent = "center";
    } catch (_) {}
  });

  sendHeartbeat();
  pollStatus();
  pollLogs();
  startCameraStream();
  setInterval(sendHeartbeat, 1000);
  setInterval(pollStatus, 800);
  setInterval(pollLogs, 1200);
});
