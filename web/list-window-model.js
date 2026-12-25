/* Shared list windowing helpers for archive and data views. */

export const LIST_PAGE_SIZE = 60;

/**
 * Slice a filtered list to the currently rendered window.
 *
 * @param {object[]} items - Full filtered list.
 * @param {number} limit - Maximum number of items to render.
 * @returns {{visible: object[], remaining: number}} Rendered slice and count
 *     of items still hidden.
 */
export function windowItems(items, limit) {
  const safe = Math.max(0, Number.isFinite(limit) ? Math.trunc(limit) : 0);
  return {
    visible: items.slice(0, safe),
    remaining: Math.max(0, items.length - safe),
  };
}

/**
 * Increase the rendered window by one page.
 *
 * @param {number} limit - Current window size.
 * @returns {number} Next window size.
 */
export function nextWindowLimit(limit) {
  return limit + LIST_PAGE_SIZE;
}
