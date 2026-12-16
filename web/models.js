/* Model settings: provider list, editor, model picker and local server control. */

import { $, api, esc, toast } from "./shared.js";

const TYPE_LABELS = {
  openai: "云端",
  llama_cpp: "本地",
};

const KEY_LABELS = {
  none: "未设置密钥",
  plain: "明文密钥",
  encrypted: "已加密",
};

const HEALTH_LABELS = {
  ok: "可用",
  fail: "不可用",
  unknown: "未检测",
};

const LOCAL_STATES = {
  running: ["ok", "运行中"],
  external: ["ok", "外部进程"],
  starting: ["unknown", "启动中"],
  stopped: ["unknown", "未运行"],
  not_installed: ["fail", "未安装"],
  not_configured: ["fail", "未配置模型"],
  failed: ["fail", "启动失败"],
};

const state = {
  providers: [],
  encryption: { available: false, scheme: "none" },
  presets: [],
  catalog: { llama_server: {}, models: [], servers: {} },
  selectedId: null,
  formMode: "empty",
  formType: "openai",
  pendingKey: "",
  snapshot: "",
  modelOptions: [],
  localOptions: [],
  localServed: [],
  bound: false,
  fastTimer: null,
  readOnly: false,
};

function value(id) {
  return $(id)?.value?.trim() ?? "";
}

function checked(id) {
  return Boolean($(id)?.checked);
}

function setValue(id, next) {
  const el = $(id);
  if (el) {
    el.value = next ?? "";
  }
}

function isLocalType(type) {
  return type === "llama_cpp";
}

function currentProvider() {
  return state.providers.find((item) => item.id === state.selectedId) || null;
}

function normalizePath(text) {
  return String(text || "")
    .replace(/\\/g, "/")
    .toLowerCase();
}

function fmtSize(bytes) {
  const size = Number(bytes) || 0;
  if (size >= 1024 * 1024 * 1024) {
    return `${(size / 1024 / 1024 / 1024).toFixed(1)} GB`;
  }
  if (size >= 1024 * 1024) {
    return `${(size / 1024 / 1024).toFixed(0)} MB`;
  }
  return size ? `${Math.round(size / 1024)} KB` : "";
}

function healthFor(provider) {
  const health = provider.health || {};
  const local = state.catalog.servers?.[provider.id];
  if (provider.type === "llama_cpp" && local) {
    const localState = local.state || "stopped";
    const [kind, label] = LOCAL_STATES[localState] || ["unknown", localState];
    return { kind, label, detail: local.error || "" };
  }
  if (!health || health.detail === undefined) {
    return { kind: "unknown", label: HEALTH_LABELS.unknown, detail: "" };
  }
  return {
    kind: health.ok ? "ok" : "fail",
    label: health.ok ? HEALTH_LABELS.ok : HEALTH_LABELS.fail,
    detail: health.detail || "",
  };
}

function keyBadge(provider) {
  if (provider.type === "llama_cpp") {
    return "";
  }
  const mode = provider.key_mode || "none";
  return `<span class="key-badge ${esc(mode)}">${esc(
    KEY_LABELS[mode] || mode
  )}</span>`;
}

function rowTemplate(provider) {
  const health = healthFor(provider);
  const active = state.formMode === "edit" && state.selectedId === provider.id;
  const meta =
    provider.type === "llama_cpp"
      ? provider.model_path_display || "未配置模型文件"
      : `${provider.model || "未设置模型"} · ${provider.base_url || "未填写地址"}`;
  return `
    <article class="provider-row ${active ? "active" : ""} ${
      provider.enabled ? "" : "disabled"
    }" data-select="${provider.id}">
      <div class="provider-row-priority">
        <b>${provider.order}</b>
        ${
          state.readOnly
            ? ""
            : `<div class="provider-row-moves">
          <button type="button" class="icon-btn mini" data-move="up" data-id="${provider.id}" title="上移" aria-label="上移">↑</button>
          <button type="button" class="icon-btn mini" data-move="down" data-id="${provider.id}" title="下移" aria-label="下移">↓</button>
        </div>`
        }
      </div>
      <div class="provider-row-main">
        <div class="provider-row-top">
          <strong>${esc(provider.name)}</strong>
          <span class="health-dot ${health.kind}" title="${esc(health.detail || health.label)}"></span>
        </div>
        <div class="provider-row-meta">${esc(meta)}</div>
        <div class="provider-row-badges">
          <span class="type-badge">${esc(
            TYPE_LABELS[provider.type] || provider.type
          )}</span>
          ${keyBadge(provider)}
          ${provider.enabled ? "" : '<span class="type-badge">已禁用</span>'}
        </div>
      </div>
      <label class="switch${state.readOnly ? " hidden" : ""}" title="启用或禁用">
        <input type="checkbox" data-toggle="${provider.id}" ${
          provider.enabled ? "checked" : ""
        }>
        <span></span>
      </label>
    </article>
  `;
}

function renderList() {
  const list = $("#provider-list");
  const counter = $("#provider-count");
  if (counter) {
    counter.textContent = `共 ${state.providers.length} 个`;
  }
  const scrollTop = list.scrollTop;
  if (!state.providers.length) {
    list.innerHTML = `
      <div class="empty-provider">
        <h3>还没有 Provider</h3>
        <p>点右上角「新增 Provider」添加云端模型，或启用本地 llama.cpp。</p>
      </div>
    `;
    return;
  }
  list.innerHTML = state.providers.map(rowTemplate).join("");
  list.scrollTop = scrollTop;
}

