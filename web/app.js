/* Archive view: drag-and-drop upload, card grid, detail drawer and batch jobs. */

import {
  $,
  api,
  copyText,
  esc,
  fmtTime,
  onMediaChange,
  recentErrors,
  setCsrfToken,
  shortId,
  toast,
} from "./shared.js";
import {
  FAILED_STATUSES,
  FILTERS,
  UNRECOGNIZED_STATUSES,
  cardTitle,
  mergeCardList,
  selectVisibleCards,
} from "./archive-model.js";
import {
  CAPTURE_PRESETS,
  CAPTURE_QUALITY_KEY,
  CAPTURE_QUALITY_ORDER,
  normalizeCaptureQuality,
} from "./capture-model.js";
import { compressImage, initCapture } from "./capture.js";
import { initDataView, refreshDataView, resetDataView } from "./data-view.js";
import { isWatching, startJobPolling, watchJob } from "./jobs.js";
import {
  LIST_PAGE_SIZE,
  nextWindowLimit,
  windowItems,
} from "./list-window-model.js";
import { initTaskbar, refreshSummary } from "./taskbar.js";
import {
  initModelsView,
  refreshModelsView,
  refreshProviderSelect,
} from "./models.js";
import { initTheme } from "./theme.js";
import { initUsersView, refreshUsersView } from "./users.js";
import { initSettingsView, refreshSettingsView } from "./settings.js";
import { buildUserLabels, labelFor } from "./user-directory-model.js";

const state = {
  cards: [],
  stats: {},
  labels: {},
  userLabels: {},
  filter: "all",
  query: "",
  visibleLimit: LIST_PAGE_SIZE,
  revision: null,
  detailId: null,
  uploadCardId: null,
};

function readCaptureQuality() {
  try {
    return normalizeCaptureQuality(localStorage.getItem(CAPTURE_QUALITY_KEY));
  } catch (_) {
    return "standard";
  }
}

const VIEWS = ["archive", "data", "models"];
const MANAGER_ROLES = new Set(["su", "admin"]);
const SIDEBAR_KEY = "name-card-studio.sidebar-expanded";
const MOBILE_LAYOUT = window.matchMedia("(max-width: 960px)");
let activeView = "archive";

function isMobileLayout() {
  return MOBILE_LAYOUT.matches;
}

function readSidebarCollapsed() {
  try {
    return localStorage.getItem(SIDEBAR_KEY) !== "1";
  } catch (_) {
    return true;
  }
}

function setSidebarCollapsed(collapsed) {
  document.documentElement.classList.toggle("sidebar-collapsed", collapsed);
  const btn = $("#sidebar-toggle");
  if (!btn) {
    return;
  }
  const label = collapsed ? "展开侧边栏" : "收起侧边栏";
  btn.setAttribute("aria-expanded", String(!collapsed));
  btn.setAttribute("aria-label", label);
  const text = btn.querySelector(".sidebar-toggle-label");
  if (text) {
    text.textContent = label;
  }
  try {
    localStorage.setItem(SIDEBAR_KEY, collapsed ? "0" : "1");
  } catch (_) {
    /* ignore */
  }
}

function setSidebarOpen(open, { restoreFocus = true } = {}) {
  const root = document.documentElement;
  const mobile = isMobileLayout();
  const next = mobile && open;
  const wasOpen = root.classList.contains("sidebar-open");
  root.classList.toggle("sidebar-open", next);

  const menuBtn = $("#sidebar-menu");
  const panel = $("#sidebar-panel");
  if (menuBtn) {
    menuBtn.setAttribute("aria-expanded", String(next));
    menuBtn.setAttribute("aria-label", next ? "关闭菜单" : "打开菜单");
  }
  if (panel) {
    const hidden = mobile && !next;
    panel.setAttribute("aria-hidden", String(hidden));
    panel.inert = hidden;
  }
  const workspace = $(".workspace");
  const taskbar = $(".taskbar");
  if (workspace) {
    workspace.inert = next;
  }
  if (taskbar) {
    taskbar.inert = next;
  }
  if (next) {
    const first = panel?.querySelector(".nav-item[data-view]:not(.hidden)");
    if (first) {
      requestAnimationFrame(() => {
        if (document.documentElement.classList.contains("sidebar-open")) {
          first.focus({ preventScroll: true });
        }
      });
    }
  } else if (wasOpen && restoreFocus && menuBtn) {
    menuBtn.focus({ preventScroll: true });
  }
}

function syncSidebarLayout() {
  if (isMobileLayout()) {
    document.documentElement.classList.remove("sidebar-collapsed");
    setSidebarOpen(false, { restoreFocus: false });
  } else {
    setSidebarOpen(false, { restoreFocus: false });
    setSidebarCollapsed(readSidebarCollapsed());
  }
}

function initSidebarToggle() {
  const desktopBtn = $("#sidebar-toggle");
  if (desktopBtn) {
    desktopBtn.addEventListener("click", () => {
      if (isMobileLayout()) {
        return;
      }
      const collapsed =
        document.documentElement.classList.contains("sidebar-collapsed");
      setSidebarCollapsed(!collapsed);
    });
  }

  const menuBtn = $("#sidebar-menu");
  if (menuBtn) {
    menuBtn.addEventListener("click", () => {
      const open = document.documentElement.classList.contains("sidebar-open");
      setSidebarOpen(!open);
    });
  }

  $("#sidebar-backdrop")?.addEventListener("click", () => {
    setSidebarOpen(false);
  });

  document.querySelectorAll(".nav-item[data-view]").forEach((btn) => {
    btn.addEventListener("click", () => {
      if (isMobileLayout()) {
        setSidebarOpen(false);
      }
    });
  });

  document.addEventListener("keydown", (event) => {
    if (event.key !== "Escape") {
      return;
    }
    if (document.documentElement.classList.contains("sidebar-open")) {
      setSidebarOpen(false);
    }
  });

  onMediaChange(MOBILE_LAYOUT, syncSidebarLayout);
  syncSidebarLayout();
}

