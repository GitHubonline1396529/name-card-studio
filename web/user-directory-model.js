/* Pure user-directory logic: display labels and login-name fallback. */

/**
 * Build a login-name to display-label lookup from directory users.
 *
 * @param {object[]} users - Accounts returned by the directory endpoint.
 * @returns {Object<string, string>} Display label keyed by login name.
 */
export function buildUserLabels(users) {
  const labels = {};
  (Array.isArray(users) ? users : []).forEach((user) => {
    if (!user?.username) {
      return;
    }
    labels[user.username] = user.label || user.username;
  });
  return labels;
}

/**
 * Return an account display label with the login name as fallback.
 *
 * @param {Object<string, string>} labels - Login-name to label lookup.
 * @param {string} username - Login name stored on a card or mark.
 * @returns {string} Display label, or an empty string when no name is given.
 */
export function labelFor(labels, username) {
  const name = String(username || "");
  if (!name) {
    return "";
  }
  return labels?.[name] || name;
}

/**
 * Return searchable text containing both an account's label and login name.
 *
 * @param {Object<string, string>} labels - Login-name to label lookup.
 * @param {string} username - Login name stored on a card or mark.
 * @returns {string} Display label plus login name, or empty when unnamed.
 */
export function userSearchText(labels, username) {
  const name = String(username || "");
  if (!name) {
    return "";
  }
  const label = labelFor(labels, name);
  return label === name ? name : `${label} ${name}`;
}
