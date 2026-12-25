/* Data view: list browsing, detail panel and live QR codes. */

import {
  $,
  api,
  copyText,
  esc,
  onMediaChange,
  recentErrors,
  toast,
} from "./shared.js";
import {
  DATA_STATUS_FILTERS,
  cooperatorAction,
  cooperatorLabel,
  countFilterValues,
  createEmptyFilters,
  filterCooperatorOptions,
  matchesDataFilters,
  toggleFilterValue,
} from "./data-view-model.js";
import { watchJob } from "./jobs.js";
import {
  LIST_PAGE_SIZE,
  nextWindowLimit,
  windowItems,
} from "./list-window-model.js";
import { labelFor, userSearchText } from "./user-directory-model.js";

const MOBILE_DATA = window.matchMedia("(max-width: 960px)");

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
  已加: { className: "added", label: "已加微信" },
  待通过: { className: "pending", label: "待通过" },
  已拒绝: { className: "rejected", label: "已拒绝" },
  未加: { className: "not-added", label: "未加微信" },
};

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
    key: "is_duplicate",
    label: "重复",
    options: [
      { value: "yes", label: "是" },
      { value: "no", label: "否" },
    ],
  },
  {
    key: "status",
    label: "卡片状态",
    options: DATA_STATUS_FILTERS.map((item) => ({
      value: item.id,
      label: item.label,
    })),
  },
];

const state = {
  cards: [],
  query: "",
  listLimit: LIST_PAGE_SIZE,
  selectedId: null,
  detailSeq: 0,
  detailCard: null,
  listScrollTop: 0,
  onOpenArchive: null,
  scope: "my",
  currentUsername: "",
  currentRole: "user",
  userLabels: {},
  cooperatorCardId: null,
  cooperatorUsers: [],
  cooperatorQuery: "",
  cooperatorSelected: "",
  cooperatorReturnFocus: null,
  relationshipOptions: {
    wechat_contact: [...RELATIONSHIP_FALLBACK.wechat_contact],
    nature: [...RELATIONSHIP_FALLBACK.nature],
  },
  filters: createEmptyFilters(FILTER_GROUPS.map((group) => group.key)),
};

function isMobileData() {
  return MOBILE_DATA.matches;
}

function setDetailOpen(open, { restoreList = true, focus = true } = {}) {
  const view = $("#view-data");
  const wasOpen = view.classList.contains("detail-open");
  if (open === wasOpen) {
    return;
  }
  if (open) {
    state.listScrollTop = window.scrollY;
    view.classList.add("detail-open");
    $("#data-detail").scrollTop = 0;
    window.scrollTo(0, 0);
    if (focus) {
      $("#data-back").focus({ preventScroll: true });
    }
    return;
  }
  view.classList.remove("detail-open");
  if (!restoreList) {
    return;
  }
  const item = state.selectedId
    ? $(`#data-list [data-card-id="${state.selectedId}"]`)
    : null;
  if (item) {
    item.scrollIntoView({ block: "center" });
    if (focus) {
      item.focus({ preventScroll: true });
    }
    return;
  }
  window.scrollTo(0, state.listScrollTop);
}

/**
 * Bind the data view once and apply server-provided filter options.
 *
 * @param {object} [options] - View options.
 * @param {(id: string) => void} [options.onOpenArchive] - Open a card in the
 * archive view.
 * @param {object} [options.relationshipOptions] - WeChat and nature options.
 * @param {string[]} [options.wechatMarkOptions] - Legacy WeChat option list.
 * @param {string[]} [options.natureOptions] - Legacy nature option list.
 * @param {string} [options.currentUsername] - Login name of the viewer.
 * @param {string} [options.currentRole] - Role of the viewer.
 * @param {Object<string, string>} [options.userLabels] - Display labels.
 * @returns {void}
 */
