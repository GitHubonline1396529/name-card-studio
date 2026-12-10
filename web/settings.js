/* App settings: write config/app.yaml while preserving comments and extra keys. */

import { $, api, esc, toast } from "./shared.js";

const MODE_HINTS = {
  local: "启动后默认拒绝局域网请求，可在下方开启广播。",
  proxy: "只监听 127.0.0.1，由 Caddy 或隧道对外提供 HTTPS。",
};

const state = {
  bound: false,
  loading: false,
  canEditNetwork: false,
  savedMode: "local",
  savedPort: 8765,
  runtime: {},
  broadcast: {},
};

function setValue(id, value) {
  const el = $(id);
  if (el) {
    el.value = value ?? "";
  }
}

function setChecked(id, value) {
  const el = $(id);
  if (el) {
    el.checked = Boolean(value);
  }
}

function currentMode() {
  return (
    document.querySelector('input[name="st-web-mode"]:checked')?.value ||
    "local"
  );
}

function setMode(mode) {
  const value = mode === "proxy" ? "proxy" : "local";
  document.querySelectorAll('input[name="st-web-mode"]').forEach((radio) => {
    radio.checked = radio.value === value;
  });
}

function fill(settings) {
  const web = settings.web || {};
  const prompts = settings.prompts || {};
  const extraction = settings.extraction || {};
  const auth = settings.auth || {};
  const upload = settings.upload || {};
  setMode(web.mode || "local");
  setValue("#st-web-port", web.port);
  setValue("#st-web-theme", web.theme || "auto");
  setChecked("#st-web-auto-open", web.auto_open);
  setValue("#st-prompts-language", prompts.language);
  setValue("#st-extraction-language", extraction.preferred_language || "");
  setValue("#st-auth-ttl", auth.session_ttl_hours);
  setValue("#st-auth-cookie", auth.cookie_name);
  setValue("#st-upload-max-side", upload.max_side ?? 2400);
  setValue("#st-upload-quality", upload.jpeg_quality ?? 0.85);
  state.savedMode = web.mode || "local";
  state.savedPort = Number(web.port || 8765);
}

function applyNetworkPermissions() {
  document.querySelectorAll('input[name="st-web-mode"]').forEach((radio) => {
    radio.disabled = !state.canEditNetwork;
  });
  $("#st-web-port").disabled = !state.canEditNetwork;
  const note = $("#st-network-readonly");
  if (state.canEditNetwork) {
    note.classList.add("hidden");
  } else {
    note.textContent =
      "只有超级管理员 su 可以修改访问方式、端口与局域网广播，当前为只读。";
    note.className = "notice";
    note.classList.remove("hidden");
  }
}

function restartCommand() {
  let command = "python main.py serve";
  if (state.savedPort !== 8765) {
    command += ` --port ${state.savedPort}`;
  }
  if (state.savedMode === "proxy") {
    command += " --mode proxy";
  }
  return command;
}

function renderRuntime(data) {
  const network = data.network || {};
  const runtime = data.runtime || {};
  state.runtime = runtime;
  const mode = network.mode || "local";
  let text = `已保存访问方式：${MODE_HINTS[mode] || mode}`;
  if (runtime.host) {
    text += ` 当前进程监听 ${runtime.host}:${runtime.port}。`;
  }
  if (data.secure) {
    text += " 当前请求已通过 HTTPS。";
  }
  $("#st-network-note").textContent = text;

  const box = $("#st-restart");
  const portChanged = runtime.port && runtime.port !== network.port;
  const modeChanged = runtime.mode && runtime.mode !== network.mode;
  if (portChanged) {
    $("#st-restart-text").textContent =
      `端口已改为 ${network.port}，需要重启服务后生效。`;
    box.classList.remove("hidden");
  } else if (modeChanged) {
    $("#st-restart-text").textContent = "访问方式已更改，需要重启服务后生效。";
    box.classList.remove("hidden");
  } else {
    box.classList.add("hidden");
  }
}

