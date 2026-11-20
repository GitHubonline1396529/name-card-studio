/* 前端共享工具：DOM 查询、转义、请求与轻提示 */

export const $ = (sel) => document.querySelector(sel);

const HTML_ESCAPES = {
  "&": "&amp;",
  "<": "&lt;",
  ">": "&gt;",
  '"': "&quot;",
};

export function esc(value) {
  return String(value ?? "").replace(/[&<>"]/g, (ch) => HTML_ESCAPES[ch]);
}

export function onMediaChange(media, handler) {
  if (typeof media.addEventListener === "function") {
    media.addEventListener("change", handler);
  } else if (typeof media.addListener === "function") {
    media.addListener(handler);
  }
}

export function shortId(id) {
  return (id || "").slice(0, 8);
}

export function fmtTime(iso) {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso.slice(0, 16).replace("T", " ");
  const pad = (n) => String(n).padStart(2, "0");
  return `${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

let toastTimer = null;
let csrfToken = "";

export function setCsrfToken(token) {
  csrfToken = token || "";
}

export function toast(message, kind = "") {
  const el = $("#toast");
  el.textContent = message;
  el.className = `toast show ${kind}`.trim();
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { el.className = "toast"; }, 3200);
}

export async function api(path, options = {}) {
  const method = (options.method || "GET").toUpperCase();
  const headers = new Headers(options.headers || {});
  if (csrfToken && !["GET", "HEAD", "OPTIONS"].includes(method)) {
    headers.set("X-CSRF-Token", csrfToken);
  }
  const res = await fetch(path, { ...options, headers });
  if (res.status === 401) {
    const here = location.pathname + location.search + location.hash;
    if (!location.pathname.startsWith("/login")) {
      location.replace(`/login?next=${encodeURIComponent(here)}`);
    }
    const error = new Error("登录已失效");
    error.status = 401;
    throw error;
  }
  if (!res.ok) {
    let detail = `${res.status} ${res.statusText}`;
    try {
      const body = await res.json();
      if (body.detail) detail = body.detail;
    } catch (_) { /* ignore */ }
    const error = new Error(detail);
    error.status = res.status;
    throw error;
  }
  if (res.status === 204) return null;
  return res.json();
}
