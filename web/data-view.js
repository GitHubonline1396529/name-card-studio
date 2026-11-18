/* 数据视图：左侧列表浏览，右侧详情与实时二维码 */

import { $, api, esc, toast } from "./shared.js";
import { watchJob } from "./jobs.js";

const FIELD_ROWS = [
  ["姓名", "name"],
  ["公司", "company"],
  ["部门", "department"],
  ["职位", "title"],
  ["手机", "mobile"],
  ["座机", "landline"],
  ["传真", "fax"],
  ["邮箱", "email"],
  ["网址", "website"],
  ["微信", "wechat"],
  ["地址", "address"],
  ["主营业务", "main_business"],
];

const RELATIONSHIP_FALLBACK = {
  wechat_contact: ["已加", "待通过", "已拒绝", "未加", "未标记"],
  nature: [
    "已是客户",
    "已是供应商",
    "潜在客户",
    "潜在供应商",
    "无契机",
    "未标记",
  ],
};

const WECHAT_CONTACT_TAGS = {
  "已加": { className: "added", label: "已加微信" },
  "待通过": { className: "pending", label: "待通过" },
  "已拒绝": { className: "rejected", label: "已拒绝" },
  "未加": { className: "not-added", label: "未加微信" },
};

const STATUS_FILTERS = [
  { id: "collecting", label: "待补图", statuses: ["collecting"] },
  { id: "pending", label: "待识别", statuses: ["ocr_pending", "ocr_done"] },
  { id: "running", label: "识别中", statuses: ["ocr_running", "processing"] },
  { id: "stale", label: "需重跑 / 失败", statuses: ["stale", "failed", "ocr_failed"] },
  { id: "done", label: "已完成", statuses: ["done"] },
];

const FILTER_GROUPS = [
  { key: "nature", label: "性质" },
  { key: "wechat_contact", label: "微信联系" },
  {
    key: "has_qr",
    label: "微信二维码",
    options: [
      { value: "yes", label: "有" },
      { value: "no", label: "无" },
    ],
  },
  {
    key: "needs_review",
    label: "需复核",
    options: [
      { value: "yes", label: "是" },
      { value: "no", label: "否" },
    ],
  },
  {
    key: "status",
    label: "卡片状态",
    options: STATUS_FILTERS.map((item) => ({
      value: item.id,
      label: item.label,
    })),
  },
];

const state = {
  cards: [],
  query: "",
  selectedId: null,
  detailSeq: 0,
  detailCard: null,
  onOpenArchive: null,
  relationshipOptions: {
    wechat_contact: [...RELATIONSHIP_FALLBACK.wechat_contact],
    nature: [...RELATIONSHIP_FALLBACK.nature],
  },
  filters: {
    nature: new Set(),
    wechat_contact: new Set(),
    has_qr: new Set(),
    needs_review: new Set(),
    status: new Set(),
  },
};

export function initDataView(options = {}) {
  state.onOpenArchive = options.onOpenArchive || null;
  if (Array.isArray(options.relationshipOptions?.wechat_contact)) {
    state.relationshipOptions.wechat_contact =
      options.relationshipOptions.wechat_contact;
  }
  if (Array.isArray(options.relationshipOptions?.nature)) {
    state.relationshipOptions.nature = options.relationshipOptions.nature;
  }

  $("#data-search").addEventListener("input", (event) => {
    state.query = event.target.value;
    applyFilters();
  });
  $("#data-list").addEventListener("click", (event) => {
    const item = event.target.closest("[data-card-id]");
    if (item) openEntry(item.dataset.cardId);
  });
  $("#data-detail").addEventListener("click", async (event) => {
    const relationship = event.target.closest("[data-rel-field][data-rel-value]");
    if (relationship) {
      await saveRelationship(
        relationship.dataset.relCard,
        relationship.dataset.relField,
        relationship.dataset.relValue,
      );
      return;
    }
    const copy = event.target.closest("[data-copy]");
    if (copy) {
      try {
        await navigator.clipboard.writeText(copy.dataset.copy);
        toast("已复制", "ok");
      } catch (_) {
        toast(copy.dataset.copy);
      }
      return;
    }
    const archive = event.target.closest("[data-open-archive]");
    if (archive && state.onOpenArchive) {
      state.onOpenArchive(archive.dataset.openArchive);
    }
  });

  $("#data-filter-toggle").addEventListener("click", (event) => {
    event.stopPropagation();
    toggleFilterPanel();
  });
  $("#data-filter-panel").addEventListener("click", (event) => {
    const option = event.target.closest(
      "[data-filter-group][data-filter-value]",
    );
    if (option) {
      toggleFilter(option.dataset.filterGroup, option.dataset.filterValue);
      return;
    }
    if (event.target.closest("[data-filter-clear]")) clearFilters();
    event.stopPropagation();
  });
  document.addEventListener("click", (event) => {
    if (
      !event.target.closest?.("#data-filter-panel") &&
      !event.target.closest?.("#data-filter-toggle")
    ) {
      closeFilterPanel();
    }
  });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") closeFilterPanel();
  });

  $("#btn-data-export").addEventListener("click", exportExcel);

  renderFilterPanel();
}