export function initDataView(options = {}) {
  state.onOpenArchive = options.onOpenArchive || null;
  state.currentUsername = options.currentUsername || "";
  state.currentRole = options.currentRole || "user";
  state.userLabels = options.userLabels || {};
  if (Array.isArray(options.relationshipOptions?.wechat_contact)) {
    state.relationshipOptions.wechat_contact =
      options.relationshipOptions.wechat_contact;
  } else if (Array.isArray(options.wechatMarkOptions)) {
    state.relationshipOptions.wechat_contact = options.wechatMarkOptions;
  }
  if (Array.isArray(options.relationshipOptions?.nature)) {
    state.relationshipOptions.nature = options.relationshipOptions.nature;
  } else if (Array.isArray(options.natureOptions)) {
    state.relationshipOptions.nature = options.natureOptions;
  }

  $("#data-search").addEventListener("input", (event) => {
    state.query = event.target.value;
    applyFilters();
  });
  $("#data-list").addEventListener("click", (event) => {
    const more = event.target.closest("[data-load-more]");
    if (more) {
      state.listLimit = nextWindowLimit(state.listLimit);
      renderList();
      $("#data-list [data-load-more]")?.focus({ preventScroll: true });
      return;
    }
    const item = event.target.closest("[data-card-id]");
    if (item) {
      openEntry(item.dataset.cardId);
    }
  });
  $("#data-detail").addEventListener("click", async (event) => {
    const cooperator = event.target.closest("[data-cooperator-open]");
    if (cooperator) {
      await openCooperatorDialog(cooperator.dataset.cooperatorOpen);
      return;
    }
    const remove = event.target.closest("[data-delete-card]");
    if (remove) {
      await deleteCard(remove.dataset.deleteCard);
      return;
    }
    const relationship = event.target.closest(
      "[data-rel-field][data-rel-value]"
    );
    if (relationship) {
      await saveRelationship(
        relationship.dataset.relCard,
        relationship.dataset.relField,
        relationship.dataset.relValue
      );
      return;
    }
    const copy = event.target.closest("[data-copy]");
    if (copy) {
      if (await copyText(copy.dataset.copy)) {
        toast("已复制", "ok");
      } else {
        toast("复制失败，请手动选择", "err");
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
    // Re-rendering removes the clicked node, which makes the document-level
    // outside-click check treat it as detached and close the panel.
    event.stopPropagation();
    if (event.target.closest("[data-filter-close]")) {
      closeFilterPanel({ restoreFocus: true });
      return;
    }
    const scope = event.target.closest("[data-mark-scope]");
    if (scope) {
      state.scope = scope.dataset.markScope === "team" ? "team" : "my";
      renderFilterPanel({ focus: { scope: state.scope } });
      applyFilters();
      return;
    }
    const option = event.target.closest(
      "[data-filter-group][data-filter-value][data-filter-mode]"
    );
    if (option) {
      toggleFilter(
        option.dataset.filterGroup,
        option.dataset.filterValue,
        option.dataset.filterMode
      );
      return;
    }
    if (event.target.closest("[data-filter-clear]")) {
      clearFilters();
    }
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
    if (event.key !== "Escape") {
      return;
    }
    if (!$("#cooperator-dialog").classList.contains("hidden")) {
      closeCooperatorDialog();
      return;
    }
    closeFilterPanel();
    if (isMobileData()) {
      setDetailOpen(false);
    }
  });

  $("#data-back").addEventListener("click", () => setDetailOpen(false));
  onMediaChange(MOBILE_DATA, (event) => {
    if (!event.matches) {
      setDetailOpen(false, { restoreList: false, focus: false });
    }
  });
  $("#btn-data-export").addEventListener("click", exportExcel);
  $("#cooperator-dialog-close").addEventListener(
    "click",
    closeCooperatorDialog
  );
  $("#cooperator-cancel").addEventListener("click", closeCooperatorDialog);
  $("#cooperator-save").addEventListener("click", saveCooperator);
  $("#cooperator-clear").addEventListener("click", clearCooperatorSelection);
  $("#cooperator-search").addEventListener("input", (event) => {
    state.cooperatorQuery = event.target.value;
    renderCooperatorOptions();
  });
  $("#cooperator-list").addEventListener("click", (event) => {
    const option = event.target.closest("[data-cooperator-user]");
    if (!option) {
      return;
    }
    state.cooperatorSelected = option.dataset.cooperatorUser;
    renderCooperatorOptions();
    const selected = [
      ...$("#cooperator-list").querySelectorAll("[data-cooperator-user]"),
    ].find((item) => item.dataset.cooperatorUser === state.cooperatorSelected);
    selected?.focus();
  });
  $("#cooperator-dialog").addEventListener("click", (event) => {
    if (event.target.id === "cooperator-dialog") {
      closeCooperatorDialog();
    }
  });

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

/**
 * Return the mobile data view to the list panel.
 *
 * @returns {void}
 */
export function resetDataView() {
  state.listLimit = LIST_PAGE_SIZE;
  setDetailOpen(false, { restoreList: false, focus: false });
}

/**
 * Reload the card list and keep the current selection when possible.
 *
 * @param {object} [options] - Refresh options.
 * @param {boolean} [options.refreshDetail] - Reload the selected detail card.
 * @returns {Promise<number | null>} Card snapshot revision, or `null` after
 *     an error.
 */
export async function refreshDataView(options = {}) {
  const { refreshDetail = false } = options;
  try {
    const data = await api("/api/cards?view=data");
    state.cards = data.cards || [];
    state.listLimit = LIST_PAGE_SIZE;
    if (
      state.selectedId &&
      !state.cards.some((c) => c.id === state.selectedId)
    ) {
      state.selectedId = null;
      state.detailCard = null;
    }
    renderList();
    await ensureSelection({ refreshDetail });
    return data.revision ?? null;
  } catch (err) {
    $("#data-list").innerHTML =
      `<div class="notice err">加载失败：${esc(err.message)}</div>`;
    return null;
  }
}

function applyFilters() {
  state.listLimit = LIST_PAGE_SIZE;
  renderList();
  ensureSelection();
}

function filteredCards() {
  const q = state.query.trim().toLowerCase();
  return state.cards.filter((card) => {
    if (!matchesDataFilters(card, state.filters, { scope: state.scope })) {
      return false;
    }
    if (!q) {
      return true;
    }
    const markUsers = Object.values(card.wechat_mark_summary || {}).flat();
    const hay = [
      card.id,
      card.label,
      card.my_wechat_contact,
      card.nature,
      card.cooperator,
      card.cooperator_label,
      card.created_by,
      card.reviewer,
      ...markUsers,
      ...[card.cooperator, card.created_by, card.reviewer, ...markUsers].map(
        (username) => userSearchText(state.userLabels, username)
      ),
      ...(card.entries || []).flatMap((entry) => [
        entry.name,
        entry.company,
        entry.main_business,
        entry.mobile,
        entry.wechat,
      ]),
    ]
      .join(" ")
      .toLowerCase();
    return hay.includes(q);
  });
}

function hasActiveFilters() {
  return countFilterValues(state.filters) > 0;
}

async function ensureSelection({ refreshDetail = false } = {}) {
  const visible = filteredCards();
  const current = visible.find((card) => card.id === state.selectedId);
  const mobile = isMobileData();
  if (current) {
    if (refreshDetail && !mobile) {
      await openEntry(current.id);
    }
    return;
  }
  state.selectedId = null;
  state.detailCard = null;
  if (mobile) {
    setDetailOpen(false, { restoreList: false, focus: false });
    if (visible.length) {
      return;
    }
  } else if (visible.length) {
    await openEntry(visible[0].id);
    return;
  }
  const message = state.cards.length
    ? "没有符合筛选条件的卡片。"
    : "卡片库还是空的，先去「名片归档」拖入名片。";
  $("#data-detail").innerHTML = `<div class="data-empty">${message}</div>`;
}

function renderList() {
  const cards = filteredCards();
  const recognized = state.cards.filter(
    (card) => (card.entries || []).length
  ).length;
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
  const { visible, remaining } = windowItems(cards, state.listLimit);
  list.innerHTML = visible.map(itemHtml).join("") + moreDataHtml(remaining);
}

function moreDataHtml(remaining) {
  if (remaining <= 0) {
    return "";
  }
  return `
    <div class="data-more">
      <button type="button" class="btn ghost" data-load-more>加载更多（剩余 ${remaining} 张）</button>
    </div>
  `;
}

function itemHtml(card) {
  const entry = (card.entries || [])[0] || {};
  const recognized = Boolean(
    entry.name || entry.company || entry.main_business
  );
  const name = entry.name || card.label || "未识别";
  const company =
    entry.company || (recognized ? "未填写公司" : "还没有识别结果");
  const business =
    entry.main_business ||
    (recognized ? "暂无主营业务" : "去名片归档处理这条数据");
  const tags = [];
  if (card.nature && card.nature !== "未标记") {
    tags.push(`<span class="tag nature">${esc(card.nature)}</span>`);
  }
  if (card.cooperator) {
    tags.push(
      `<span class="tag cooperator">合作 · ${esc(cooperatorLabel(card))}</span>`
    );
  }
  const wechatTag = WECHAT_CONTACT_TAGS[card.my_wechat_contact];
  if (wechatTag) {
    tags.push(
      `<span class="tag ${wechatTag.className}">${wechatTag.label}</span>`
    );
  }
  if (entry.has_qr) {
    tags.push('<span class="tag">微信二维码</span>');
  }
  if (card.is_duplicate) {
    tags.push('<span class="tag dup">重复卡</span>');
  }
  const active = card.id === state.selectedId ? "active" : "";
  return `
    <button type="button" class="data-item ${active}" data-card-id="${card.id}">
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
  if (isMobileData()) {
    setDetailOpen(true);
  }
  const seq = ++state.detailSeq;
  $("#data-detail").innerHTML = '<p class="muted">加载中…</p>';
  try {
    const card = await api(`/api/cards/${cardId}`);
    if (seq !== state.detailSeq) {
      return;
    }
    state.detailCard = card;
    renderDetail(card);
  } catch (err) {
    if (seq !== state.detailSeq) {
      return;
    }
    $("#data-detail").innerHTML =
      `<div class="notice err">加载失败：${esc(err.message)}</div>`;
  }
}

function renderDetail(card) {
  const entries = card.entries || [];
  const metaBits = [];
  if (card.created_by) {
    metaBits.push(`上传者 ${esc(labelFor(state.userLabels, card.created_by))}`);
  }
  if (card.reviewed) {
    metaBits.push(
      card.reviewer
        ? `复核员 ${esc(labelFor(state.userLabels, card.reviewer))}`
        : "已复核"
    );
  } else {
    metaBits.push("未复核");
  }
  if (card.created_at) {
    metaBits.push(`创建于 ${esc(shortTime(card.created_at))}`);
  }
  const duplicateBadge = card.is_duplicate
    ? `<span class="badge dup" title="与 ${esc(card.duplicate_of)} 重复">重复卡</span>`
    : "";
  const head = `
    <header class="data-detail-head">
      <div class="data-detail-title">
        <h2>${esc(displayName(card))}</h2>
        <p class="muted">${esc(displayCompany(card))}</p>
        <p class="data-meta">${metaBits.join(" · ")}</p>
        <button type="button" class="id-copy" data-copy="${card.id}" title="点击复制 ID">ID ${card.id}</button>
      </div>
      <div class="data-detail-side">
        ${card.can_delete ? `<button type="button" class="btn danger" data-delete-card="${card.id}">删除卡片</button>` : ""}
        <button type="button" class="btn data-archive-link" data-open-archive="${card.id}">在名片归档中查看</button>
        <div class="data-detail-badges">
          <span class="badge" data-status="${esc(card.status)}">${esc(card.status_label || card.status)}</span>
          ${card.reviewed ? '<span class="badge reviewed">已复核</span>' : ""}
          ${card.needs_review ? '<span class="badge review">需复核</span>' : ""}
          ${duplicateBadge}
        </div>
      </div>
    </header>
  `;

  const notices = [];
  if (!entries.length) {
    notices.push(
      '<div class="notice">还没有识别结果。可以到「名片归档」打开这张卡执行识别。</div>'
    );
  }
  if (!card.reviewed) {
    recentErrors(card.errors, 2).forEach((err) => {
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
    ${cooperatorSection(card)}
    ${relationshipSection(card)}
    ${sections}
    ${reasons}
  `;
  bindQrFallbacks();
}

function cooperatorSection(card) {
  const action = cooperatorAction(
    card,
    state.currentUsername,
    state.currentRole
  );
  const label = cooperatorLabel(card);
  const hint = card.cooperator
    ? `客户最终归属：${esc(label)}`
    : "还没有指派合作业务员";
  return `
    <section class="data-entry cooperator-card">
      <div class="data-entry-head">
        <h3>合作业务员</h3>
        <span class="muted">${hint}</span>
      </div>
      <div class="choice-row">
        <span class="choice-label">当前归属</span>
        <strong class="cooperator-current">${esc(label)}</strong>
        ${
          action.canOpen
            ? `<button type="button" class="btn mini" data-cooperator-open="${card.id}">${esc(action.label)}</button>`
            : ""
        }
      </div>
    </section>
  `;
}

function relationshipSection(card) {
  const mine = card.my_wechat_contact || "未标记";
  const nature = card.nature || "未标记";
  return `
    <section class="data-entry relationship-card">
      <div class="data-entry-head">
        <h3>跟进状态</h3>
        <span class="muted">我的标记独立保存，重跑识别不会丢失</span>
      </div>
      <div class="choice-row">
        <span class="choice-label">我的微信</span>
        <div class="choice-group">
          ${choiceButtons(
            card.id,
            "wechat_contact",
            state.relationshipOptions.wechat_contact,
            mine
          )}
        </div>
      </div>
      <div class="mark-summary">
        <span class="choice-label">团队汇总</span>
        ${markSummaryHtml(card)}
      </div>
      <div class="choice-row">
        <span class="choice-label">性质</span>
        <div class="choice-group">
          ${choiceButtons(
            card.id,
            "nature",
            state.relationshipOptions.nature,
            nature
          )}
        </div>
      </div>
    </section>
  `;
}

function markSummaryHtml(card) {
  const summary = card.wechat_mark_summary || {};
  const rows = state.relationshipOptions.wechat_contact
    .filter((status) => status !== "未标记")
    .filter((status) => summary[status]?.length)
    .map(
      (status) => `
        <span class="mark-summary-row">
          <b>${esc(status)}</b>
          ${summary[status]
            .map((user) => esc(labelFor(state.userLabels, user)))
            .join("、")}
        </span>
      `
    );
  if (!rows.length) {
    return '<span class="muted">还没有人标记这张卡</span>';
  }
  return `<div class="mark-summary-list">${rows.join("")}</div>`;
}

function choiceButtons(cardId, field, options, current) {
  return options
    .map(
      (value) => `
        <button class="choice ${value === current ? "active" : ""}" type="button"
          data-rel-card="${cardId}" data-rel-field="${field}"
          data-rel-value="${esc(value)}"
          aria-pressed="${value === current}">${esc(value)}</button>
      `
    )
    .join("");
}

function currentMark(card, field) {
  if (field === "wechat_contact") {
    return card.my_wechat_contact || "未标记";
  }
  return card[field] || "未标记";
}

function applyCardFields(target, source) {
  if (!target || !source) {
    return;
  }
  [
    "created_by",
    "reviewed",
    "reviewer",
    "needs_review",
    "is_duplicate",
    "duplicate_of",
    "can_delete",
    "my_wechat_contact",
    "wechat_contact",
    "wechat_mark_summary",
    "nature",
    "cooperator",
    "cooperator_label",
  ].forEach((key) => {
    if (key in source) {
      target[key] = source[key];
    }
  });
}

async function saveRelationship(cardId, field, value) {
  if (!cardId) {
    return;
  }
  const card = state.cards.find((item) => item.id === cardId);
  if (!card || currentMark(card, field) === value) {
    return;
  }
  const previous = currentMark(card, field);
  if (field === "wechat_contact") {
    card.my_wechat_contact = value;
    card.wechat_contact = value;
  } else {
    card[field] = value;
  }
  if (state.detailCard?.id === cardId) {
    if (field === "wechat_contact") {
      state.detailCard.my_wechat_contact = value;
      state.detailCard.wechat_contact = value;
    } else {
      state.detailCard[field] = value;
    }
  }
  paintRelationship();
  renderList();
  try {
    const url =
      field === "wechat_contact"
        ? `/api/cards/${cardId}/wechat-mark`
        : `/api/cards/${cardId}/nature`;
    const body =
      field === "wechat_contact" ? { status: value } : { nature: value };
    const data = await api(url, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    if (data?.card) {
      applyCardFields(card, data.card);
      if (state.detailCard?.id === cardId) {
        state.detailCard = data.card;
        const pane = $("#data-detail");
        const top = pane.scrollTop;
        renderDetail(data.card);
        pane.scrollTop = top;
      }
    }
    toast("已保存", "ok");
  } catch (err) {
    if (field === "wechat_contact") {
      card.my_wechat_contact = previous;
      card.wechat_contact = previous;
      if (state.detailCard?.id === cardId) {
        state.detailCard.my_wechat_contact = previous;
        state.detailCard.wechat_contact = previous;
      }
    } else {
      card[field] = previous;
      if (state.detailCard?.id === cardId) {
        state.detailCard[field] = previous;
      }
    }
    paintRelationship();
    renderList();
    toast(`保存失败：${err.message}`, "err");
  }
}

async function deleteCard(cardId) {
  if (!cardId) {
    return;
  }
  if (!confirm("删除后进入回收站（data/trash），确定？")) {
    return;
  }
  try {
    await api(`/api/cards/${cardId}`, { method: "DELETE" });
    state.cards = state.cards.filter((item) => item.id !== cardId);
    if (state.selectedId === cardId) {
      state.selectedId = null;
      state.detailCard = null;
      if (isMobileData()) {
        setDetailOpen(false, { restoreList: false, focus: false });
      }
    }
    renderList();
    await ensureSelection();
    toast("已移入回收站", "ok");
  } catch (err) {
    toast(`删除失败：${err.message}`, "err");
  }
}

function paintRelationship() {
  const card = state.detailCard;
  if (!card) {
    return;
  }
  $("#data-detail")
    .querySelectorAll("[data-rel-field]")
    .forEach((button) => {
      const active =
        currentMark(card, button.dataset.relField) === button.dataset.relValue;
      button.classList.toggle("active", active);
      button.setAttribute("aria-pressed", String(active));
    });
}

function currentCooperatorCard() {
  if (state.detailCard?.id === state.cooperatorCardId) {
    return state.detailCard;
  }
  return state.cards.find((item) => item.id === state.cooperatorCardId) || null;
}

function setCooperatorError(message) {
  const el = $("#cooperator-error");
  el.textContent = message || "";
  el.classList.toggle("hidden", !message);
}

function updateCooperatorButtons(card) {
  if (!card) {
    return;
  }
  const action = cooperatorAction(
    card,
    state.currentUsername,
    state.currentRole
  );
  const current = String(card.cooperator || "");
  const clear = $("#cooperator-clear");
  clear.classList.toggle(
    "hidden",
    !action.canClear || state.cooperatorSelected === ""
  );
  $("#cooperator-save").disabled = state.cooperatorSelected === current;
  $("#cooperator-dialog-note").textContent = card.cooperator
    ? `当前：${cooperatorLabel(card)}`
    : "这张卡还没有合作业务员";
}

function renderCooperatorOptions() {
  const list = $("#cooperator-list");
  const users = filterCooperatorOptions(
    state.cooperatorUsers,
    state.cooperatorQuery
  );
  if (!users.length) {
    list.innerHTML = '<p class="muted">没有匹配的用户。</p>';
    updateCooperatorButtons(currentCooperatorCard());
    return;
  }
  list.innerHTML = users
    .map((user) => {
      const selected = user.username === state.cooperatorSelected;
      return `
        <button type="button" class="cooperator-option ${selected ? "active" : ""}"
          data-cooperator-user="${esc(user.username)}"
          aria-pressed="${selected}">
          <span class="cooperator-name">${esc(user.label)}</span>
          <span class="cooperator-meta">@${esc(user.username)} · ${esc(user.role_label || user.role)}</span>
        </button>
      `;
    })
    .join("");
  updateCooperatorButtons(currentCooperatorCard());
}

async function openCooperatorDialog(cardId) {
  if (!cardId) {
    return;
  }
  const card =
    state.detailCard?.id === cardId
      ? state.detailCard
      : state.cards.find((item) => item.id === cardId);
  if (!card) {
    return;
  }
  state.cooperatorCardId = cardId;
  state.cooperatorQuery = "";
  state.cooperatorSelected = String(card.cooperator || "");
  state.cooperatorReturnFocus = document.activeElement;
  state.cooperatorUsers = [];
  setCooperatorError("");
  $("#cooperator-search").value = "";
  $("#cooperator-list").innerHTML = '<p class="muted">加载中…</p>';
  const dialog = $("#cooperator-dialog");
  dialog.classList.remove("hidden");
  dialog.setAttribute("aria-hidden", "false");
  updateCooperatorButtons(card);
  $("#cooperator-search").focus();
  try {
    const data = await api(
      `/api/users/assignable?card_id=${encodeURIComponent(cardId)}`
    );
    state.cooperatorUsers = data.users || [];
  } catch (err) {
    setCooperatorError(`加载用户失败：${err.message}`);
  }
  if (state.cooperatorCardId === cardId) {
    renderCooperatorOptions();
  }
}

function closeCooperatorDialog({ restoreFocus = true } = {}) {
  const dialog = $("#cooperator-dialog");
  if (!dialog || dialog.classList.contains("hidden")) {
    return;
  }
  dialog.classList.add("hidden");
  dialog.setAttribute("aria-hidden", "true");
  state.cooperatorCardId = null;
  state.cooperatorUsers = [];
  state.cooperatorQuery = "";
  state.cooperatorSelected = "";
  setCooperatorError("");
  const focus = state.cooperatorReturnFocus;
  state.cooperatorReturnFocus = null;
  if (restoreFocus && focus && typeof focus.focus === "function") {
    focus.focus({ preventScroll: true });
  }
}

function clearCooperatorSelection() {
  state.cooperatorSelected = "";
  renderCooperatorOptions();
}

async function saveCooperator() {
  const card = currentCooperatorCard();
  const cardId = state.cooperatorCardId;
  if (!card || !cardId) {
    return;
  }
  const current = String(card.cooperator || "");
  if (state.cooperatorSelected === current) {
    closeCooperatorDialog();
    return;
  }
  const button = $("#cooperator-save");
  button.disabled = true;
  setCooperatorError("");
  try {
    const data = await api(`/api/cards/${cardId}/cooperator`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username: state.cooperatorSelected }),
    });
    const updated = data?.card;
    if (updated) {
      const listCard = state.cards.find((item) => item.id === cardId);
      if (listCard) {
        applyCardFields(listCard, updated);
      }
      if (state.detailCard?.id === cardId) {
        state.detailCard = updated;
      }
    }
    closeCooperatorDialog({ restoreFocus: false });
    renderList();
    if (state.detailCard?.id === cardId) {
      const pane = $("#data-detail");
      const top = pane.scrollTop;
      renderDetail(state.detailCard);
      pane.scrollTop = top;
      $("#data-detail [data-cooperator-open]")?.focus({ preventScroll: true });
    }
    toast("已保存合作业务员", "ok");
  } catch (err) {
    setCooperatorError(err.message);
  } finally {
    button.disabled = false;
  }
}

function renderFilterPanel({ focus = null } = {}) {
  const panel = $("#data-filter-panel");
  const scrollTop = panel.scrollTop;
  panel.innerHTML =
    `
      <div class="filter-panel-head">
        <span class="filter-panel-title">筛选条件</span>
        <button class="filter-close" type="button" data-filter-close
          aria-label="关闭筛选面板">×</button>
      </div>
    ` +
    FILTER_GROUPS.map((group) => {
      const selection = state.filters[group.key];
      const options = normalizeOptions(groupOptions(group));
      return `
        <div class="filter-group">
          <div class="filter-group-label">${group.label}</div>
          ${group.key === "wechat_contact" ? scopeSwitchHtml() : ""}
          <div class="filter-options">
            ${options
              .map((option) => filterOptionHtml(group.key, option, selection))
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
  panel.scrollTop = scrollTop;
  updateFilterBadge();
  if (focus) {
    focusFilterControl(panel, focus);
  }
}

function filterOptionHtml(group, option, selection) {
  const included = selection.include.has(option.value);
  const excluded = selection.exclude.has(option.value);
  const stateClass = included ? "include" : excluded ? "exclude" : "";
  return `
    <span class="filter-option ${stateClass}">
      <span class="filter-option-label">${esc(option.label)}</span>
      <span class="filter-option-actions">
        <button class="filter-sign ${included ? "active" : ""}" type="button"
          data-filter-group="${group}" data-filter-value="${esc(option.value)}"
          data-filter-mode="include" aria-pressed="${included}"
          aria-label="包含 ${esc(option.label)}" title="包含">+</button>
        <button class="filter-sign filter-sign-exclude ${excluded ? "active" : ""}" type="button"
          data-filter-group="${group}" data-filter-value="${esc(option.value)}"
          data-filter-mode="exclude" aria-pressed="${excluded}"
          aria-label="排除 ${esc(option.label)}" title="排除">−</button>
      </span>
    </span>
  `;
}

function focusFilterControl(panel, target) {
  if (target.clear) {
    panel.querySelector("[data-filter-clear]")?.focus({ preventScroll: true });
    return;
  }
  if (target.scope) {
    panel
      .querySelector(`[data-mark-scope="${target.scope}"]`)
      ?.focus({ preventScroll: true });
    return;
  }
  const selector = "[data-filter-group][data-filter-value][data-filter-mode]";
  const button = [...panel.querySelectorAll(selector)].find(
    (item) =>
      item.dataset.filterGroup === target.group &&
      item.dataset.filterValue === target.value &&
      item.dataset.filterMode === target.mode
  );
  button?.focus({ preventScroll: true });
}

function groupOptions(group) {
  if (group.key === "nature") {
    return state.relationshipOptions.nature;
  }
  if (group.key === "wechat_contact") {
    return state.relationshipOptions.wechat_contact;
  }
  return group.options || [];
}

function scopeSwitchHtml() {
  const button = (value, label) => `
    <button class="scope-btn ${state.scope === value ? "active" : ""}"
      type="button" data-mark-scope="${value}"
      aria-pressed="${state.scope === value}">${label}</button>
  `;
  return `
    <div class="scope-switch" role="group" aria-label="微信标记筛选口径">
      ${button("my", "我的")}
      ${button("team", "团队")}
    </div>
  `;
}

function normalizeOptions(options) {
  return options.map((option) =>
    typeof option === "string" ? { value: option, label: option } : option
  );
}

function toggleFilter(group, value, mode) {
  toggleFilterValue(state.filters, group, value, mode);
  renderFilterPanel({ focus: { group, value, mode } });
  applyFilters();
}

function clearFilters() {
  Object.values(state.filters).forEach((selection) => {
    selection.include.clear();
    selection.exclude.clear();
  });
  renderFilterPanel({ focus: { clear: true } });
  applyFilters();
}

function updateFilterBadge() {
  const total = countFilterValues(state.filters);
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

function closeFilterPanel({ restoreFocus = false } = {}) {
  const panel = $("#data-filter-panel");
  if (!panel || panel.classList.contains("hidden")) {
    return;
  }
  panel.classList.add("hidden");
  $("#data-filter-toggle").setAttribute("aria-expanded", "false");
  if (restoreFocus) {
    $("#data-filter-toggle").focus({ preventScroll: true });
  }
}

function entrySection(card, entry, entryIndex, total) {
  const links = String(entry.qr_wx || "")
    .split(/\r?\n/)
    .map((link) => link.trim())
    .filter(Boolean);
  const qrCards = links
    .map(
      (link, qrIndex) => `
    <div class="qr-tile">
      <img src="/api/cards/${card.id}/qr/${entryIndex}/${qrIndex}" alt="微信二维码" loading="lazy">
      <span class="qr-label">二维码 ${qrIndex + 1}</span>
      <button type="button" class="btn ghost qr-copy" data-copy="${esc(link)}">复制链接</button>
    </div>
  `
    )
    .join("");
  const qrSection = links.length
    ? `<div class="qr-grid">${qrCards}</div>
       <p class="muted">微信好友链接不能直接在浏览器打开，请用手机扫码添加。</p>`
    : `<div class="qr-empty">${
        entry.wechat
          ? `微信号：<b>${esc(entry.wechat)}</b>
             <button type="button" class="btn ghost" data-copy="${esc(entry.wechat)}">复制微信号</button>`
          : "这张名片没有识别到微信二维码。"
      }</div>`;
  const type = entry.qr_wx_type
    ? `<span class="tag">${esc(entry.qr_wx_type)}</span>`
    : "";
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
  const rows = FIELD_ROWS.map(([label, key]) => [
    label,
    key,
    entry[key],
  ]).filter(([, , value]) => String(value ?? "").trim() !== "");
  if (!rows.length) {
    return '<p class="muted">还没有可展示的字段。</p>';
  }
  const body = rows
    .map(
      ([label, key, value]) => `
    <tr><th>${label}</th><td>${cell(key, value)}</td></tr>
  `
    )
    .join("");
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

function shortTime(value) {
  return String(value || "")
    .slice(0, 16)
    .replace("T", " ");
}

function displayCompany(card) {
  const entry = (card.entries || [])[0] || {};
  return entry.company || "未填写公司";
}

function bindQrFallbacks() {
  $("#data-detail")
    .querySelectorAll(".qr-tile img")
    .forEach((img) => {
      img.addEventListener("error", () => {
        const tile = img.closest(".qr-tile");
        if (tile) {
          tile.classList.add("qr-failed");
        }
      });
    });
}