function renderBanner() {
  const banner = $("#model-banner");
  if (!banner) {
    return;
  }
  if (state.readOnly) {
    banner.classList.remove("hidden");
    banner.innerHTML = `
      <div class="banner-row">
        <span class="muted">当前账号只能查看 Provider 列表，编辑、密钥与本地服务由管理员操作。</span>
      </div>
    `;
    return;
  }
  const plain = state.providers.filter(
    (item) => item.key_mode === "plain"
  ).length;
  if (!plain) {
    banner.innerHTML = "";
    banner.classList.add("hidden");
    return;
  }
  banner.classList.remove("hidden");
  const suffix = state.encryption.available
    ? "建议在编辑页加密。"
    : "当前环境无法加密，仍可使用明文。";
  banner.innerHTML = `
    <div class="banner-row">
      <span class="warn">检测到 ${plain} 个明文密钥，${suffix}</span>
    </div>
  `;
}

function showError(message) {
  const box = $("#pf-error");
  if (!box) {
    toast(message, "err");
    return;
  }
  box.textContent = message;
  box.classList.remove("hidden");
  box.scrollIntoView({ block: "nearest" });
}

function clearError() {
  const box = $("#pf-error");
  if (box) {
    box.classList.add("hidden");
  }
}

function pickerStatus(selector, text) {
  const el = $(selector);
  if (el) {
    el.textContent = text;
  }
}

function detailHead(provider, isNew) {
  const health = provider
    ? healthFor(provider)
    : { kind: "unknown", label: "未保存" };
  const keyMode = provider?.key_mode || "none";
  const keyLabel = state.pendingKey ? "待保存" : KEY_LABELS[keyMode] || keyMode;
  const keyClass = state.pendingKey ? "plain" : keyMode;
  return `
    <header class="provider-detail-head">
      <div class="provider-detail-title">
        <h2 id="provider-detail-title">${esc(isNew ? "新增 Provider" : provider.name)}</h2>
        <div class="provider-detail-badges">
          <span id="detail-type" class="type-badge">${esc(
            TYPE_LABELS[state.formType] || state.formType
          )}</span>
          <span id="detail-key" class="key-badge ${esc(keyClass)}">${esc(
            keyLabel
          )}</span>
          <span id="detail-health" class="health-badge ${esc(health.kind)}">${esc(
            health.label
          )}</span>
        </div>
      </div>
      <div class="provider-detail-actions">
        ${
          isNew || state.readOnly
            ? ""
            : '<button type="button" class="btn" data-action="test">测试连接</button><button type="button" class="btn danger" data-action="delete">删除</button>'
        }
      </div>
    </header>
  `;
}

function cloudSection(provider) {
  return `
    <section class="form-section cloud-only">
      <h3>连接</h3>
      <div class="form-grid">
        <label class="form-field form-wide">
          <span>Base URL</span>
          <input id="pf-base-url" value="${esc(
            provider?.base_url || ""
          )}" placeholder="https://api.deepseek.com/v1">
        </label>
        <label class="form-field form-wide">
          <span>模型</span>
          <input id="pf-model" value="${esc(
            provider?.model || ""
          )}" placeholder="deepseek-chat">
        </label>
      </div>
      <div class="model-picker">
        <div class="model-picker-bar">
          <button type="button" class="btn mini" data-action="fetch-models">获取模型列表</button>
          <span id="model-picker-status">${
            provider?.model ? "当前模型已填入" : "尚未获取"
          }</span>
        </div>
        <div id="model-options" class="model-options"></div>
      </div>
    </section>
    <section class="form-section cloud-only">
      <h3>API Key</h3>
      <div id="key-status" class="key-row"></div>
    </section>
  `;
}

function advancedSection(provider) {
  return `
    <details class="form-section advanced-section">
      <summary><span>高级参数</span><span class="muted">并发、超时、重试、extra_body</span></summary>
      <div class="advanced-body">
        <div class="form-grid">
          <label class="form-field"><span>并发</span><input id="pf-concurrency" type="number" min="1" value="${provider?.concurrency ?? 2}"></label>
          <label class="form-field"><span>超时秒</span><input id="pf-timeout" type="number" min="5" step="1" value="${provider?.timeout ?? 90}"></label>
          <label class="form-field"><span>重试次数</span><input id="pf-retries" type="number" min="0" value="${provider?.max_retries ?? 2}"></label>
          <label class="form-field"><span>最小间隔秒</span><input id="pf-interval" type="number" min="0" step="0.1" value="${provider?.min_interval ?? 0.2}"></label>
          <label class="form-field"><span>最大 Tokens</span><input id="pf-max-tokens" type="number" min="50" value="${provider?.max_tokens ?? 800}"></label>
          <label class="form-field checkbox"><input id="pf-json-schema" type="checkbox" ${
            provider?.json_schema ? "checked" : ""
          }><span>JSON Schema</span></label>
          <label class="form-field form-wide">
            <span>extra_body (JSON)</span>
            <textarea id="pf-extra-body" rows="3" placeholder='例如 {"enable_thinking": false}'>${esc(
              provider && Object.keys(provider.extra_body || {}).length
                ? JSON.stringify(provider.extra_body, null, 2)
                : ""
            )}</textarea>
          </label>
        </div>
      </div>
    </details>
  `;
}