const ENTRY_FIELDS = [
  ["name", "姓名"],
  ["company", "公司"],
  ["department", "部门"],
  ["title", "职位"],
  ["mobile", "手机"],
  ["landline", "座机"],
  ["fax", "传真"],
  ["email", "邮箱"],
  ["website", "网址"],
  ["wechat", "微信"],
  ["qr_wx", "微信二维码"],
  ["address", "地址"],
  ["main_business", "主营业务"],
];

/* ------------------------------------------------------------------ Data */
function showGridNotice(kind, message, retry = false) {
  const grid = $("#grid");
  if (!grid) {
    return;
  }
  grid.innerHTML = `
    <div class="notice ${kind}">${esc(message)}${
      retry
        ? ' <button class="btn ghost" type="button" id="grid-retry">重试</button>'
        : ""
    }</div>
  `;
  if (retry) {
    $("#grid-retry")?.addEventListener("click", refresh);
  }
}

async function refresh() {
  const grid = $("#grid");
  if (grid && !grid.children.length) {
    grid.innerHTML = '<p class="muted">正在加载…</p>';
  }
  try {
    const data = await api("/api/cards?view=archive");
    state.cards = data.cards || [];
    state.stats = data.stats || {};
    if (Number.isFinite(data.revision)) {
      state.revision = data.revision;
    }
    render();
    refreshSummary();
  } catch (err) {
    showGridNotice("err", `加载失败：${err.message}`, true);
    toast(`加载失败：${err.message}`, "err");
  }
}

async function refreshData(options = {}) {
  const revision = await refreshDataView(options);
  if (Number.isFinite(revision)) {
    state.revision = revision;
  }
}

function mergeCard(card, created) {
  state.cards = mergeCardList(state.cards, card, { created });
  render();
}

function applyCardChange(data) {
  if (!data?.card) {
    refresh();
    return;
  }
  if (Number.isFinite(data.revision)) {
    state.revision = data.revision;
  }
  mergeCard(data.card, Boolean(data.created));
  refreshSummary();
}

function visibleCards() {
  return selectVisibleCards(state.cards, {
    filter: state.filter,
    query: state.query,
  });
}

/* -------------------------------------------------------------- Rendering */
function render() {
  renderStats();
  renderCards();
}

function renderStats() {
  const cards = state.cards;
  const count = (fn) => cards.filter(fn).length;
  const items = [
    { label: "卡片总数", value: cards.length, cls: "accent" },
    {
      label: "未识别",
      value: count((c) => UNRECOGNIZED_STATUSES.has(c.status)),
      cls: "warn",
    },
    {
      label: "识别中",
      value: count(
        (c) => c.status === "ocr_running" || c.status === "processing"
      ),
      cls: "",
    },
    { label: "已完成", value: count((c) => c.status === "done"), cls: "ok" },
    {
      label: "需复核",
      value: count((c) => c.status === "done" && c.needs_review),
      cls: "warn",
    },
    {
      label: "失败",
      value: count((c) => FAILED_STATUSES.has(c.status)),
      cls: "err",
    },
  ];
  $("#stats").innerHTML = items
    .map(
      (i) => `
    <div class="stat ${i.cls}"><b>${i.value}</b><span>${i.label}</span></div>
  `
    )
    .join("");

  $("#filters").innerHTML = FILTERS.map((f) => {
    const active = state.filter === f.id ? "active" : "";
    return `<button type="button" class="chip ${active}" data-filter="${f.id}">${f.label}</button>`;
  }).join("");
}

function badgeFor(card) {
  const label = card.status_label || state.labels[card.status] || card.status;
  return `<span class="badge" data-status="${esc(card.status)}">${esc(label)}</span>`;
}

function renderCards() {
  const cards = visibleCards();
  const { visible, remaining } = windowItems(cards, state.visibleLimit);
  const grid = $("#grid");
  const note = $("#grid-note");

  grid.innerHTML =
    newCardHtml() + visible.map(cardHtml).join("") + moreCardsHtml(remaining);
  bindNewCard();
  grid.querySelector("[data-load-more]")?.addEventListener("click", () => {
    state.visibleLimit = nextWindowLimit(state.visibleLimit);
    renderCards();
  });

  const filtered = state.cards.length > 0 && cards.length === 0;
  note.classList.toggle("hidden", !filtered);
  note.textContent = filtered
    ? "没有符合条件的卡片，换个关键词或筛选试试。"
    : "";

  grid.querySelectorAll(".card[data-id]").forEach(bindCard);
}

function moreCardsHtml(remaining) {
  if (remaining <= 0) {
    return "";
  }
  return `
    <div class="grid-more">
      <button type="button" class="btn ghost" data-load-more>加载更多（剩余 ${remaining} 张）</button>
    </div>
  `;
}

function newCardHtml() {
  return `
    <article class="card new-card" data-drop="new" title="点击选择图片，或把 1~2 张图拖进来">
      <div class="thumbs">
        <div class="thumb new-thumb">
          <div class="new-inner">
            <div class="new-plus">＋</div>
            <strong>新名片</strong>
            <span>拖 1~2 张图到这里</span>
            <span class="new-hint">或点击选择</span>
          </div>
        </div>
      </div>
    </article>
  `;
}

