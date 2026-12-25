/* Mobile capture: system camera, browser-side compression and immediate upload. */

import { $, api, toast } from "./shared.js";
import {
  CAPTURE_PRESETS,
  CAPTURE_QUALITY_KEY,
  normalizeCaptureQuality,
  resolveCapturePreset,
} from "./capture-model.js";
import { refreshSummary } from "./taskbar.js";

const state = {
  bound: false,
  cardId: "",
  front: false,
  back: false,
  busy: false,
  onChanged: null,
};

function setStatus(message, kind = "") {
  const el = $("#capture-status");
  el.textContent = message;
  el.className = `notice ${kind}`.trim();
  el.classList.remove("hidden");
}

function updateButtons() {
  $("#btn-capture-front").disabled = state.busy || state.front;
  $("#btn-capture-back").disabled = state.busy || !state.cardId || state.back;
  $("#btn-capture-done").disabled = state.busy || !state.cardId;
  $("#btn-capture-front").textContent = state.front ? "正面已拍摄" : "拍正面";
  $("#btn-capture-back").textContent = state.back ? "背面已拍摄" : "补拍背面";
}

function markSlot(name) {
  const slot = document.querySelector(`.capture-slot[data-slot="${name}"]`);
  if (slot) {
    slot.textContent = name === "front" ? "正面已上传" : "背面已上传";
    slot.classList.add("done");
  }
}

async function loadBitmap(file) {
  if ("createImageBitmap" in window) {
    try {
      return await createImageBitmap(file, { imageOrientation: "from-image" });
    } catch (_) {
      /* fall through to the image element */
    }
  }
  return new Promise((resolve, reject) => {
    const url = URL.createObjectURL(file);
    const image = new Image();
    image.onload = () => {
      URL.revokeObjectURL(url);
      resolve(image);
    };
    image.onerror = () => {
      URL.revokeObjectURL(url);
      reject(new Error("浏览器无法读取这张图片"));
    };
    image.src = url;
  });
}

function currentQuality() {
  return $("#capture-quality").value || "standard";
}

function restoreQuality() {
  try {
    const saved = localStorage.getItem(CAPTURE_QUALITY_KEY);
    if (saved && Object.hasOwn(CAPTURE_PRESETS, saved)) {
      $("#capture-quality").value = saved;
    }
  } catch (_) {
    /* ignore */
  }
}

/**
 * Compress an image in the browser before uploading it.
 *
 * @param {File} file - Image from a camera or file input.
 * @param {string} [quality] - Preset id from `CAPTURE_PRESETS`.
 * @returns {Promise<File>} JPEG file ready for upload.
 */
export async function compressImage(file, quality = "standard") {
  const bitmap = await loadBitmap(file);
  const { maxSide, quality: jpegQuality } = resolveCapturePreset(quality);
  const width = bitmap.width || bitmap.naturalWidth;
  const height = bitmap.height || bitmap.naturalHeight;
  const scale =
    maxSide > 0 ? Math.min(1, maxSide / Math.max(width, height)) : 1;
  const targetW = Math.max(1, Math.round(width * scale));
  const targetH = Math.max(1, Math.round(height * scale));
  const canvas = document.createElement("canvas");
  canvas.width = targetW;
  canvas.height = targetH;
  const context = canvas.getContext("2d");
  context.fillStyle = "#ffffff";
  context.fillRect(0, 0, targetW, targetH);
  context.drawImage(bitmap, 0, 0, targetW, targetH);
  if (bitmap.close) {
    bitmap.close();
  }
  const blob = await new Promise((resolve, reject) => {
    canvas.toBlob(
      (value) => (value ? resolve(value) : reject(new Error("图片压缩失败"))),
      "image/jpeg",
      jpegQuality
    );
  });
  return new File([blob], `capture-${Date.now()}.jpg`, { type: "image/jpeg" });
}

async function uploadFront(file) {
  const image = await compressImage(file, currentQuality());
  const form = new FormData();
  form.append("files", image);
  const data = await api("/api/cards", { method: "POST", body: form });
  state.cardId = data.card?.id || "";
  state.front = true;
  state.back = false;
  document.querySelector('.capture-slot[data-slot="back"]').textContent =
    "背面未拍摄";
  document
    .querySelector('.capture-slot[data-slot="back"]')
    .classList.remove("done");
  markSlot("front");
  setStatus("正面已上传，可以补拍背面，或直接点「完成」。", "ok");
  return data;
}

async function uploadBack(file) {
  const image = await compressImage(file, currentQuality());
  const form = new FormData();
  form.append("files", image);
  const data = await api(`/api/cards/${state.cardId}/images`, {
    method: "POST",
    body: form,
  });
  state.back = true;
  markSlot("back");
  setStatus("背面已上传。点「完成」返回，稍后统一批量识别。", "ok");
  return data;
}

async function handleFile(input, uploader) {
  const file = input.files?.[0];
  input.value = "";
  if (!file) {
    return;
  }
  state.busy = true;
  updateButtons();
  setStatus("正在压缩并上传…");
  let result = null;
  try {
    result = await uploader(file);
  } catch (err) {
    setStatus(`上传失败：${err.message}`, "err");
    toast(`上传失败：${err.message}`, "err");
  } finally {
    state.busy = false;
    updateButtons();
    refreshSummary();
    if (result && state.onChanged) {
      state.onChanged(result);
    }
  }
}

function finish() {
  if (!state.cardId) {
    return;
  }
  toast("已上传，稍后点右上角「批量识别」统一识别", "ok");
  close();
}

function open() {
  state.cardId = "";
  state.front = false;
  state.back = false;
  state.busy = false;
  document.querySelectorAll(".capture-slot").forEach((slot) => {
    slot.textContent =
      slot.dataset.slot === "front" ? "正面未拍摄" : "背面未拍摄";
    slot.classList.remove("done");
  });
  $("#capture-status").classList.add("hidden");
  restoreQuality();
  updateButtons();
  const dialog = $("#capture-dialog");
  dialog.classList.remove("hidden");
  dialog.setAttribute("aria-hidden", "false");
}

function close() {
  const dialog = $("#capture-dialog");
  dialog.classList.add("hidden");
  dialog.setAttribute("aria-hidden", "true");
}

/**
 * Bind the capture dialog once and restore the saved quality preset.
 *
 * @param {object} [options] - Capture options.
 * @param {Function} [options.onChanged] - Called with the upload response
 *     after a capture adds or updates a card.
 * @returns {void}
 */
export function initCapture(options = {}) {
  const { onChanged } = options;
  if (state.bound) {
    return;
  }
  state.bound = true;
  state.onChanged = onChanged || null;
  restoreQuality();
  $("#capture-quality").addEventListener("change", () => {
    try {
      localStorage.setItem(
        CAPTURE_QUALITY_KEY,
        normalizeCaptureQuality($("#capture-quality").value)
      );
    } catch (_) {
      /* ignore */
    }
  });
  $("#btn-capture").addEventListener("click", open);
  $("#capture-close").addEventListener("click", close);
  $("#capture-dialog").addEventListener("click", (event) => {
    if (event.target.id === "capture-dialog") {
      close();
    }
  });
  $("#btn-capture-front").addEventListener("click", () =>
    $("#capture-front-input").click()
  );
  $("#btn-capture-back").addEventListener("click", () =>
    $("#capture-back-input").click()
  );
  $("#btn-capture-done").addEventListener("click", finish);
  $("#capture-front-input").addEventListener("change", (event) => {
    handleFile(event.target, uploadFront);
  });
  $("#capture-back-input").addEventListener("change", (event) => {
    handleFile(event.target, uploadBack);
  });
}