function localSection(provider) {
  return `
    <section class="form-section local-only">
      <h3>服务与模型</h3>
      <div class="form-grid">
        <label class="form-field form-wide">
          <span>GGUF 模型路径</span>
          <input id="pf-model-path" value="${esc(
            provider?.model_path || ""
          )}" placeholder="models/xxx.gguf">
        </label>
        <label class="form-field form-wide">
          <span>llama-server 路径</span>
          <input id="pf-exe" value="${esc(
            provider?.exe || "llama-server"
          )}" placeholder="llama-server">
        </label>
        <label class="form-field">
          <span>模型标识（可选）</span>
          <input id="pf-local-model" value="${esc(
            provider?.model || ""
          )}" placeholder="留空自动识别">
        </label>
        <label class="form-field"><span>Host</span><input id="pf-host" value="${esc(
          provider?.host || "127.0.0.1"
        )}"></label>
        <label class="form-field"><span>端口</span><input id="pf-port" type="number" min="1" max="65535" value="${
          provider?.port ?? 18080
        }"></label>
        <label class="form-field"><span>Context</span><input id="pf-ctx" type="number" min="512" value="${
          provider?.ctx ?? 4096
        }"></label>
        <label class="form-field"><span>线程</span><input id="pf-threads" type="number" min="1" value="${
          provider?.threads ?? 8
        }"></label>
        <label class="form-field"><span>GPU 层数</span><input id="pf-ngl" type="number" min="0" value="${
          provider?.ngl ?? 99
        }"></label>
        <label class="form-field"><span>启动超时秒</span><input id="pf-start-timeout" type="number" min="10" value="${
          provider?.start_timeout ?? 180
        }"></label>
        <label class="form-field checkbox"><input id="pf-autostart" type="checkbox" ${
          (provider?.autostart ?? true) ? "checked" : ""
        }><span>批量任务可自动启动</span></label>
        <label class="form-field checkbox"><input id="pf-start-on-boot" type="checkbox" ${
          provider?.start_on_boot ? "checked" : ""
        }><span>启动应用时自动唤起</span></label>
        <label class="form-field checkbox"><input id="pf-stop-exit" type="checkbox" ${
          (provider?.stop_on_exit ?? true) ? "checked" : ""
        }><span>退出时停止</span></label>
        <label class="form-field form-wide"><span>额外参数</span><input id="pf-extra-args" value="${esc(
          (provider?.extra_args || []).join(" ")
        )}" placeholder="用空格分隔"></label>
      </div>
      <div class="model-picker">
        <div class="model-picker-bar">
          <button type="button" class="btn mini" data-action="scan-models">扫描本地模型</button>
          <button type="button" class="btn mini ghost" data-action="served-models">读取运行中服务模型</button>
          <span id="local-picker-status">尚未扫描</span>
        </div>
        <div id="local-model-options" class="model-options"></div>
        <div id="local-served-options" class="model-options"></div>
        <div id="local-hint" class="model-hint"></div>
      </div>
      <div class="local-status">
        <span id="local-state-badge" class="health-badge unknown">未保存</span>
        <span id="local-state-detail" class="muted"></span>
        <button type="button" class="btn mini" data-action="local-start">启动</button>
        <button type="button" class="btn mini ghost" data-action="local-stop">停止</button>
        <button type="button" class="btn mini ghost" data-action="local-restart">重启</button>
        <button type="button" class="btn mini ghost" data-action="local-logs">日志</button>
      </div>
      <pre id="local-log" class="provider-log hidden"></pre>
    </section>
  `;
}

function formBody(provider, isNew) {
  return `
    <form id="provider-form" class="detail-form" novalidate>
      <div id="pf-error" class="form-error hidden"></div>
      <section class="form-section">
        <h3>基本信息</h3>
        <div class="form-grid">
          <label class="form-field">
            <span>名称</span>
            <input id="pf-name" maxlength="80" value="${esc(
              provider?.name || ""
            )}" placeholder="例如 DeepSeek" required>
          </label>
          ${
            isNew
              ? `<label class="form-field">
                  <span>类型</span>
                  <select id="pf-type">
                    <option value="openai">云端 OpenAI 兼容</option>
                    <option value="llama_cpp">本地 llama.cpp</option>
                  </select>
                </label>
                <label class="form-field">
                  <span>标识 ID（可选）</span>
                  <input id="pf-id" placeholder="留空自动生成">
                </label>`
              : `<label class="form-field">
                  <span>标识 ID</span>
                  <input value="${esc(provider.id)}" disabled>
                </label>`
          }
          ${
            isNew
              ? `<label class="form-field checkbox">
                  <input id="pf-enabled" type="checkbox" checked>
                  <span>启用（参与自动选择）</span>
                </label>`
              : ""
          }
        </div>
      </section>
      ${cloudSection(provider)}
      ${localSection(provider)}
      ${advancedSection(provider)}
      <div class="provider-form-actions${state.readOnly ? " hidden" : ""}">
        <button type="submit" class="btn primary">保存</button>
        <button type="button" class="btn" data-action="cancel">${
          isNew ? "重置" : "取消修改"
        }</button>
      </div>
    </form>
  `;
}

function renderDetail(provider, { isNew = false } = {}) {
  state.formMode = isNew ? "new" : "edit";
  state.selectedId = isNew ? null : provider.id;
  state.formType = provider?.type || "openai";
  state.pendingKey = "";
  state.modelOptions = provider?.model ? [provider.model] : [];
  state.localOptions = [];
  state.localServed = [];
  const pane = $("#provider-detail");
  pane.innerHTML = `${detailHead(provider, isNew)}${formBody(provider, isNew)}`;
  if (isNew) {
    setValue("#pf-type", state.formType);
  }
  toggleSections();
  renderModelOptions();
  renderLocalOptions();
  renderKeyRow(provider);
  updateLocalStatus();
  renderLocalHint();
  lockForm();
  state.snapshot = JSON.stringify(captureForm());
  clearError();
  renderList();
  setTimeout(() => $("#pf-name")?.focus(), 0);
}