/* New-card tile: click to pick images, drop files on the whole tile. */
function bindNewCard() {
  const el = $("#grid").querySelector(".new-card");
  if (!el) {
    return;
  }

  el.addEventListener("click", () => {
    state.uploadCardId = null;
    $("#file-input").click();
  });

  el.addEventListener("dragover", (event) => {
    if (!hasFiles(event)) {
      return;
    }
    event.preventDefault();
    event.stopPropagation();
    if (imageFiles(event.dataTransfer).length > 2) {
      event.dataTransfer.dropEffect = "none";
      el.classList.remove("dragover");
      return;
    }
    event.dataTransfer.dropEffect = "copy";
    el.classList.add("dragover");
  });

  el.addEventListener("dragleave", (event) => {
    if (el.contains(event.relatedTarget)) {
      return;
    }
    el.classList.remove("dragover");
  });

  el.addEventListener("drop", async (event) => {
    event.preventDefault();
    event.stopPropagation();
    el.classList.remove("dragover");
    const files = imageFiles(event.dataTransfer);
    if (!files.length) {
      toast("只支持图片文件", "err");
      return;
    }
    await uploadNew(files);
  });
}

/* Existing card: the tile accepts drops; the missing slot targets one card. */
function bindCard(el) {
  const id = el.dataset.id;
  const card = state.cards.find((c) => c.id === id);
  const room = Math.max(0, 2 - (card?.images?.length || 0));

  el.addEventListener("click", () => openArchiveDetail(id));

  el.querySelector(".thumb.placeholder")?.addEventListener("click", (event) => {
    event.stopPropagation();
    if (room <= 0) {
      return;
    }
    state.uploadCardId = id;
    $("#card-file-input").click();
  });

  el.addEventListener("dragover", (event) => {
    if (!hasFiles(event)) {
      return;
    }
    event.preventDefault();
    event.stopPropagation();
    const count = imageFiles(event.dataTransfer).length;
    if (room <= 0 || count > room) {
      event.dataTransfer.dropEffect = "none";
      el.classList.remove("dragover");
      return;
    }
    event.dataTransfer.dropEffect = "copy";
    el.classList.add("dragover");
  });

  el.addEventListener("dragleave", (event) => {
    if (el.contains(event.relatedTarget)) {
      return;
    }
    el.classList.remove("dragover");
  });

  el.addEventListener("drop", async (event) => {
    event.preventDefault();
    event.stopPropagation();
    el.classList.remove("dragover");
    const files = imageFiles(event.dataTransfer);
    if (!files.length) {
      toast("只支持图片文件", "err");
      return;
    }
    if (room <= 0) {
      toast("这张卡已经有 2 张图了，不能再加", "err");
      return;
    }
    if (files.length > room) {
      toast(`这张卡还能再放 ${room} 张，请少选几张`, "err");
      return;
    }
    await uploadToCard(id, files);
  });
}

function cardHtml(card) {
  const images = card.images || [];
  const thumbs = images
    .map(
      (img) => `
    <div class="thumb"><img loading="lazy" src="${img.thumb_url}" alt=""></div>
  `
    )
    .join("");
  const slot =
    images.length < 2
      ? `<div class="thumb placeholder">还差 ${2 - images.length} 张<br>拖图或点击补上</div>`
      : "";
  const review = card.needs_review && card.status === "done" ? "review" : "";
  return `
    <article class="card ${review}" data-id="${card.id}">
      <div class="thumbs">${thumbs}${slot}</div>
      <div class="card-body">
        <div class="card-title">${esc(cardTitle(card))}</div>
        <div class="card-sub">${shortId(card.id)} · ${images.length} 图 · ${esc(fmtTime(card.created_at))}</div>
        <div class="card-foot">
          ${badgeFor(card)}
          ${card.is_duplicate ? '<span class="badge dup">重复</span>' : ""}
          ${card.needs_review ? '<span class="badge review">需复核</span>' : ""}
        </div>
      </div>
    </article>
  `;
}

/* ----------------------------------------------------------------- Detail */
/**
 * Load one card and open it in the archive detail drawer.
 *
 * @param {string} id - Card identifier.
 * @returns {Promise<void>} Resolves after the drawer is rendered.
 */
export async function openArchiveDetail(id) {
  state.detailId = id;
  const panel = $("#detail");
  panel.classList.remove("hidden");
  panel.setAttribute("aria-hidden", "false");
  $("#detail-body").innerHTML = '<p class="muted">加载中…</p>';
  $("#detail-actions").innerHTML = "";
  try {
    const card = await api(`/api/cards/${id}`);
    renderDetail(card);
  } catch (err) {
    $("#detail-body").innerHTML =
      `<div class="notice err">加载失败：${esc(err.message)}</div>`;
  }
}

function closeDetail() {
  state.detailId = null;
  $("#detail").classList.add("hidden");
  $("#detail").setAttribute("aria-hidden", "true");
  $("#detail-actions").innerHTML = "";
}

function captureQualityOptions() {
  const current = readCaptureQuality();
  return CAPTURE_QUALITY_ORDER.map((id) => {
    const selected = id === current ? " selected" : "";
    return `<option value="${id}"${selected}>${CAPTURE_PRESETS[id].label}</option>`;
  }).join("");
}

