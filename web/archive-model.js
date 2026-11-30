/* Pure archive list logic: status filters, search, titles and card merging. */

export const FILTERS = [
  { id: "all", label: "全部" },
  { id: "unrecognized", label: "未识别" },
  { id: "running", label: "识别中" },
  { id: "done", label: "已完成" },
  { id: "failed", label: "失败" },
];

export const UNRECOGNIZED_STATUSES = new Set([
  "collecting",
  "ocr_pending",
  "ocr_done",
  "stale",
]);

export const FAILED_STATUSES = new Set(["failed", "ocr_failed"]);

/**
 * Check whether a card matches one archive status filter.
 *
 * @param {object} card - Card payload from the API.
 * @param {string} filter - Filter id from `FILTERS`.
 * @returns {boolean} `true` when the card belongs to the filter group.
 */
export function matchesFilter(card, filter) {
  const status = card.status;
  switch (filter) {
    case "unrecognized":
      return UNRECOGNIZED_STATUSES.has(status);
    case "running":
      return status === "ocr_running" || status === "processing";
    case "failed":
      return FAILED_STATUSES.has(status);
    case "done":
      return status === "done";
    default:
      return true;
  }
}

/**
 * Filter cards by status and a case-insensitive search string.
 *
 * @param {object[]} cards - Cards from the archive API.
 * @param {object} [options] - Filter options.
 * @param {string} [options.filter] - Filter id from `FILTERS`.
 * @param {string} [options.query] - Search text matched against name and
 * company.
 * @returns {object[]} Cards that match both conditions.
 */
export function selectVisibleCards(cards, options = {}) {
  const { filter = "all", query = "" } = options;
  const needle = query.trim().toLowerCase();
  return cards.filter((card) => {
    if (!matchesFilter(card, filter)) {
      return false;
    }
    if (!needle) {
      return true;
    }
    const haystack = [
      card.id,
      card.label,
      ...(card.entries || []).flatMap((entry) => [entry.name, entry.company]),
    ]
      .join(" ")
      .toLowerCase();
    return haystack.includes(needle);
  });
}

/**
 * Pick the best display title for a card.
 *
 * @param {object | null | undefined} card - Card payload from the API.
 * @returns {string} Explicit label, first name/company pair, or `未识别`.
 */
export function cardTitle(card) {
  if (!card) {
    return "";
  }
  if (card.label) {
    return card.label;
  }
  const entry = (card.entries || []).find((item) => item.name || item.company);
  if (entry) {
    return [entry.name, entry.company].filter(Boolean).join(" · ");
  }
  return "未识别";
}

/**
 * Merge one card into a list without mutating the original array.
 *
 * @param {object[]} cards - Current card list.
 * @param {object} card - Created or updated card.
 * @param {object} [options] - Merge options.
 * @param {boolean} [options.created] - Put new cards first and sort by time.
 * @returns {object[]} New card list.
 */
export function mergeCardList(cards, card, options = {}) {
  const { created = false } = options;
  if (!card?.id) {
    return cards;
  }
  const index = cards.findIndex((item) => item.id === card.id);
  const next =
    index >= 0
      ? cards.map((item, itemIndex) =>
          itemIndex === index ? { ...item, ...card } : item
        )
      : [card, ...cards];
  if (created) {
    next.sort((a, b) =>
      String(b.created_at || "").localeCompare(String(a.created_at || ""))
    );
  }
  return next;
}
