/* Pure data-view logic: filters, cooperating-salesperson options and actions. */

export const DATA_STATUS_FILTERS = [
  {
    id: "unrecognized",
    label: "未识别",
    statuses: ["collecting", "ocr_pending", "ocr_done", "stale"],
  },
  { id: "running", label: "识别中", statuses: ["ocr_running", "processing"] },
  { id: "done", label: "已完成", statuses: ["done"] },
  { id: "failed", label: "失败", statuses: ["failed", "ocr_failed"] },
];

/**
 * Create an empty filter state for the given groups.
 *
 * @param {string[]} keys - Filter group keys.
 * @returns {Object<string, {include: Set<string>, exclude: Set<string>}>}
 *     Empty include and exclude sets per group.
 */
export function createEmptyFilters(keys) {
  return Object.fromEntries(
    keys.map((key) => [key, { include: new Set(), exclude: new Set() }])
  );
}

/**
 * Toggle one filter value in include or exclude mode.
 *
 * Selecting the opposite mode moves the value; selecting the active mode
 * clears it.
 *
 * @param {object} filters - Filter state keyed by group.
 * @param {string} group - Filter group key.
 * @param {string} value - Filter option value.
 * @param {"include" | "exclude"} mode - Target state.
 * @returns {void}
 */
export function toggleFilterValue(filters, group, value, mode) {
  const selection = filters[group];
  if (!selection) {
    return;
  }
  const target = mode === "exclude" ? selection.exclude : selection.include;
  const other = mode === "exclude" ? selection.include : selection.exclude;
  other.delete(value);
  if (target.has(value)) {
    target.delete(value);
  } else {
    target.add(value);
  }
}

/**
 * Count every include and exclude selection.
 *
 * @param {object} filters - Filter state keyed by group.
 * @returns {number} Total selected conditions.
 */
export function countFilterValues(filters) {
  return Object.values(filters).reduce(
    (sum, selection) =>
      sum + (selection.include?.size || 0) + (selection.exclude?.size || 0),
    0
  );
}

/**
 * Check whether a card matches a WeChat status in the selected scope.
 *
 * @param {object} card - Card payload from the API.
 * @param {string} status - WeChat status label.
 * @param {string} scope - `my` or `team`.
 * @returns {boolean} `true` when the card belongs to the status group.
 */
export function markMatchesScope(card, status, scope) {
  if (scope === "team") {
    const summary = card.wechat_mark_summary || {};
    if (status === "未标记") {
      return !Object.values(summary).some((users) => users?.length);
    }
    return Boolean(summary[status]?.length);
  }
  return (card.my_wechat_contact || "未标记") === status;
}

/**
 * Check whether a card matches all selected data-view filters.
 *
 * Include values in one group are ORed, exclude values are negated, and
 * groups are ANDed. The caller applies the search keyword separately.
 *
 * @param {object} card - Card payload from the API.
 * @param {object} filters - Filter state keyed by group.
 * @param {object} [options] - Matching options.
 * @param {string} [options.scope] - `my` or `team` WeChat scope.
 * @returns {boolean} `true` when every group accepts the card.
 */
export function matchesDataFilters(card, filters, options = {}) {
  const { scope = "my" } = options;
  return Object.entries(filters).every(([group, selection]) => {
    const include = [...(selection.include || [])];
    const exclude = [...(selection.exclude || [])];
    if (
      include.length &&
      !include.some((value) => filterValueMatches(card, group, value, scope))
    ) {
      return false;
    }
    return !exclude.some((value) =>
      filterValueMatches(card, group, value, scope)
    );
  });
}

function filterValueMatches(card, group, value, scope) {
  switch (group) {
    case "nature":
      return (card.nature || "未标记") === value;
    case "wechat_contact":
      return markMatchesScope(card, value, scope);
    case "has_qr": {
      const hasQr = (card.entries || []).some((entry) => entry.has_qr);
      return hasQr === (value === "yes");
    }
    case "needs_review":
      return Boolean(card.needs_review) === (value === "yes");
    case "status":
      return dataStatusGroup(card.status) === value;
    case "is_duplicate":
      return Boolean(card.is_duplicate) === (value === "yes");
    default:
      return false;
  }
}

function dataStatusGroup(status) {
  const group = DATA_STATUS_FILTERS.find((item) =>
    item.statuses.includes(status)
  );
  return group ? group.id : "other";
}

/**
 * Filter assignable users by display name or login name.
 *
 * @param {object[]} users - Accounts returned by the assignable endpoint.
 * @param {string} query - Case-insensitive search text.
 * @returns {object[]} Users whose label or username contains the query.
 */
export function filterCooperatorOptions(users, query) {
  const list = Array.isArray(users) ? users : [];
  const needle = String(query || "")
    .trim()
    .toLowerCase();
  if (!needle) {
    return list;
  }
  return list.filter((user) =>
    [user.label, user.username].join(" ").toLowerCase().includes(needle)
  );
}

/**
 * Return the cooperating-salesperson display text for a card.
 *
 * @param {object} card - Card payload from the API.
 * @returns {string} Display name, login name, or `未指派`.
 */
export function cooperatorLabel(card) {
  if (!card?.cooperator) {
    return "未指派";
  }
  return card.cooperator_label || card.cooperator;
}

/**
 * Decide which cooperating-salesperson action a viewer may take.
 *
 * The server still re-checks every change; this helper only mirrors the
 * rules so the button text and modal controls match the current role.
 * Managers may change any card; a normal user may change only cards they
 * uploaded, and can then assign any active account.
 *
 * @param {object} card - Card payload from the API.
 * @param {string} currentUsername - Login name of the viewer.
 * @param {string} role - Role of the viewer.
 * @returns {{canOpen: boolean, canClear: boolean, label: string}} Action
 *     state for the current card.
 */
export function cooperatorAction(card, currentUsername, role) {
  const current = String(card?.cooperator || "");
  const manager = role === "su" || role === "admin";
  const uploader =
    Boolean(currentUsername) && card?.created_by === currentUsername;
  if (!manager && !uploader) {
    return { canOpen: false, canClear: false, label: "" };
  }
  return {
    canOpen: true,
    canClear: Boolean(current),
    label: current ? "修改" : "指派",
  };
}