function renderDetail(card) {
  $("#detail-title").textContent = cardTitle(card) || "卡片详情";
  const idBtn = $("#detail-id");
  idBtn.textContent = `ID ${card.id}`;
  idBtn.onclick = async () => {
    if (await copyText(card.id)) {
      toast("已复制 ID", "ok");
    } else {
      toast("复制失败，请手动选择 ID", "err");
    }
  };

  const images = card.images || [];
  const shots = images
    .map(
      (img, idx) => `
    <div class="shot">
      ${images.length > 1 && card.can_delete ? `<button type="button" class="shot-del" data-del-image="${esc(img.sha256)}" title="删除这张图" aria-label="删除这张图">×</button>` : ""}
      <img src="${img.image_url}" alt="" data-open="${img.image_url}">
      <div class="shot-meta"><span>图 ${idx + 1} · ${esc(img.original_name || "")}</span><span>${img.ocr_status === "done" ? `OCR ${(img.ocr_mean || 0).toFixed(2)}` : "未识别"}</span></div>
      <pre>${esc(img.ocr_text || "（还没有文字）")}</pre>
    </div>
  `
    )
    .join("");

  const reviewed = !!card.reviewed;
  const entries = card.entries || [];
  const entryHtml = entries.length
    ? entries
        .map((entry, idx) => {
          const rows = reviewed
            ? readonlyEntryRows(entry)
            : editableEntryRows(entry);
          const heading =
            entries.length > 1
              ? `<p class="entry-label">第 ${idx + 1} 条</p>`
              : "";
          return `${heading}<table class="table" data-entry-index="${idx}"><tbody>${rows}</tbody></table>`;
        })
        .join("")
    : '<p class="muted">还没有识别字段。点下方「识别」开始识别。</p>';

  const reasons =
    !reviewed && (card.review_reasons || []).length
      ? `<ul class="reasons">${card.review_reasons.map((r) => `<li>${esc(r)}</li>`).join("")}</ul>`
      : "";
  const notices = [];
  if (card.status === "collecting") {
    notices.push(
      `<div class="notice">还差一张图。补上第二张后再点「识别」；单面卡可以直接识别。</div>`
    );
  }
  if (card.status === "stale" && entries.length) {
    notices.push(
      `<div class="notice">字段是上次识别结果，图片已变化，需要重新识别。</div>`
    );
  }
  if (!reviewed && card.status === "ocr_failed") {
    notices.push(
      `<div class="notice err">OCR 没有认出文字，可以换更清晰的照片，或点“重新识别”。</div>`
    );
  }
  if (!reviewed) {
    recentErrors(card.errors, 3).forEach((err) => {
      notices.push(`<div class="notice err">${esc(err)}</div>`);
    });
  }
  if (card.is_duplicate) {
    notices.push(
      `<div class="notice">重复卡：最早的同组卡片是 ${esc(card.duplicate_of)}。</div>`
    );
  }

  const llm = card.llm || {};
  const llmLine = llm.model
    ? `${esc(llm.model)} · ${esc(llm.backend || "")} · ${esc(llm.prompt_version || "")}`
    : "尚未调用 LLM";
  const reviewerLine = card.reviewed
    ? card.reviewer
      ? labelFor(state.userLabels, card.reviewer)
      : "未记录"
    : "未复核";
  const cooperatorLine =
    card.cooperator_label ||
    labelFor(state.userLabels, card.cooperator) ||
    "未指派";
  const uploaderLine = labelFor(state.userLabels, card.created_by) || "未知";

  $("#detail-body").innerHTML = `
    ${notices.join("")}
    <div class="section">
      <h3>归属</h3>
      <p class="muted">合作业务员 ${esc(cooperatorLine)} · 上传者 ${esc(uploaderLine)} · 复核员 ${esc(reviewerLine)}</p>
    </div>
    <div class="section">
      <h3>图片（${images.length}/2）</h3>
      <div class="shots">${shots || '<p class="muted">还没有图片</p>'}</div>
    </div>
    <div class="section">
      <div class="section-head">
        <h3>已知字段 ${entries.length > 1 ? `（${entries.length} 条）` : ""}</h3>
        ${!reviewed && entries.length ? '<button type="button" class="btn mini" data-act="save-fields" disabled>保存字段</button>' : ""}
      </div>
      ${entryHtml}
    </div>
    ${reasons ? `<div class="section"><h3>需复核</h3>${reasons}</div>` : ""}
    <div class="section">
      <h3>模型</h3>
      <p class="muted">${llmLine}</p>
    </div>
    ${
      card.combined_text
        ? `
      <div class="section">
        <h3>OCR 合并原文</h3>
        <div class="shot"><pre>${esc(card.combined_text)}</pre></div>
      </div>`
        : ""
    }
  `;

  const actions = [];
  if (images.length) {
    const label = entries.length ? "重新识别" : "识别";
    actions.push(
      `<button type="button" class="btn primary" data-act="ocr"${reviewed ? " disabled" : ""}>${label}</button>`
    );
    const full = images.length >= 2;
    const fullTitle = "已拍满 2 张，先删掉一张再补";
    actions.push(
      `<label class="capture-quality" title="补拍上传前压缩力度">压缩<select data-capture-quality aria-label="补拍压缩力度">${captureQualityOptions()}</select></label>`
    );
    actions.push(
      `<button type="button" class="btn icon-only" data-act="retake"${full ? " disabled" : ""} title="${full ? fullTitle : "调用相机补拍"}" aria-label="${full ? fullTitle : "补拍"}"><svg class="icon" aria-hidden="true"><use href="#icon-camera"></use></svg></button>`
    );
    actions.push(
      `<button type="button" class="btn icon-only" data-act="add"${full ? " disabled" : ""} title="${full ? fullTitle : "从相册或文件选择补图"}" aria-label="${full ? fullTitle : "补图"}"><svg class="icon" aria-hidden="true"><use href="#icon-image-up"></use></svg></button>`
    );
  }
  if (card.can_delete) {
    actions.push(
      `<button type="button" class="btn danger" data-act="delete">删除</button>`
    );
  }
  actions.push(reviewToggleHtml(card));

  const actionsEl = $("#detail-actions");
  actionsEl.innerHTML = actions.join("");

  actionsEl.querySelectorAll("button").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const act = btn.dataset.act;
      if (act === "retake") {
        if (images.length >= 2) {
          return;
        }
        state.uploadCardId = card.id;
        $("#card-camera-input").click();
        return;
      }
      if (act === "add") {
        if (images.length >= 2) {
          return;
        }
        state.uploadCardId = card.id;
        $("#card-file-input").click();
        return;
      }
      if (act === "delete") {
        if (!confirm("删除后进入回收站（data/trash），确定？")) {
          return;
        }
        try {
          await api(`/api/cards/${card.id}`, { method: "DELETE" });
          closeDetail();
          toast("已移入回收站", "ok");
          refresh();
        } catch (err) {
          toast(`删除失败：${err.message}`, "err");
        }
        return;
      }
      if (act === "ocr") {
        if (card.reviewed) {
          return;
        }
        try {
          const path = entries.length ? "reprocess" : "ocr";
          const res = await api(`/api/cards/${card.id}/${path}`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ provider: selectedProvider() }),
          });
          const result = await finishJob(res.job);
          if (result?.ocr_saved === false) {
            toast("图片没有识别出文字，请换更清晰的照片", "err");
          } else if (result) {
            toast(entries.length ? "已重新识别" : "已识别", "ok");
          }
        } catch (err) {
          toast(`识别失败：${err.message}`, "err");
        }
      }
    });
  });

  const qualitySelect = actionsEl.querySelector("[data-capture-quality]");
  if (qualitySelect) {
    qualitySelect.addEventListener("change", () => {
      const quality = normalizeCaptureQuality(qualitySelect.value);
      const dialogSelect = $("#capture-quality");
      if (dialogSelect) {
        dialogSelect.value = quality;
      }
      try {
        localStorage.setItem(CAPTURE_QUALITY_KEY, quality);
      } catch (_) {
        /* ignore */
      }
    });
  }

  const bodyEl = $("#detail-body");
  const saveBtn = bodyEl.querySelector("[data-act='save-fields']");
  if (saveBtn) {
    bodyEl.querySelectorAll("[data-field]").forEach((input) => {
      input.addEventListener("input", () => {
        saveBtn.disabled = false;
      });
    });
    saveBtn.addEventListener("click", () => {
      saveFields(card.id).catch((err) =>
        toast(`保存失败：${err.message}`, "err")
      );
    });
  }

  const reviewSwitch = actionsEl.querySelector("#review-switch");
  if (reviewSwitch) {
    reviewSwitch.addEventListener("change", async () => {
      const want = reviewSwitch.checked;
      const top = bodyEl.scrollTop;
      reviewSwitch.disabled = true;
      try {
        if (want && saveBtn && !saveBtn.disabled) {
          await saveFields(card.id, { silent: true });
        }
        const res = await api(`/api/cards/${card.id}/review`, {
          method: "PATCH",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ reviewed: want }),
        });
        toast(want ? "已标记为已复核" : "已切换为未复核", "ok");
        await refresh();
        renderDetail(res.card);
        $("#detail-body").scrollTop = top;
      } catch (err) {
        reviewSwitch.checked = !want;
        reviewSwitch.disabled = false;
        toast(`切换失败：${err.message}`, "err");
      }
    });
  }

  bodyEl.querySelectorAll("img[data-open]").forEach((img) => {
    img.addEventListener("click", () =>
      window.open(img.dataset.open, "_blank", "noopener")
    );
  });

  bodyEl.querySelectorAll("[data-del-image]").forEach((btn) => {
    btn.addEventListener("click", (event) => {
      event.stopPropagation();
      deleteImage(card.id, btn.dataset.delImage);
    });
  });
}