function showEmptyDetail() {
  state.formMode = "empty";
  state.selectedId = null;
  state.pendingKey = "";
  state.snapshot = "";
  $("#provider-detail").innerHTML = `
    <div class="provider-empty">
      <h3>选择左侧 Provider</h3>
      <p>${
        state.readOnly
          ? "当前账号只能查看 Provider 列表。"
          : "查看和编辑连接、密钥、参数与本地服务；也可以点「新增 Provider」。"
      }</p>
    </div>
  `;
}

function toggleSections() {
  const local = isLocalType(state.formType);
  document
    .querySelectorAll("#provider-detail .cloud-only")
    .forEach((el) => el.classList.toggle("hidden", local));
  document
    .querySelectorAll("#provider-detail .local-only")
    .forEach((el) => el.classList.toggle("hidden", !local));
}

function updateDetailKeyBadge(provider) {
  const el = $("#detail-key");
  if (!el) {
    return;
  }
  const pending = Boolean(state.pendingKey);
  const mode = provider?.key_mode || "none";
  el.className = `key-badge ${pending ? "plain" : mode}`;
  el.classList.toggle("hidden", isLocalType(state.formType));
  el.textContent = pending ? "待保存" : KEY_LABELS[mode] || mode;
}

function renderKeyRow(provider) {
  updateDetailKeyBadge(provider);
  const box = $("#key-status");
  if (!box) {
    return;
  }
  const mode = provider?.key_mode || "none";
  const pending = Boolean(state.pendingKey);
  const label = pending ? "待保存" : KEY_LABELS[mode] || mode;
  const kind = pending ? "plain" : mode;
  const hint = provider?.key_hint || "";
  const buttons = state.readOnly
    ? []
    : [
        `<button type="button" class="btn mini" data-action="set-key">${
          mode === "none" && !pending ? "设置 API Key" : "修改 API Key"
        }</button>`,
      ];
  if (!state.readOnly) {
    if (mode !== "none" || pending) {
      buttons.push(
        '<button type="button" class="btn mini ghost" data-action="clear-key">清除</button>'
      );
    }
    if (mode === "plain" && state.encryption.available) {
      buttons.push(
        '<button type="button" class="btn mini ghost" data-action="encrypt-key">加密现有密钥</button>'
      );
    }
  }
  box.innerHTML = `
    <span class="key-badge ${esc(kind)}">${esc(label)}</span>
    ${
      mode === "encrypted" && hint
        ? `<span class="key-hint">${esc(hint)}</span>`
        : ""
    }
    ${buttons.join("")}
  `;
}

function renderModelOptions() {
  const box = $("#model-options");
  if (!box) {
    return;
  }
  const current = value("#pf-model");
  const models = [...state.modelOptions];
  if (current && !models.includes(current)) {
    models.unshift(current);
  }
  box.innerHTML = models
    .map(
      (model) => `
      <button type="button" class="model-chip ${
        model === current ? "active" : ""
      }" data-model="${esc(model)}" title="${esc(model)}">${esc(model)}</button>`
    )
    .join("");
}

function renderLocalOptions() {
  const box = $("#local-model-options");
  if (!box) {
    return;
  }
  const current = normalizePath(value("#pf-model-path"));
  box.innerHTML = state.localOptions
    .map((item) => {
      const target = item.relative || item.name;
      const active = current && normalizePath(target) === current;
      const size = fmtSize(item.size);
      return `
        <button type="button" class="model-chip ${
          active ? "active" : ""
        }" data-local-path="${esc(target)}" title="${esc(target)}">
          ${esc(target)}${size ? `<span class="size">${esc(size)}</span>` : ""}
        </button>`;
    })
    .join("");
}

function renderLocalServed() {
  const box = $("#local-served-options");
  if (!box) {
    return;
  }
  box.innerHTML = state.localServed
    .map(
      (model) => `
      <button type="button" class="model-chip" data-served-model="${esc(
        model
      )}" title="使用运行中服务加载的模型">${esc(model)}</button>`
    )
    .join("");
}

function renderLocalHint() {
  const el = $("#local-hint");
  if (!el) {
    return;
  }
  const server = state.catalog.llama_server || {};
  const found = server.found ? "已检测到" : "未检测到";
  const dir = state.catalog.model_dir || "models";
  el.textContent = `llama-server：${found} 模型目录：${dir}/`;
}

