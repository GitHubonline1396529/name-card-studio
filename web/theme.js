/* Theme switching: `auto` follows the system, `light` and `dark` are fixed. */

import { $, onMediaChange } from "./shared.js";

const KEY = "name-card-studio.theme";
const ORDER = ["auto", "light", "dark"];
const LABELS = {
  auto: "自动（跟随系统）",
  light: "亮色",
  dark: "暗色",
};
const media = window.matchMedia("(prefers-color-scheme: dark)");

function currentPref() {
  const pref = document.documentElement.dataset.themePref;
  return ORDER.includes(pref) ? pref : "auto";
}

function resolve(pref) {
  const dark = pref === "dark" || (pref === "auto" && media.matches);
  return dark ? "dark" : "light";
}

function renderButton() {
  const btn = $("#theme-toggle");
  if (!btn) {
    return;
  }
  const label = `主题：${LABELS[currentPref()]}`;
  btn.setAttribute("aria-label", label);
  btn.title = `${label}，点击切换`;
}

function apply() {
  const pref = currentPref();
  document.documentElement.dataset.theme = resolve(pref);
  document.documentElement.dataset.themePref = pref;
  renderButton();
}

/**
 * Apply and persist one theme preference.
 *
 * @param {string} pref - `auto`, `light` or `dark`.
 * @returns {void}
 */
export function setTheme(pref) {
  if (!ORDER.includes(pref)) {
    return;
  }
  document.documentElement.dataset.themePref = pref;
  try {
    localStorage.setItem(KEY, pref);
  } catch (_) {
    /* ignore */
  }
  apply();
}

/**
 * Apply the saved theme and bind the header toggle.
 *
 * @returns {void}
 */
export function initTheme() {
  const btn = $("#theme-toggle");
  if (btn) {
    btn.addEventListener("click", () => {
      const next = ORDER[(ORDER.indexOf(currentPref()) + 1) % ORDER.length];
      setTheme(next);
    });
  }
  onMediaChange(media, () => {
    if (currentPref() === "auto") {
      apply();
    }
  });
  window.addEventListener("storage", (event) => {
    if (event.key !== KEY) {
      return;
    }
    const pref = ORDER.includes(event.newValue) ? event.newValue : "auto";
    document.documentElement.dataset.themePref = pref;
    apply();
  });
  apply();
}