function readonlyEntryRows(entry) {
  const rows = ENTRY_FIELDS.filter(([key]) => entry[key]).map(
    ([key, label]) => `<tr><th>${label}</th><td>${esc(entry[key])}</td></tr>`
  );
  return rows.join("") || '<tr><td class="muted" colspan="2">（空）</td></tr>';
}

function editableEntryRows(entry) {
  return ENTRY_FIELDS.map(([key, label]) => {
    const value = esc(entry[key] ?? "");
    const multiline =
      key === "address" || key === "main_business" || key === "qr_wx";
    const input = multiline
      ? `<textarea class="field-input" rows="2" data-field="${key}">${value}</textarea>`
      : `<input class="field-input" data-field="${key}" value="${value}">`;
    return `<tr><th>${label}</th><td>${input}</td></tr>`;
  }).join("");
}

function reviewToggleHtml(card) {
  const disabled = !(card.entries || []).length;
  return `
    <div class="review-toggle${disabled ? " disabled" : ""}" title="${disabled ? "还没有识别字段，不能复核" : "切换复核状态"}">
      <span>${card.reviewed ? "已复核" : "未复核"}</span>
      <label class="switch">
        <input type="checkbox" id="review-switch"${card.reviewed ? " checked" : ""}${disabled ? " disabled" : ""}>
        <span></span>
      </label>
    </div>`;
}

async function saveFields(cardId, { silent = false } = {}) {
  const bodyEl = $("#detail-body");
  const top = bodyEl.scrollTop;
  const entries = [...bodyEl.querySelectorAll("[data-entry-index]")].map(
    (table) => {
      const entry = {};
      table.querySelectorAll("[data-field]").forEach((input) => {
        entry[input.dataset.field] = input.value;
      });
      return entry;
    }
  );
  const res = await api(`/api/cards/${cardId}/fields`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ entries }),
  });
  if (!silent) {
    toast("字段已保存", "ok");
  }
  await refresh();
  renderDetail(res.card);
  bodyEl.scrollTop = top;
  return res.card;
}