function updateLocalStatus() {
  const badge = $("#local-state-badge");
  if (!badge) {
    return;
  }
  const buttons = {
    start: document.querySelector('[data-action="local-start"]'),
    stop: document.querySelector('[data-action="local-stop"]'),
    restart: document.querySelector('[data-action="local-restart"]'),
    logs: document.querySelector('[data-action="local-logs"]'),
  };
  if (!state.selectedId) {
    badge.className = "health-badge unknown";
    badge.textContent = "未保存";
    setDisabled(buttons.start, true);
    setDisabled(buttons.stop, true);
    setDisabled(buttons.restart, true);
    setDisabled(buttons.logs, true);
    return;
  }
  const local = state.catalog.servers?.[state.selectedId] || {};
  const localState = local.state || "stopped";
  const [kind, label] = LOCAL_STATES[localState] || ["unknown", localState];
  badge.className = `health-badge ${kind}`;
  badge.textContent = label;
  const detail = $("#local-state-detail");
  if (detail) {
    const parts = [];
    if (local.pid) {
      parts.push(`PID ${local.pid}`);
    }
    if (local.uptime) {
      parts.push(`已运行 ${local.uptime}s`);
    }
    if (local.port) {
      parts.push(`端口 ${local.port}`);
    }
    if (local.error) {
      parts.push(local.error);
    }
    detail.textContent = parts.join(" · ");
  }
  const running = ["running", "external", "starting"].includes(localState);
  setDisabled(buttons.start, running);
  setDisabled(buttons.stop, !running || local.external);
  setDisabled(buttons.restart, false);
  setDisabled(buttons.logs, false);
  lockForm();
}

function setDisabled(el, disabled) {
  if (!el) {
    return;
  }
  el.disabled = Boolean(disabled);
  el.classList.toggle("disabled", Boolean(disabled));
}

function lockForm() {
  if (!state.readOnly) {
    return;
  }
  const pane = $("#provider-detail");
  if (!pane) {
    return;
  }
  pane
    .querySelectorAll("input, select, textarea, button")
    .forEach((el) => setDisabled(el, true));
}

function captureForm() {
  if (state.formMode === "empty" || !$("#provider-form")) {
    return null;
  }
  const type = state.formType;
  const data = {
    name: value("#pf-name"),
    concurrency: Number(value("#pf-concurrency") || 2),
    timeout: Number(value("#pf-timeout") || 90),
    max_retries: Number(value("#pf-retries") || 0),
    min_interval: Number(value("#pf-interval") || 0),
    max_tokens: Number(value("#pf-max-tokens") || 800),
    json_schema: checked("#pf-json-schema"),
    extra_body: extraBody(),
  };
  if ($("#pf-enabled")) {
    data.enabled = checked("#pf-enabled");
  }
  if (isLocalType(type)) {
    Object.assign(data, {
      exe: value("#pf-exe") || "llama-server",
      model_path: value("#pf-model-path"),
      model: value("#pf-local-model"),
      host: value("#pf-host") || "127.0.0.1",
      port: Number(value("#pf-port") || 18080),
      ctx: Number(value("#pf-ctx") || 4096),
      threads: Number(value("#pf-threads") || 8),
      ngl: Number(value("#pf-ngl") || 0),
      autostart: checked("#pf-autostart"),
      start_on_boot: checked("#pf-start-on-boot"),
      stop_on_exit: checked("#pf-stop-exit"),
      start_timeout: Number(value("#pf-start-timeout") || 180),
      extra_args: value("#pf-extra-args").split(/\s+/).filter(Boolean),
    });
  } else {
    data.base_url = value("#pf-base-url");
    data.model = value("#pf-model");
  }
  data.type = type;
  data._pendingKey = state.pendingKey;
  return data;
}

function isDirty() {
  if (state.formMode === "empty" || !state.snapshot) {
    return false;
  }
  try {
    return JSON.stringify(captureForm()) !== state.snapshot;
  } catch (_) {
    /* Invalid JSON still counts as an unsaved change. */
    return true;
  }
}

function confirmDiscard() {
  if (!isDirty()) {
    return true;
  }
  return confirm("当前修改尚未保存，继续操作会丢失这些修改。");
}

function extraBody() {
  const raw = value("#pf-extra-body");
  if (!raw) {
    return {};
  }
  try {
    const parsed = JSON.parse(raw);
    return parsed && typeof parsed === "object" ? parsed : {};
  } catch (err) {
    throw new Error(`extra_body 不是有效 JSON：${err.message}`, {
      cause: err,
    });
  }
}

async function openProvider(id) {
  if (id === state.selectedId && state.formMode === "edit") {
    return;
  }
  if (!confirmDiscard()) {
    return;
  }
  const provider = state.providers.find((item) => item.id === id);
  if (!provider) {
    return;
  }
  renderDetail(provider);
}

function openNewProvider() {
  if (state.readOnly) {
    return;
  }
  if (!confirmDiscard()) {
    return;
  }
  state.formMode = "new";
  state.selectedId = null;
  state.formType = "openai";
  state.pendingKey = "";
  state.modelOptions = [];
  renderNewDetail();
}

function renderNewDetail() {
  state.formMode = "new";
  state.selectedId = null;
  state.formType = "openai";
  state.pendingKey = "";
  const pane = $("#provider-detail");
  pane.innerHTML = `${detailHead(null, true)}${formBody(null, true)}`;
  setValue("#pf-type", state.formType);
  toggleSections();
  renderModelOptions();
  renderLocalOptions();
  renderKeyRow(null);
  updateLocalStatus();
  renderLocalHint();
  state.snapshot = JSON.stringify(captureForm());
  clearError();
  renderList();
  setTimeout(() => $("#pf-name")?.focus(), 0);
}

