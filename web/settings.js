/* 应用配置：写回 config/app.yaml，保留注释与未知字段 */

import { $, api, toast } from "./shared.js";

const state = {
  bound: false,
  loading: false,
};

function setValue(id, value) {
  const el = $(id);
  if (el) el.value = value ?? "";
}

function setChecked(id, value) {
  const el = $(id);
  if (el) el.checked = Boolean(value);
}

function fill(settings) {
  const web = settings.web || {};
  const prompts = settings.prompts || {};
  const extraction = settings.extraction || {};
  const auth = settings.auth || {};
  setValue("#st-web-host", web.host);
  setValue("#st-web-port", web.port);
  setValue("#st-web-theme", web.theme || "auto");
  setChecked("#st-web-auto-open", web.auto_open);
  setValue("#st-prompts-language", prompts.language);
  setValue("#st-extraction-language", extraction.preferred_language || "");
  setValue("#st-auth-ttl", auth.session_ttl_hours);
  setValue("#st-auth-cookie", auth.cookie_name);
}

function payload() {
  return {
    web: {
      host: $("#st-web-host").value.trim(),
      port: Number($("#st-web-port").value),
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
  };
}

function showStatus(message, kind = "") {
  const el = $("#settings-status");
  el.textContent = message;
  el.className = `notice ${kind}`.trim();
  el.classList.remove("hidden");
}

export async function refreshSettingsView() {
  if (state.loading) return;
  state.loading = true;
  try {
    const data = await api("/api/settings/app");
    fill(data.settings || {});
    $("#settings-status")?.classList.add("hidden");
  } catch (err) {
    showStatus(`读取配置失败：${err.message}`, "err");
  } finally {
    state.loading = false;
  }
}

async function save(event) {
  event.preventDefault();
  const button = $("#btn-settings-save");
  button.disabled = true;
  try {
    const data = await api("/api/settings/app", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload()),
    });
    fill(data.settings || {});
    showStatus(
      "配置已保存。监听地址、端口与 Cookie 名称在重启服务后完全生效。",
      "ok",
    );
    toast("配置已保存", "ok");
  } catch (err) {
    showStatus(`保存失败：${err.message}`, "err");
    toast(`保存失败：${err.message}`, "err");
  } finally {
    button.disabled = false;
  }
}

export function initSettingsView() {
  if (state.bound) return;
  state.bound = true;
  $("#settings-form").addEventListener("submit", save);
  $("#btn-settings-refresh").addEventListener("click", refreshSettingsView);
}