async function exportExcel() {
  const btn = $("#btn-data-export");
  btn.disabled = true;
  try {
    const res = await api("/api/batch/export", { method: "POST" });
    const result = await watchJob(res.job);
    if (result?.exported) {
      toast("Excel 已生成，开始下载", "ok");
      const link = document.createElement("a");
      link.href = "/api/export/download";
      link.download = "";
      document.body.appendChild(link);
      link.click();
      link.remove();
    }
  } catch (err) {
    toast(`导出失败：${err.message}`, "err");
  } finally {
    btn.disabled = false;
  }
}

export async function refreshDataView({ refreshDetail = false } = {}) {
  try {
    const data = await api("/api/cards");
    state.cards = data.cards || [];
    if (state.selectedId && !state.cards.some((c) => c.id === state.selectedId)) {
      state.selectedId = null;
      state.detailCard = null;
    }
    renderList();
    await ensureSelection({ refreshDetail });
  } catch (err) {
    $("#data-list").innerHTML = `<div class="notice err">加载失败：${esc(err.message)}</div>`;
  }
}

function applyFilters() {
  renderList();
  ensureSelection();
}

function filteredCards() {
  const q = state.query.trim().toLowerCase();
  return state.cards.filter((card) => {
    if (!matchesFilters(card)) return false;
    if (!q) return true;
    const hay = [
      card.id,
      card.label,
      card.wechat_contact,
      card.nature,
      ...(card.entries || []).flatMap((entry) => [
        entry.name,
        entry.company,
        entry.main_business,
        entry.mobile,
        entry.wechat,
      ]),
    ].join(" ").toLowerCase();
    return hay.includes(q);
  });
}

function matchesFilters(card) {
  const filters = state.filters;
  if (
    filters.nature.size &&
    !filters.nature.has(card.nature || "未标记")
  ) {
    return false;
  }
  if (
    filters.wechat_contact.size &&
    !filters.wechat_contact.has(card.wechat_contact || "未标记")
  ) {
    return false;
  }
  if (filters.has_qr.size) {
    const hasQr = (card.entries || []).some((entry) => entry.has_qr);
    if (!filters.has_qr.has(hasQr ? "yes" : "no")) return false;
  }
  if (filters.needs_review.size) {
    const key = card.needs_review ? "yes" : "no";
    if (!filters.needs_review.has(key)) return false;
  }
  if (filters.status.size && !filters.status.has(statusGroup(card.status))) {
    return false;
  }
  return true;
}

function statusGroup(status) {
  const group = STATUS_FILTERS.find((item) => item.statuses.includes(status));
  return group ? group.id : "other";
}

function hasActiveFilters() {
  return Object.values(state.filters).some((selected) => selected.size > 0);
}

async function ensureSelection({ refreshDetail = false } = {}) {
  const visible = filteredCards();
  const current = visible.find((card) => card.id === state.selectedId);
  if (!current) {
    if (visible.length) {
      await openEntry(visible[0].id);
      return;
    }
    state.selectedId = null;
    state.detailCard = null;
    const message = state.cards.length
      ? "没有符合筛选条件的卡片。"
      : "卡片库还是空的，先去「名片归档」拖入名片。";
    $("#data-detail").innerHTML = `<div class="data-empty">${message}</div>`;
    return;
  }
  if (refreshDetail) await openEntry(current.id);
}