async function saveProvider(event) {
  event.preventDefault();
  if (state.readOnly) {
    return;
  }
  clearError();
  let payload;
  try {
    payload = captureForm();
  } catch (err) {
    showError(err.message);
    return;
  }
  if (!payload) {
    return;
  }
  delete payload._pendingKey;
  if (!payload.name) {
    showError("名称不能为空");
    return;
  }
  const id = value("#pf-id");
  if (state.formMode === "new" && id) {
    payload.id = id;
  }
  if (state.pendingKey) {
    payload.key_action = "set";
    payload.api_key = state.pendingKey;
    payload.encrypt = state.encryption.available;
  }
  const editing = state.formMode === "edit" && state.selectedId;
  try {
    const data = await api(
      editing ? `/api/providers/${state.selectedId}` : "/api/providers",
      {
        method: editing ? "PUT" : "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      }
    );
    state.pendingKey = "";
    state.selectedId = data.provider.id;
    renderDetail(data.provider);
    await refreshModelsView();
    toast("已保存", "ok");
  } catch (err) {
    showError(err.message);
  }
}

async function moveProvider(id, direction) {
  if (state.readOnly) {
    return;
  }
  const ids = state.providers.map((item) => item.id);
  const index = ids.indexOf(id);
  const next = direction === "up" ? index - 1 : index + 1;
  if (index < 0 || next < 0 || next >= ids.length) {
    return;
  }
  [ids[index], ids[next]] = [ids[next], ids[index]];
  try {
    await api("/api/providers/order", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ids }),
    });
    await refreshModelsView();
  } catch (err) {
    toast(`排序失败：${err.message}`, "err");
  }
}

