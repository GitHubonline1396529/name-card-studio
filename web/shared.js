/* Shared browser helpers: DOM lookup, escaping, API requests and toasts. */

/**
 * Query a single element with `document.querySelector`.
 *
 * @param {string} sel - CSS selector.
 * @returns {Element | null} Matching element, or `null` when absent.
 */
export const $ = (sel) => document.querySelector(sel);

const HTML_ESCAPES = {
  "&": "&amp;",
  "<": "&lt;",
  ">": "&gt;",
  '"': "&quot;",
};

/**
 * Escape a value before interpolating it into HTML.
 *
 * @param {unknown} value - Raw value from an API response or form field.
 * @returns {string} Text with `&`, `<`, `>` and `"` replaced by entities.
 */
export function esc(value) {
  return String(value ?? "").replace(/[&<>"]/g, (ch) => HTML_ESCAPES[ch]);
}

/**
 * Subscribe to a media query with a fallback for old Safari.
 *
 * @param {MediaQueryList} media - Media query to observe.
 * @param {(event: MediaQueryListEvent) => void} handler - Change handler.
 * @returns {void}
 */
export function onMediaChange(media, handler) {
  if (typeof media.addEventListener === "function") {
    media.addEventListener("change", handler);
  } else if (typeof media.addListener === "function") {
    media.addListener(handler);
  }
}

/**
 * Shorten a card identifier for compact labels.
 *
 * @param {string} id - Full card identifier.
 * @returns {string} First eight characters, or an empty string.
 */
export function shortId(id) {
  return (id || "").slice(0, 8);
}

/**
 * Format an ISO timestamp for the current locale-independent UI.
 *
 * @param {string} iso - ISO timestamp from the API.
 * @returns {string} `MM-DD HH:mm`, or the raw text when parsing fails.
 */
export function fmtTime(iso) {
  if (!iso) {
    return "";
  }
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) {
    return iso.slice(0, 16).replace("T", " ");
  }
  const pad = (n) => String(n).padStart(2, "0");
  return `${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

let toastTimer = null;
let csrfToken = "";

/**
 * Store the CSRF token used by subsequent mutating requests.
 *
 * @param {string} token - Token returned by the session API.
 * @returns {void}
 */
export function setCsrfToken(token) {
  csrfToken = token || "";
}

/**
 * Show a transient message at the bottom of the page.
 *
 * @param {string} message - User-facing message.
 * @param {string} [kind] - Optional style: `ok` or `err`.
 * @returns {void}
 */
export function toast(message, kind = "") {
  const el = $("#toast");
  el.textContent = message;
  el.className = `toast show ${kind}`.trim();
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => {
    el.className = "toast";
  }, 3200);
}

/**
 * Send an authenticated JSON request and normalize API errors.
 *
 * Mutating requests automatically carry the CSRF token. A `401` response
 * redirects to the login page, except while the login page itself is open.
 *
 * @param {string} path - API path, for example `/api/cards`.
 * @param {RequestInit} [options] - Fetch options.
 * @returns {Promise<any>} Parsed JSON body, or `null` for `204` responses.
 * @throws {Error} When the server returns a non-success status.
 */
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
      if (body.detail) {
        detail = body.detail;
      }
    } catch (_) {
      /* ignore malformed error bodies */
    }
    const error = new Error(detail);
    error.status = res.status;
    throw error;
  }
  if (res.status === 204) {
    return null;
  }
  return res.json();
}