function renderBroadcast(broadcast) {
  state.broadcast = broadcast || {};
  const info = state.broadcast;
  const note = $("#st-broadcast-note");
  const button = $("#btn-broadcast-toggle");
  if (!info.available) {
    note.textContent =
      "当前进程只监听回环地址（反向代理或自定义回环地址），无法从页面开启局域网广播。";
    button.textContent = "不可用";
    button.disabled = true;
  } else if (!info.can_toggle) {
    note.textContent = "已通过自定义监听地址对外提供，不能从页面关闭广播。";
    button.textContent = "自定义监听";
    button.disabled = true;
  } else if (info.enabled) {
    note.textContent = `已广播到局域网（${info.host}:${info.port}），手机与同事可访问；使用明文 HTTP。`;
    button.textContent = "停止广播";
    button.disabled = false;
  } else {
    note.textContent =
      "局域网广播已关闭，本机仍可访问；开启后手机与同事才能访问。";
    button.textContent = "开启广播";
    button.disabled = false;
  }
  if (!state.canEditNetwork && info.available) {
    button.disabled = true;
  }
  updateShareVisibility();
}

function updateShareVisibility() {
  const panel = $("#st-share");
  if (!state.broadcast?.available) {
    panel.classList.add("hidden");
    return;
  }
  panel.classList.remove("hidden");
  if (state.broadcast.enabled) {
    refreshShare();
  } else {
    $("#st-share-body").innerHTML =
      '<p class="muted">局域网广播已关闭。开启后可使用地址与二维码。</p>';
  }
}

function shareHtml(info) {
  const urls = info.urls || [];
  if (!urls.length) {
    return '<p class="muted">没有检测到内网 IPv4 地址。请确认电脑已连接 Wi-Fi 或网线。</p>';
  }
  const rows = urls
    .map(
      (url, index) => `
    <div class="share-row">
      <code>${esc(url)}</code>
      <button class="btn ghost share-copy" type="button" data-url="${esc(url)}">复制</button>
      ${index === 0 ? '<button class="btn ghost share-qr" type="button" data-url="' + esc(url) + '">二维码</button>' : ""}
    </div>`
    )
    .join("");
  return `${rows}
    <img id="st-share-qr" class="share-qr-image hidden" alt="局域网访问二维码">
    <ul class="share-tips">
      <li>手机与电脑必须在同一 Wi-Fi；公司网络若开启 AP 隔离，手机将无法访问。</li>
      <li>Windows 首次绑定 0.0.0.0 会弹出防火墙提示，请允许「专用网络」。</li>
      <li>电脑休眠或 DHCP 地址变化后二维码会失效，重新打开本页即可刷新。</li>
    </ul>`;
}

async function refreshShare() {
  const panel = $("#st-share");
  const body = $("#st-share-body");
  try {
    const info = await api("/api/settings/network/share");
    body.innerHTML = shareHtml(info);
    panel.classList.remove("hidden");
    body.querySelectorAll(".share-copy").forEach((button) => {
      button.addEventListener("click", async () => {
        try {
          await navigator.clipboard.writeText(button.dataset.url);
          toast("地址已复制", "ok");
        } catch (_) {
          toast("复制失败，请手动选择地址", "err");
        }
      });
    });
    body.querySelectorAll(".share-qr").forEach((button) => {
      button.addEventListener("click", () => {
        const image = $("#st-share-qr");
        image.src = `/api/settings/network/qr?url=${encodeURIComponent(button.dataset.url)}`;
        image.classList.remove("hidden");
      });
    });
  } catch (err) {
    body.innerHTML = `<p class="form-error">读取局域网地址失败：${esc(err.message)}</p>`;
    panel.classList.remove("hidden");
  }
}

function payload() {
  return {
    web: {
      auto_open: $("#st-web-auto-open").checked,
      theme: $("#st-web-theme").value,
    },
    prompts: {
      language: $("#st-prompts-language").value.trim(),
    },
    extraction: {
      preferred_language: $("#st-extraction-language").value,
    },
    auth: {
      session_ttl_hours: Number($("#st-auth-ttl").value),
      cookie_name: $("#st-auth-cookie").value.trim(),
    },
    upload: {
      max_side: Number($("#st-upload-max-side").value),
      jpeg_quality: Number($("#st-upload-quality").value),
    },
  };
}