async function deleteImage(cardId, sha) {
  if (!confirm("删除这张图？文件会移到 data/trash，可以手动找回。")) {
    return;
  }
  const wasReviewed = !!state.cards.find((card) => card.id === cardId)
    ?.reviewed;
  try {
    await api(`/api/cards/${cardId}/images/${sha}`, { method: "DELETE" });
    toast(
      wasReviewed
        ? "已删除这张图，已取消复核"
        : "已删除这张图，可以重新拖入正确的一张",
      "ok"
    );
    await refresh();
    await openArchiveDetail(cardId);
  } catch (err) {
    toast(`删除失败：${err.message}`, "err");
  }
}

/* ----------------------------------------------------------------- Upload */
function imageFiles(dataTransfer) {
  return [...(dataTransfer?.files || [])].filter((f) =>
    f.type.startsWith("image/")
  );
}

function hasFiles(event) {
  return [...(event.dataTransfer?.types || [])].includes("Files");
}

async function uploadNew(files) {
  if (!files.length) {
    return;
  }
  if (files.length > 2) {
    toast("一次最多 2 张图，请一张卡一次", "err");
    return;
  }
  const fd = new FormData();
  files
    .slice(0, 2)
    .forEach((f) => fd.append("files", f, f.name || `paste-${Date.now()}.png`));
  try {
    const res = await api("/api/cards", { method: "POST", body: fd });
    if (Number.isFinite(res.revision)) {
      state.revision = res.revision;
    }
    const count = res.card?.image_count || 0;
    mergeCard(res.card, res.created);
    refreshSummary();
    const msg = res.created
      ? `已上传（${count} 图），状态：未识别`
      : "这张图已在库中，已合并";
    toast(
      count < 2
        ? `${msg}；补第二张后点「批量识别」`
        : `${msg}，稍后点「批量识别」`,
      "ok"
    );
  } catch (err) {
    toast(`上传失败：${err.message}`, "err");
  }
}

async function uploadToCard(cardId, files) {
  if (!files.length) {
    return;
  }
  const fd = new FormData();
  files.forEach((f) => fd.append("files", f, f.name));
  const wasReviewed = !!state.cards.find((card) => card.id === cardId)
    ?.reviewed;
  try {
    const res = await api(`/api/cards/${cardId}/images`, {
      method: "POST",
      body: fd,
    });
    if (Number.isFinite(res.revision)) {
      state.revision = res.revision;
    }
    mergeCard(res.card, false);
    refreshSummary();
    toast(
      wasReviewed ? "已补图，已取消复核，状态：未识别" : "已补图，状态：未识别",
      "ok"
    );
    if (state.detailId === cardId) {
      await openArchiveDetail(cardId);
    }
  } catch (err) {
    toast(`补图失败：${err.message}`, "err");
  }
}

/* ------------------------------------------------------------------- Jobs */
async function finishJob(jobId) {
  const result = await watchJob(jobId);
  await refresh();
  if (state.detailId) {
    await openArchiveDetail(state.detailId);
  }
  if (activeView === "data") {
    await refreshData();
  }
  return result;
}

function toastExtractResult(result) {
  if (!result) {
    return;
  }
  const skipped = result.skipped_reviewed
    ? `，已复核 ${result.skipped_reviewed} 张跳过`
    : "";
  const single = result.single_image
    ? `，其中单面 ${result.single_image} 张`
    : "";
  if (!result.targets) {
    toast(`没有需要识别的卡片${skipped}`, "ok");
    return;
  }
  const failed = result.failed ? `，失败 ${result.failed}` : "";
  toast(
    `识别 ${result.processed}/${result.targets} 张${single}${failed}${skipped}`,
    result.failed ? "err" : "ok"
  );
}

/* ---------------------------------------------------------- Drag and drop */
/* No full-screen overlay: only the new-card tile and cards accept files. */
window.addEventListener("dragover", (event) => {
  if (!hasFiles(event)) {
    return;
  }
  event.preventDefault();
  const target = event.target.closest?.("[data-drop='new'], .card[data-id]");
  event.dataTransfer.dropEffect = target ? "copy" : "none";
});

window.addEventListener("drop", (event) => {
  if (!hasFiles(event)) {
    return;
  }
  event.preventDefault();
  if (event.target.closest?.("[data-drop='new'], .card[data-id]")) {
    return;
  } // The card handles its own drop.
  toast("请把图片拖到“新名片”框或已有卡片上", "err");
});

/* Paste a screenshot as a new card when focus is not in an input. */
document.addEventListener("paste", (event) => {
  const el = event.target;
  if (
    el?.tagName === "INPUT" ||
    el?.tagName === "TEXTAREA" ||
    el?.isContentEditable
  ) {
    return;
  }
  const files = [...(event.clipboardData?.items || [])]
    .filter((item) => item.kind === "file" && item.type.startsWith("image/"))
    .map((item) => item.getAsFile())
    .filter(Boolean);
  if (!files.length) {
    return;
  }
  event.preventDefault();
  uploadNew(files);
});

/* ----------------------------------------------------------------- Events */
document.addEventListener("click", (event) => {
  const chip = event.target.closest("[data-filter]");
  if (chip) {
    state.filter = chip.dataset.filter;
    state.visibleLimit = LIST_PAGE_SIZE;
    renderStats();
    renderCards();
  }
});

