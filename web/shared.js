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
 * Return the latest unique card error messages for display.
 *
 * Exact duplicates are collapsed across the whole list, and a repeated
 * message moves to the end so it stays visible within the requested limit.
 *
 * @param {string[] | null | undefined} errors - Raw error messages.
 * @param {number} [limit] - Maximum number of recent messages to return.
 * @returns {string[]} Unique messages in recency order.
 */
export function recentErrors(errors, limit = 3) {
  if (!(limit > 0)) {
    return [];
  }
  const unique = [];
  for (const raw of errors || []) {
    const message = String(raw);
    const index = unique.indexOf(message);
    if (index !== -1) {
      unique.splice(index, 1);
    }
    unique.push(message);
  }
  return unique.slice(-limit);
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
 * Copy text to the clipboard, with a fallback for insecure contexts.
 *
 * `navigator.clipboard` is unavailable when the page is opened over plain
 * HTTP on a LAN address, which is how phones normally reach this app.
 *
 * @param {string} text - Text to copy.
 * @returns {Promise<boolean>} Whether the text reached the clipboard.
 */
export async function copyText(text) {
  const value = String(text ?? "");
  if (!value) {
    return false;
  }
  if (navigator.clipboard?.writeText) {
    try {
      await navigator.clipboard.writeText(value);
      return true;
    } catch (_) {
      /* fall through to the legacy path */
    }
  }
  return legacyCopy(value);
}

/**
 * Copy text with a hidden textarea and `document.execCommand`.
 *
 * @param {string} text - Text to copy.
 * @returns {boolean} Whether the browser reported a successful copy.
 */
function legacyCopy(text) {
  if (typeof document.execCommand !== "function") {
    return false;
  }
  const area = document.createElement("textarea");
  area.value = text;
  area.setAttribute("readonly", "");
  area.style.position = "fixed";
  area.style.top = "-1000px";
  area.style.left = "-1000px";
  area.style.opacity = "0";
  document.body.appendChild(area);
  const previous = document.activeElement;
  area.select();
  area.setSelectionRange(0, area.value.length);
  let copied;
  try {
    copied = document.execCommand("copy");
  } catch (_) {
    copied = false;
  }
  area.remove();
  if (previous?.focus) {
    previous.focus();
  }
  return copied;
}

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