function renderList() {
  const cards = filteredCards();
  const recognized = state.cards.filter((card) => (card.entries || []).length).length;
  const filtered = hasActiveFilters() || Boolean(state.query.trim());
  $("#data-count").textContent = filtered
    ? `共 ${state.cards.length} 张 · 已识别 ${recognized} 张 · 筛选后 ${cards.length} 张`
    : `共 ${state.cards.length} 张 · 已识别 ${recognized} 张`;

  const list = $("#data-list");
  if (!cards.length) {
    list.innerHTML = state.cards.length
      ? '<p class="data-empty">没有符合条件的卡片，换个关键词或筛选条件试试。</p>'
      : '<p class="data-empty">卡片库还是空的，先去「名片归档」拖入名片。</p>';
    return;
  }
  list.innerHTML = cards.map(itemHtml).join("");
}

function itemHtml(card) {
  const entry = (card.entries || [])[0] || {};
  const recognized = Boolean(entry.name || entry.company || entry.main_business);
  const name = entry.name || card.label || "未识别";
  const company = entry.company || (recognized ? "未填写公司" : "还没有识别结果");
  const business = entry.main_business || (recognized ? "暂无主营业务" : "去名片归档处理这条数据");
  const tags = [];
  if (card.nature && card.nature !== "未标记") {
    tags.push(`<span class="tag nature">${esc(card.nature)}</span>`);
  }
  const wechatTag = WECHAT_CONTACT_TAGS[card.wechat_contact];
  if (wechatTag) {
    tags.push(
      `<span class="tag ${wechatTag.className}">${wechatTag.label}</span>`,
    );
  }
  if (entry.has_qr) tags.push('<span class="tag">微信二维码</span>');
  const active = card.id === state.selectedId ? "active" : "";
  return `
    <button class="data-item ${active}" data-card-id="${card.id}">
      <div class="data-item-top">
        <strong>${esc(name)}</strong>
        <span class="badge" data-status="${esc(card.status)}">${esc(card.status_label || card.status)}</span>
      </div>
      <div class="data-item-company">${esc(company)}</div>
      <div class="data-item-business">${esc(business)}</div>
      ${tags.length ? `<div class="data-item-tags">${tags.join("")}</div>` : ""}
    </button>
  `;
}

async function openEntry(cardId) {
  state.selectedId = cardId;
  renderList();
  const seq = ++state.detailSeq;
  $("#data-detail").innerHTML = '<p class="muted">加载中…</p>';
  try {
    const card = await api(`/api/cards/${cardId}`);
    if (seq !== state.detailSeq) return;
    state.detailCard = card;
    renderDetail(card);
  } catch (err) {
    if (seq !== state.detailSeq) return;
    $("#data-detail").innerHTML = `<div class="notice err">加载失败：${esc(err.message)}</div>`;
  }
}

function renderDetail(card) {
  const entries = card.entries || [];
  const head = `
    <header class="data-detail-head">
      <div class="data-detail-title">
        <h2>${esc(displayName(card))}</h2>
        <p class="muted">${esc(displayCompany(card))}</p>
        <button class="id-copy" data-copy="${card.id}" title="点击复制 ID">ID ${card.id}</button>
      </div>
      <div class="data-detail-side">
        <button class="btn data-archive-link" data-open-archive="${card.id}">在名片归档中查看</button>
        <div class="data-detail-badges">
          <span class="badge" data-status="${esc(card.status)}">${esc(card.status_label || card.status)}</span>
          ${card.needs_review ? '<span class="badge review">需复核</span>' : ""}
        </div>
      </div>
    </header>
  `;

  const notices = [];
  if (!entries.length) {
    notices.push('<div class="notice">还没有识别结果。可以到「名片归档」打开这张卡执行识别。</div>');
  }
  if (!card.reviewed) {
    (card.errors || []).slice(-2).forEach((err) => {
      notices.push(`<div class="notice err">${esc(err)}</div>`);
    });
  }

  const sections = entries
    .map((entry, idx) => entrySection(card, entry, idx, entries.length))
    .join("");
  const reasons = (card.review_reasons || []).length
    ? `<section class="data-entry">
        <h3>需复核</h3>
        <ul class="reasons">${card.review_reasons.map((r) => `<li>${esc(r)}</li>`).join("")}</ul>
      </section>`
    : "";

  $("#data-detail").innerHTML = `
    ${head}
    ${notices.join("")}
    ${relationshipSection(card)}
    ${sections}
    ${reasons}
  `;
  bindQrFallbacks();
}