async function toggleProvider(id, enabled) {
  try {
    await api(`/api/providers/${id}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ enabled }),
    });
    await refreshModelsView();
  } catch (err) {
    toast(`保存失败：${err.message}`, "err");
  }
}

async function deleteProvider() {
  if (!state.selectedId) {
    return;
  }
  const provider = currentProvider();
  if (!provider) {
    return;
  }
  if (!confirm(`删除 Provider「${provider.name}」？`)) {
    return;
  }
  try {
    await api(`/api/providers/${provider.id}`, { method: "DELETE" });
    showEmptyDetail();
    await refreshModelsView();
    toast("已删除", "ok");
  } catch (err) {
    toast(`删除失败：${err.message}`, "err");
  }
}

async function testProvider() {
  if (!state.selectedId) {
    showError("先保存 Provider，再测试连接");
    return;
  }
  try {
    const result = await api(`/api/providers/${state.selectedId}/test`, {
      method: "POST",
    });
    toast(
      result.ok
        ? `可用（${result.latency_ms || 0} ms）`
        : `不可用：${result.detail || ""}`,
      result.ok ? "ok" : "err"
    );
    await refreshModelsView();
  } catch (err) {
    showError(err.message);
  }
}

async function encryptProvider() {
  if (!state.selectedId) {
    return;
  }
  if (!confirm("加密后 WebUI 将不再显示明文密钥，确定？")) {
    return;
  }
  try {
    const data = await api(`/api/providers/${state.selectedId}/encrypt-key`, {
      method: "POST",
    });
    renderKeyRow(data.provider);
    await refreshModelsView();
    toast("已加密", "ok");
  } catch (err) {
    showError(err.message);
  }
}

async function fetchModels() {
  const baseUrl = value("#pf-base-url");
  if (!baseUrl) {
    showError("请先填写 Base URL");
    return;
  }
  pickerStatus("#model-picker-status", "获取中…");
  try {
    const body = {
      type: "openai",
      base_url: baseUrl,
      provider_id: state.selectedId || undefined,
    };
    if (state.pendingKey) {
      body.api_key = state.pendingKey;
    }
    const data = await api("/api/providers/models/preview", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    state.modelOptions = data.models || [];
    renderModelOptions();
    pickerStatus(
      "#model-picker-status",
      state.modelOptions.length
        ? `共 ${state.modelOptions.length} 个模型`
        : "没有获取到模型"
    );
    if (!state.modelOptions.length) {
      toast("没有获取到模型列表", "err");
    }
  } catch (err) {
    pickerStatus("#model-picker-status", "获取失败");
    showError(err.message);
  }
}

async function scanModels() {
  pickerStatus("#local-picker-status", "扫描中…");
  try {
    state.catalog = await api("/api/providers/local/catalog");
    state.localOptions = state.catalog.models || [];
    renderLocalOptions();
    renderLocalHint();
    pickerStatus(
      "#local-picker-status",
      state.localOptions.length
        ? `共 ${state.localOptions.length} 个 GGUF`
        : "models/ 下没有 GGUF"
    );
  } catch (err) {
    pickerStatus("#local-picker-status", "扫描失败");
    showError(err.message);
  }
}

async function loadServedModels() {
  pickerStatus("#local-picker-status", "读取中…");
  try {
    const body = state.selectedId
      ? null
      : {
          type: "llama_cpp",
          host: value("#pf-host") || "127.0.0.1",
          port: Number(value("#pf-port") || 18080),
        };
    const data = state.selectedId
      ? await api(`/api/providers/${state.selectedId}/models`)
      : await api("/api/providers/models/preview", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        });
    state.localServed = data.models || [];
    renderLocalServed();
    pickerStatus(
      "#local-picker-status",
      state.localServed.length
        ? `运行中服务有 ${state.localServed.length} 个模型`
        : "运行中服务没有返回模型"
    );
  } catch (err) {
    pickerStatus("#local-picker-status", "读取失败");
    showError(err.message);
  }
}

async function localAction(action) {
  if (!state.selectedId) {
    showError("先保存 Provider，再操作本地服务");
    return;
  }
  if (action === "logs") {
    try {
      const data = await api(`/api/providers/${state.selectedId}/local/logs`);
      const pre = $("#local-log");
      if (!pre) {
        return;
      }
      pre.textContent = data.log || "（没有日志）";
      pre.classList.remove("hidden");
    } catch (err) {
      showError(err.message);
    }
    return;
  }
  try {
    await api(`/api/providers/${state.selectedId}/local/${action}`, {
      method: "POST",
    });
    toast(action === "stop" ? "已发送停止请求" : "正在启动…", "ok");
    await refreshModelsView();
  } catch (err) {
    showError(err.message);
  }
}

function openKeyDialog() {
  const provider = currentProvider();
  const input = $("#key-input");
  input.value = "";
  input.type = "password";
  $("#key-reveal").textContent = "显示";
  $("#key-dialog-error").classList.add("hidden");
  const hasKey = Boolean(provider && provider.key_mode !== "none");
  $("#key-dialog-title").textContent = hasKey ? "修改 API Key" : "设置 API Key";
  $("#key-dialog-note").textContent = state.encryption.available
    ? "保存后立即加密，之后 WebUI 不再显示原文。"
    : "当前环境无法加密，密钥将以明文写入配置文件。";
  $("#key-dialog").classList.remove("hidden");
  $("#key-dialog").setAttribute("aria-hidden", "false");
  setTimeout(() => input.focus(), 0);
}

function closeKeyDialog() {
  $("#key-dialog").classList.add("hidden");
  $("#key-dialog").setAttribute("aria-hidden", "true");
}

async function submitKey(event) {
  event.preventDefault();
  const key = $("#key-input").value.trim();
  const error = $("#key-dialog-error");
  if (!key) {
    error.textContent = "API Key 不能为空";
    error.classList.remove("hidden");
    return;
  }
  error.classList.add("hidden");
  if (!state.selectedId) {
    state.pendingKey = key;
    renderKeyRow(null);
    closeKeyDialog();
    toast("保存 Provider 后一并写入", "ok");
    return;
  }
  try {
    const data = await api(`/api/providers/${state.selectedId}/key`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        api_key: key,
        encrypt: state.encryption.available,
      }),
    });
    closeKeyDialog();
    renderKeyRow(data.provider);
    await refreshModelsView();
    toast(data.encrypted ? "API Key 已加密保存" : "API Key 已以明文保存", "ok");
  } catch (err) {
    error.textContent = err.message;
    error.classList.remove("hidden");
  }
}

async function clearKey() {
  if (!state.selectedId) {
    state.pendingKey = "";
    renderKeyRow(null);
    toast("已清除待保存的 API Key", "ok");
    return;
  }
  if (!confirm("清除这个 Provider 的 API Key？")) {
    return;
  }
  try {
    const data = await api(`/api/providers/${state.selectedId}/key`, {
      method: "DELETE",
    });
    renderKeyRow(data.provider);
    await refreshModelsView();
    toast("API Key 已清除", "ok");
  } catch (err) {
    showError(err.message);
  }
}

function bindList() {
  $("#provider-list").addEventListener("click", (event) => {
    const move = event.target.closest("[data-move]");
    if (move) {
      moveProvider(move.dataset.id, move.dataset.move);
      return;
    }
    if (event.target.closest(".switch")) {
      return;
    }
    const row = event.target.closest("[data-select]");
    if (row) {
      openProvider(row.dataset.select);
    }
  });
  $("#provider-list").addEventListener("change", (event) => {
    if (state.readOnly) {
      return;
    }
    const toggle = event.target.closest("[data-toggle]");
    if (toggle) {
      toggleProvider(toggle.dataset.toggle, toggle.checked);
    }
  });
}

function bindDetail() {
  const pane = $("#provider-detail");

  pane.addEventListener("submit", (event) => {
    if (event.target?.id === "provider-form") {
      saveProvider(event);
    }
  });

  pane.addEventListener("input", (event) => {
    const target = event.target;
    if (target.id === "pf-name") {
      const title = $("#provider-detail-title");
      if (title) {
        title.textContent = target.value || "新增 Provider";
      }
    }
    if (target.id === "pf-model") {
      renderModelOptions();
    }
    if (target.id === "pf-model-path") {
      renderLocalOptions();
    }
  });

  pane.addEventListener("change", (event) => {
    if (event.target.id === "pf-type") {
      state.formType = event.target.value;
      if (isLocalType(state.formType)) {
        state.pendingKey = "";
      }
      const typeBadge = $("#detail-type");
      if (typeBadge) {
        typeBadge.textContent = TYPE_LABELS[state.formType] || state.formType;
      }
      toggleSections();
      renderKeyRow(currentProvider());
      updateLocalStatus();
      renderLocalHint();
    }
  });

  pane.addEventListener("click", (event) => {
    const model = event.target.closest("[data-model]");
    if (model) {
      setValue("#pf-model", model.dataset.model);
      renderModelOptions();
      return;
    }
    const localPath = event.target.closest("[data-local-path]");
    if (localPath) {
      const path = localPath.dataset.localPath;
      setValue("#pf-model-path", path);
      if (!value("#pf-local-model")) {
        const name = path.split(/[\\/]/).pop() || "";
        setValue("#pf-local-model", name.replace(/\.gguf$/i, ""));
      }
      renderLocalOptions();
      return;
    }
    const served = event.target.closest("[data-served-model]");
    if (served) {
      setValue("#pf-local-model", served.dataset.servedModel);
      return;
    }
    const action = event.target.closest("[data-action]")?.dataset.action;
    if (!action) {
      return;
    }
    if (action === "test") {
      testProvider();
    } else if (action === "delete") {
      deleteProvider();
    } else if (action === "cancel") {
      if (state.formMode === "new") {
        if (confirmDiscard()) {
          renderNewDetail();
        }
      } else if (confirmDiscard()) {
        const provider = currentProvider();
        if (provider) {
          renderDetail(provider);
        }
      }
    } else if (action === "set-key") {
      openKeyDialog();
    } else if (action === "clear-key") {
      clearKey();
    } else if (action === "encrypt-key") {
      encryptProvider();
    } else if (action === "fetch-models") {
      fetchModels();
    } else if (action === "scan-models") {
      scanModels();
    } else if (action === "served-models") {
      loadServedModels();
    } else if (action === "local-start") {
      localAction("start");
    } else if (action === "local-stop") {
      localAction("stop");
    } else if (action === "local-restart") {
      localAction("restart");
    } else if (action === "local-logs") {
      localAction("logs");
    }
  });
}

function bindKeyDialog() {
  $("#key-dialog-close").addEventListener("click", closeKeyDialog);
  $("#key-cancel").addEventListener("click", closeKeyDialog);
  $("#key-dialog").addEventListener("click", (event) => {
    if (event.target.id === "key-dialog") {
      closeKeyDialog();
    }
  });
  $("#key-form").addEventListener("submit", submitKey);
  $("#key-reveal").addEventListener("click", () => {
    const input = $("#key-input");
    const show = input.type === "password";
    input.type = show ? "text" : "password";
    $("#key-reveal").textContent = show ? "隐藏" : "显示";
  });
}

async function loadProviders() {
  const [data, catalog] = await Promise.all([
    api("/api/providers"),
    api("/api/providers/local/catalog").catch(() => null),
  ]);
  state.providers = data.providers || [];
  state.encryption = data.encryption || state.encryption;
  state.presets = data.presets || [];
  if (catalog) {
    state.catalog = catalog;
  }
  return data;
}

/**
 * Reload providers and repaint the list, banner and active editor.
 *
 * @returns {Promise<void>} Resolves after the view is rendered.
 */
export async function refreshModelsView() {
  try {
    const data = await loadProviders();
    renderList();
    renderBanner();
    if (state.formMode === "edit") {
      const provider = currentProvider();
      if (!provider) {
        showEmptyDetail();
      } else {
        const title = $("#provider-detail-title");
        if (title && !isDirty()) {
          title.textContent = provider.name;
        }
        const health = healthFor(provider);
        const badge = $("#detail-health");
        if (badge) {
          badge.className = `health-badge ${health.kind}`;
          badge.textContent = health.label;
        }
        renderKeyRow(provider);
        updateLocalStatus();
        renderLocalHint();
        lockForm();
      }
    }
    refreshProviderSelect(data);
    maybeFastPoll();
  } catch (err) {
    const list = $("#provider-list");
    if (list) {
      list.innerHTML = `<div class="notice err">加载失败：${esc(
        err.message
      )}</div>`;
    }
  }
}

/**
 * Refresh the provider selector used by OCR and batch actions.
 *
 * @param {object} [data] - Provider payload to avoid an extra request.
 * @returns {Promise<void>} Resolves after the selector is updated.
 */
export async function refreshProviderSelect(data) {
  const select = $("#provider-select");
  if (!select) {
    return;
  }
  const previous = select.value || "auto";
  try {
    const providers =
      data?.providers || (await api("/api/providers")).providers;
    const options = ['<option value="auto">自动（按优先级）</option>'];
    for (const provider of providers || []) {
      const suffix = provider.enabled ? "" : "（已禁用）";
      options.push(
        `<option value="${esc(provider.id)}">${esc(provider.name)}${suffix}</option>`
      );
    }
    select.innerHTML = options.join("");
    select.value = [...select.options].some((item) => item.value === previous)
      ? previous
      : "auto";
  } catch (_) {
    /* keep the auto option */
  }
}

function maybeFastPoll() {
  const servers = state.catalog.servers || {};
  const starting = Object.values(servers).some(
    (item) => item?.state === "starting"
  );
  if (!starting || state.fastTimer) {
    return;
  }
  state.fastTimer = setTimeout(async () => {
    state.fastTimer = null;
    const view = $("#view-models");
    if (view && !view.classList.contains("hidden")) {
      await refreshModelsView();
    }
  }, 2000);
}

/**
 * Bind the model settings view once and apply the current role.
 *
 * @param {object} [options] - View options.
 * @param {boolean} [options.isAdmin] - Whether the user may edit providers.
 * @returns {void}
 */
export function initModelsView(options = {}) {
  const { isAdmin = true } = options;
  state.readOnly = !isAdmin;
  $("#btn-provider-new").classList.toggle("hidden", state.readOnly);
  $("#btn-provider-probe").classList.toggle("hidden", state.readOnly);
  if (state.bound) {
    return;
  }
  state.bound = true;
  bindList();
  bindDetail();
  bindKeyDialog();
  $("#btn-provider-new").addEventListener("click", openNewProvider);
  $("#btn-provider-refresh").addEventListener("click", refreshModelsView);
  $("#btn-provider-probe").addEventListener("click", async () => {
    try {
      const result = await api("/api/providers/test-all", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({}),
      });
      const ok = (result.results || []).filter((item) => item.ok).length;
      toast(`检测完成：${ok} 个可用`, ok ? "ok" : "err");
      await refreshModelsView();
    } catch (err) {
      toast(`检测失败：${err.message}`, "err");
    }
  });
}