$("#search").addEventListener("input", (event) => {
  state.query = event.target.value;
  state.visibleLimit = LIST_PAGE_SIZE;
  renderCards();
});

$("#file-input").addEventListener("change", async (event) => {
  const files = [...event.target.files];
  event.target.value = "";
  await uploadNew(files);
});

$("#card-file-input").addEventListener("change", async (event) => {
  const files = [...event.target.files];
  event.target.value = "";
  const id = state.uploadCardId;
  state.uploadCardId = null;
  if (!id || !files.length) {
    return;
  }
  const card = state.cards.find((c) => c.id === id);
  const room = Math.max(0, 2 - (card?.images?.length || 0));
  if (room <= 0) {
    toast("这张卡已经有 2 张图了，不能再加", "err");
    return;
  }
  if (files.length > room) {
    toast(`这张卡还能再放 ${room} 张，请少选几张`, "err");
    return;
  }
  await uploadToCard(id, files);
});

$("#card-camera-input").addEventListener("change", async (event) => {
  const file = event.target.files?.[0];
  event.target.value = "";
  const id = state.uploadCardId;
  state.uploadCardId = null;
  if (!id || !file) {
    return;
  }
  const card = state.cards.find((c) => c.id === id);
  const room = Math.max(0, 2 - (card?.images?.length || 0));
  if (room <= 0) {
    toast("这张卡已经有 2 张图了，不能再加", "err");
    return;
  }
  const select = $("#detail-actions [data-capture-quality]");
  const quality = select?.value
    ? normalizeCaptureQuality(select.value)
    : readCaptureQuality();
  const button = $("#detail-actions [data-act='retake']");
  if (button) {
    button.disabled = true;
    button.textContent = "上传中…";
  }
  try {
    const image = await compressImage(file, quality);
    await uploadToCard(id, [image]);
  } catch (err) {
    toast(`补拍失败：${err.message}`, "err");
  } finally {
    if (button?.isConnected) {
      button.disabled = false;
      button.textContent = "补拍";
    }
  }
});

function selectedProvider() {
  return $("#provider-select")?.value || "auto";
}

$("#btn-extract").addEventListener("click", async () => {
  try {
    const res = await api("/api/batch/extract", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        force: false,
        export: false,
        provider: selectedProvider(),
      }),
    });
    toastExtractResult(await finishJob(res.job));
  } catch (err) {
    toast(`启动失败：${err.message}`, "err");
  }
});

$("#btn-force").addEventListener("click", async () => {
  if (
    !confirm(
      "会对所有未复核卡片重新调用 LLM（消耗额度），已复核卡片会跳过，确定？"
    )
  ) {
    return;
  }
  try {
    const res = await api("/api/batch/extract", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        force: true,
        export: false,
        provider: selectedProvider(),
      }),
    });
    toastExtractResult(await finishJob(res.job));
  } catch (err) {
    toast(`启动失败：${err.message}`, "err");
  }
});

$("#detail-close").addEventListener("click", closeDetail);
$("#detail").addEventListener("click", (event) => {
  if (event.target.id === "detail") {
    closeDetail();
  }
});
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape") {
    closeDetail();
  }
});

/* ------------------------------------------------------------------ Views */
function showView(name, { updateHash = true } = {}) {
  const view = VIEWS.includes(name) ? name : "archive";
  activeView = view;
  $("#view-archive").classList.toggle("hidden", view !== "archive");
  $("#view-data").classList.toggle("hidden", view !== "data");
  $("#view-models").classList.toggle("hidden", view !== "models");
  $("#view-users").classList.toggle("hidden", view !== "users");
  $("#view-settings").classList.toggle("hidden", view !== "settings");
  document.querySelectorAll(".nav-item[data-view]").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.view === view);
  });
  refreshSummary();
  if (view === "data") {
    closeDetail();
    resetDataView();
    refreshData({ refreshDetail: true });
  }
  if (view === "models") {
    closeDetail();
    refreshModelsView();
  }
  if (view === "users") {
    closeDetail();
    refreshUsersView();
  }
  if (view === "settings") {
    closeDetail();
    refreshSettingsView();
  }
  if (updateHash && location.hash !== `#${view}`) {
    history.replaceState(null, "", `#${view}`);
  }
}

function bindSidebar() {
  document.querySelectorAll(".nav-item[data-view]").forEach((btn) => {
    btn.addEventListener("click", () => showView(btn.dataset.view));
  });
  window.addEventListener("hashchange", () => {
    showView(location.hash.replace("#", ""), { updateHash: false });
  });
}

/* ---------------------------------------------------------------- Account */
const ROLE_LABELS = { su: "系统管理员", admin: "管理员", user: "普通用户" };

function renderAccount(user) {
  $("#user-name").textContent = user.label || user.username;
  $("#user-role").textContent = ROLE_LABELS[user.role] || user.role;
  $("#user-name").title = user.username;
}

async function logout() {
  try {
    await api("/api/auth/logout", { method: "POST" });
  } catch (_) {
    /* ignore */
  }
  location.replace("/login");
}

function passwordError(message) {
  const el = $("#pw-error");
  if (!message) {
    el.classList.add("hidden");
    return;
  }
  el.textContent = message;
  el.classList.remove("hidden");
}

function openPasswordDialog({ forced = false } = {}) {
  const dialog = $("#password-dialog");
  dialog.dataset.forced = forced ? "1" : "";
  dialog.classList.remove("hidden");
  dialog.setAttribute("aria-hidden", "false");
  $("#password-hint").textContent = forced
    ? "首次登录需要先修改密码，修改后才能继续使用。"
    : "修改后其他设备上的登录会立即失效。";
  $("#pw-cancel").classList.toggle("hidden", forced);
  $("#pw-current").value = "";
  $("#pw-new").value = "";
  $("#pw-confirm").value = "";
  passwordError("");
  $("#pw-current").focus();
}