function relationshipSection(card) {
  const wechat = card.wechat_contact || "未标记";
  const nature = card.nature || "未标记";
  return `
    <section class="data-entry relationship-card">
      <div class="data-entry-head">
        <h3>跟进状态</h3>
        <span class="muted">手动标记，重跑识别不会丢失</span>
      </div>
      <div class="choice-row">
        <span class="choice-label">微信联系</span>
        <div class="choice-group">
          ${choiceButtons(
            card.id,
            "wechat_contact",
            state.relationshipOptions.wechat_contact,
            wechat,
          )}
        </div>
      </div>
      <div class="choice-row">
        <span class="choice-label">性质</span>
        <div class="choice-group">
          ${choiceButtons(
            card.id,
            "nature",
            state.relationshipOptions.nature,
            nature,
          )}
        </div>
      </div>
    </section>
  `;
}

function choiceButtons(cardId, field, options, current) {
  return options
    .map(
      (value) => `
        <button class="choice ${value === current ? "active" : ""}" type="button"
          data-rel-card="${cardId}" data-rel-field="${field}"
          data-rel-value="${esc(value)}"
          aria-pressed="${value === current}">${esc(value)}</button>
      `,
    )
    .join("");
}

async function saveRelationship(cardId, field, value) {
  if (!cardId) return;
  const card = state.cards.find((item) => item.id === cardId);
  if (!card || (card[field] || "未标记") === value) return;
  const previous = card[field];
  card[field] = value;
  if (state.detailCard?.id === cardId) state.detailCard[field] = value;
  paintRelationship();
  renderList();
  try {
    const data = await api(`/api/cards/${cardId}/relationship`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ [field]: value }),
    });
    if (data?.card) {
      card.wechat_contact = data.card.wechat_contact;
      card.nature = data.card.nature;
      if (state.detailCard?.id === cardId) {
        state.detailCard.wechat_contact = data.card.wechat_contact;
        state.detailCard.nature = data.card.nature;
      }
      paintRelationship();
      renderList();
    }
    toast("已保存", "ok");
  } catch (err) {
    card[field] = previous;
    if (state.detailCard?.id === cardId) {
      state.detailCard[field] = previous;
    }
    paintRelationship();
    renderList();
    toast(`保存失败：${err.message}`, "err");
  }
}

function paintRelationship() {
  const card = state.detailCard;
  if (!card) return;
  $("#data-detail").querySelectorAll("[data-rel-field]").forEach((button) => {
    const active =
      (card[button.dataset.relField] || "未标记") ===
      button.dataset.relValue;
    button.classList.toggle("active", active);
    button.setAttribute("aria-pressed", String(active));
  });
}

function renderFilterPanel() {
  const panel = $("#data-filter-panel");
  panel.innerHTML =
    FILTER_GROUPS.map((group) => {
      const selected = state.filters[group.key];
      const options = normalizeOptions(groupOptions(group));
      return `
        <div class="filter-group">
          <div class="filter-group-label">${group.label}</div>
          <div class="filter-options">
            ${options
              .map(
                (option) => `
                  <button class="filter-option ${selected.has(option.value) ? "active" : ""}"
                    type="button" data-filter-group="${group.key}"
                    data-filter-value="${esc(option.value)}"
                    aria-pressed="${selected.has(option.value)}">${esc(option.label)}</button>
                `,
              )
              .join("")}
          </div>
        </div>
      `;
    }).join("") +
    `
      <div class="filter-actions">
        <button class="btn ghost filter-clear" type="button" data-filter-clear>清除筛选</button>
      </div>
    `;
  updateFilterBadge();
}

function groupOptions(group) {
  if (group.key === "nature") return state.relationshipOptions.nature;
  if (group.key === "wechat_contact") {
    return state.relationshipOptions.wechat_contact;
  }
  return group.options || [];
}

function normalizeOptions(options) {
  return options.map((option) =>
    typeof option === "string"
      ? { value: option, label: option }
      : option,
  );
}

function toggleFilter(group, value) {
  const selected = state.filters[group];
  if (!selected) return;
  if (selected.has(value)) selected.delete(value);
  else selected.add(value);
  renderFilterPanel();
  applyFilters();
}

