/* Pure data-view logic: cooperating-salesperson options and actions. */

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