function closePasswordDialog() {
  const dialog = $("#password-dialog");
  if (dialog.dataset.forced === "1") {
    return;
  }
  dialog.classList.add("hidden");
  dialog.setAttribute("aria-hidden", "true");
}

async function submitPassword(event) {
  event.preventDefault();
  passwordError("");
  const current = $("#pw-current").value;
  const next = $("#pw-new").value;
  const confirm = $("#pw-confirm").value;
  if (!current) {
    return passwordError("请输入当前密码");
  }
  if (next.length < 8) {
    return passwordError("新密码至少 8 位");
  }
  if (next !== confirm) {
    return passwordError("两次输入的新密码不一致");
  }
  const button = $("#password-form button[type='submit']");
  button.disabled = true;
  try {
    const res = await api("/api/auth/password", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ current_password: current, new_password: next }),
    });
    setCsrfToken(res.csrf_token);
    renderAccount(res.user);
    toast("密码已修改", "ok");
    if ($("#password-dialog").dataset.forced === "1") {
      location.reload();
      return;
    }
    closePasswordDialog();
  } catch (err) {
    passwordError(err.message);
  } finally {
    button.disabled = false;
  }
}

function bindAccount() {
  $("#btn-logout").addEventListener("click", logout);
  $("#btn-password").addEventListener("click", () => openPasswordDialog());
  $("#password-form").addEventListener("submit", submitPassword);
  $("#pw-cancel").addEventListener("click", closePasswordDialog);
  $("#password-close").addEventListener("click", closePasswordDialog);
  $("#password-dialog").addEventListener("click", (event) => {
    if (event.target.id === "password-dialog") {
      closePasswordDialog();
    }
  });
}

/* ------------------------------------------------------------------- Boot */
function reportBootError(title, detail = "") {
  if (window.__showBootError) {
    window.__showBootError(title, detail);
  }
  console.error(title, detail);
}

async function requestSession() {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 8000);
  try {
    return await api("/api/auth/me", { signal: controller.signal });
  } finally {
    clearTimeout(timer);
  }
}

async function boot() {
  window.__appBooted = true;
  initTheme();
  initSidebarToggle();
  bindSidebar();
  bindAccount();
  let me;
  try {
    me = await requestSession();
  } catch (err) {
    if (err.status === 401) {
      return;
    }
    const title =
      err.name === "AbortError"
        ? "连接服务器超时"
        : `连接服务器失败：${err.message}`;
    reportBootError(title, "请检查手机与电脑是否在同一网络，然后刷新重试。");
    return;
  }
  setCsrfToken(me.csrf_token);
  renderAccount(me.user);
  startJobPolling();
  initTaskbar();
  initCapture({ onChanged: applyCardChange });
  if (me.user.must_change_password) {
    openPasswordDialog({ forced: true });
    return;
  }
  const isManager = MANAGER_ROLES.has(me.user.role);
  $("#nav-users").classList.toggle("hidden", !isManager);
  $("#nav-settings").classList.toggle("hidden", !isManager);
  if (isManager) {
    VIEWS.push("users", "settings");
    initUsersView({
      isSu: me.user.role === "su",
      currentUsername: me.user.username,
    });
    initSettingsView();
  }
  const [statsResult, directoryResult] = await Promise.all([
    api("/api/stats").catch(() => ({})),
    api("/api/users/directory").catch(() => ({ users: [] })),
  ]);
  const stats = statsResult || {};
  state.labels = stats.labels || {};
  state.userLabels = buildUserLabels(directoryResult?.users);
  initDataView({
    relationshipOptions: stats.relationship_options,
    wechatMarkOptions: stats.wechat_mark_options,
    natureOptions: stats.nature_options,
    currentUsername: me.user.username,
    currentRole: me.user.role,
    userLabels: state.userLabels,
    onOpenArchive: (id) => {
      showView("archive");
      openArchiveDetail(id);
    },
  });
  initModelsView({ isAdmin: isManager });
  await refresh();
  await refreshProviderSelect();
  const initial = location.hash.replace("#", "");
  showView(VIEWS.includes(initial) ? initial : "archive", {
    updateHash: false,
  });
  let intervalBusy = false;
  setInterval(async () => {
    if (isWatching() || intervalBusy) {
      return;
    }
    intervalBusy = true;
    try {
      if (activeView === "models") {
        await refreshModelsView();
        return;
      }
      if (activeView === "users") {
        await refreshUsersView();
        return;
      }
      if (activeView !== "archive" && activeView !== "data") {
        return;
      }
      const summary = await refreshSummary();
      if (!summary || !Number.isFinite(summary.revision)) {
        return;
      }
      if (!Number.isFinite(state.revision)) {
        state.revision = summary.revision;
        return;
      }
      if (summary.revision === state.revision) {
        return;
      }
      if (activeView === "data") {
        await refreshData();
        return;
      }
      const before = JSON.stringify(state.cards.map((c) => c.status));
      await refresh();
      if (
        JSON.stringify(state.cards.map((c) => c.status)) !== before &&
        state.detailId
      ) {
        openArchiveDetail(state.detailId);
      }
    } finally {
      intervalBusy = false;
    }
  }, 6000);
}

boot().catch((err) => {
  reportBootError(
    `页面初始化失败：${err && err.message ? err.message : err}`,
    "请刷新重试；如果反复出现，请把上面的信息反馈给开发者。"
  );
});