function clearFilters() {
  Object.values(state.filters).forEach((selected) => selected.clear());
  renderFilterPanel();
  applyFilters();
}

function updateFilterBadge() {
  const total = Object.values(state.filters).reduce(
    (sum, selected) => sum + selected.size,
    0,
  );
  const button = $("#data-filter-toggle");
  const badge = $("#data-filter-count");
  button.classList.toggle("active", total > 0);
  badge.textContent = String(total);
  badge.classList.toggle("hidden", total === 0);
}

function toggleFilterPanel() {
  const panel = $("#data-filter-panel");
  const hidden = panel.classList.toggle("hidden");
  $("#data-filter-toggle").setAttribute("aria-expanded", String(!hidden));
}

function closeFilterPanel() {
  const panel = $("#data-filter-panel");
  if (!panel || panel.classList.contains("hidden")) return;
  panel.classList.add("hidden");
  $("#data-filter-toggle").setAttribute("aria-expanded", "false");
}

function entrySection(card, entry, entryIndex, total) {
  const links = String(entry.qr_wx || "")
    .split(/\r?\n/)
    .map((link) => link.trim())
    .filter(Boolean);
  const qrCards = links.map((link, qrIndex) => `
    <div class="qr-tile">
      <img src="/api/cards/${card.id}/qr/${entryIndex}/${qrIndex}" alt="微信二维码" loading="lazy">
      <span class="qr-label">二维码 ${qrIndex + 1}</span>
      <button class="btn ghost qr-copy" data-copy="${esc(link)}">复制链接</button>
    </div>
  `).join("");
  const qrSection = links.length
    ? `<div class="qr-grid">${qrCards}</div>
       <p class="muted">微信好友链接不能直接在浏览器打开，请用手机扫码添加。</p>`
    : `<div class="qr-empty">${
        entry.wechat
          ? `微信号：<b>${esc(entry.wechat)}</b>
             <button class="btn ghost" data-copy="${esc(entry.wechat)}">复制微信号</button>`
          : "这张名片没有识别到微信二维码。"
      }</div>`;
  const type = entry.qr_wx_type ? `<span class="tag">${esc(entry.qr_wx_type)}</span>` : "";
  const heading = total > 1 ? `第 ${entryIndex + 1} 条名片信息` : "名片信息";

  return `
    <section class="data-entry">
      <div class="data-entry-head">
        <h3>${heading}</h3>
        ${type}
      </div>
      <h4 class="data-subhead">微信二维码</h4>
      ${qrSection}
      <h4 class="data-subhead">字段详情</h4>
      ${fieldTable(entry)}
    </section>
  `;
}

function fieldTable(entry) {
  const rows = FIELD_ROWS
    .map(([label, key]) => [label, key, entry[key]])
    .filter(([, , value]) => String(value ?? "").trim() !== "");
  if (!rows.length) return '<p class="muted">还没有可展示的字段。</p>';
  const body = rows.map(([label, key, value]) => `
    <tr><th>${label}</th><td>${cell(key, value)}</td></tr>
  `).join("");
  return `<table class="table data-table"><tbody>${body}</tbody></table>`;
}

function cell(key, value) {
  const text = String(value ?? "");
  if (key === "email") {
    return `<a href="mailto:${esc(text)}">${esc(text)}</a>`;
  }
  if (key === "website") {
    const href = /^https?:\/\//i.test(text) ? text : `https://${text}`;
    return `<a href="${esc(href)}" target="_blank" rel="noreferrer">${esc(text)}</a>`;
  }
  if (key === "mobile") {
    return `<a href="tel:${esc(text)}">${esc(text)}</a>`;
  }
  return esc(text);
}

function displayName(card) {
  const entry = (card.entries || [])[0] || {};
  return entry.name || card.label || "未识别";
}

function displayCompany(card) {
  const entry = (card.entries || [])[0] || {};
  return entry.company || "未填写公司";
}

function bindQrFallbacks() {
  $("#data-detail").querySelectorAll(".qr-tile img").forEach((img) => {
    img.addEventListener("error", () => {
      const tile = img.closest(".qr-tile");
      if (tile) tile.classList.add("qr-failed");
    });
  });
}