function networkPayload() {
  return {
    mode: currentMode(),
    port: Number($("#st-web-port").value),
  };
}

function showStatus(message, kind = "") {
  const el = $("#settings-status");
  el.textContent = message;
  el.className = `notice ${kind}`.trim();
  el.classList.remove("hidden");
}

/**
 * Load app settings and repaint the form and runtime panels.
 *
 * @returns {Promise<void>} Resolves after the view is updated.
 */
export async function refreshSettingsView() {
  if (state.loading) {
    return;
  }
  state.loading = true;
  try {
    const data = await api("/api/settings/app");
    state.canEditNetwork = Boolean(data.network?.can_edit);
    fill(data.settings || {});
    applyNetworkPermissions();
    renderRuntime(data);
    renderBroadcast(data.broadcast);
    $("#settings-status")?.classList.add("hidden");
  } catch (err) {
    showStatus(`读取配置失败：${err.message}`, "err");
  } finally {
    state.loading = false;
  }
}

async function toggleBroadcast() {
  const info = state.broadcast || {};
  if (!state.canEditNetwork || !info.available || !info.can_toggle) {
    return;
  }
  const enabling = !info.enabled;
  if (
    !enabling &&
    !window.confirm("停止后局域网设备会立即断开，确定继续吗？")
  ) {
    return;
  }
  const button = $("#btn-broadcast-toggle");
  button.disabled = true;
  try {
    const data = await api("/api/settings/broadcast", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ enabled: enabling }),
    });
    renderBroadcast(data.broadcast);
    showStatus(
      enabling
        ? "已开启局域网广播。"
        : "已停止局域网广播；局域网设备现在会被拒绝，本机仍可恢复。",
      "ok"
    );
    toast(enabling ? "已开启局域网广播" : "已停止局域网广播", "ok");
  } catch (err) {
    showStatus(`切换广播失败：${err.message}`, "err");
    toast(`切换广播失败：${err.message}`, "err");
    if (state.broadcast?.can_toggle) {
      button.disabled = false;
    }
  }
}

async function copyRestartCommand() {
  try {
    await navigator.clipboard.writeText(restartCommand());
    toast("重启命令已复制", "ok");
  } catch (_) {
    toast(`请手动执行：${restartCommand()}`, "err");
  }
}

async function save(event) {
  event.preventDefault();
  const button = $("#btn-settings-save");
  button.disabled = true;
  try {
    await api("/api/settings/app", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload()),
    });
    let restart = false;
    const mode = currentMode();
    const port = Number($("#st-web-port").value);
    const changed = mode !== state.savedMode || port !== state.savedPort;
    if (state.canEditNetwork && changed) {
      const network = await api("/api/settings/network", {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(networkPayload()),
      });
      restart = Boolean(network.restart_required);
      state.savedMode = mode;
      state.savedPort = port;
    }
    await refreshSettingsView();
    showStatus(
      restart
        ? "配置已保存。端口修改需要重启服务，复制下方命令后到终端重新运行。"
        : "配置已保存。",
      "ok"
    );
    toast("配置已保存", "ok");
  } catch (err) {
    showStatus(`保存失败：${err.message}`, "err");
    toast(`保存失败：${err.message}`, "err");
  } finally {
    button.disabled = false;
  }
}

/**
 * Bind the app settings form once.
 *
 * @returns {void}
 */
export function initSettingsView() {
  if (state.bound) {
    return;
  }
  state.bound = true;
  $("#settings-form").addEventListener("submit", save);
  $("#btn-settings-refresh").addEventListener("click", refreshSettingsView);
  $("#btn-share-refresh").addEventListener("click", refreshShare);
  $("#btn-broadcast-toggle").addEventListener("click", toggleBroadcast);
  $("#btn-restart-copy").addEventListener("click", copyRestartCommand);
}
