/* User management: list, create, change role, disable and reset passwords. */

import { $, api, copyText, esc, fmtTime, toast } from "./shared.js";

let options = { isSu: false, currentUsername: "" };
let initialized = false;

function manageTarget(user) {
  if (options.isSu) {
    return user.role !== "su";
  }
  return user.role === "user";
}

function roleTag(user) {
  const cls = ["role-tag", user.role].join(" ");
  return `<span class="${cls}">${esc(user.role_label)}</span>`;
}

function stateTag(user) {
  if (!user.is_active) {
    return '<span class="state-tag off">已停用</span>';
  }
  if (user.must_change_password) {
    return '<span class="state-tag pending">待改密</span>';
  }
  return '<span class="state-tag">已启用</span>';
}

function actionsHtml(user) {
  if (!manageTarget(user)) {
    return user.role === "su" ? '<span class="muted">受保护</span>' : "";
  }
  const parts = [];
  if (options.isSu) {
    parts.push(`
      <select class="user-role-select" data-role title="修改角色">
        <option value="user"${user.role === "user" ? " selected" : ""}>普通用户</option>
        <option value="admin"${user.role === "admin" ? " selected" : ""}>管理员</option>
      </select>`);
  }
  parts.push(
    `<button type="button" class="btn mini" data-action="reset">重置密码</button>`
  );
  parts.push(
    user.is_active
      ? `<button type="button" class="btn mini" data-action="disable">停用</button>`
      : `<button type="button" class="btn mini" data-action="enable">启用</button>`
  );
  parts.push(
    `<button type="button" class="btn mini danger" data-action="delete">删除</button>`
  );
  return parts.join("");
}

function rowHtml(user) {
  const self = user.username === options.currentUsername;
  const last = user.last_login_at
    ? `最近登录 ${esc(fmtTime(user.last_login_at))}`
    : "从未登录";
  return `
    <article class="user-row${user.is_active ? "" : " disabled"}" data-user-id="${user.id}" data-username="${esc(user.username)}">
      <div class="user-identity">
        <strong>${esc(user.label)}${self ? "（我）" : ""}</strong>
        <span>@${esc(user.username)}</span>
      </div>
      <div class="user-meta">
        ${roleTag(user)}
        ${stateTag(user)}
        <span>${last}</span>
      </div>
      <div class="user-actions">${actionsHtml(user)}</div>
    </article>`;
}

/**
 * Reload the user list and repaint its rows.
 *
 * @returns {Promise<void>} Resolves after the list is rendered.
 */
async function refreshUsersView() {
  const list = $("#user-list");
  try {
    const res = await api("/api/users");
    const users = res.users || [];
    list.innerHTML = users.length
      ? users.map(rowHtml).join("")
      : '<p class="muted">还没有用户。</p>';
  } catch (err) {
    list.innerHTML = `<div class="notice err">加载失败：${esc(err.message)}</div>`;
  }
}

function showUserError(message) {
  const el = $("#user-error");
  if (!message) {
    el.classList.add("hidden");
    return;
  }
  el.textContent = message;
  el.classList.remove("hidden");
}

function openUserDialog() {
  const dialog = $("#user-dialog");
  $("#user-form").reset();
  $("#user-role-field").classList.toggle("hidden", !options.isSu);
  showUserError("");
  dialog.classList.remove("hidden");
  dialog.setAttribute("aria-hidden", "false");
  $("#user-username").focus();
}

function closeUserDialog() {
  const dialog = $("#user-dialog");
  dialog.classList.add("hidden");
  dialog.setAttribute("aria-hidden", "true");
}

function showTempPassword(user, password) {
  $("#temp-dialog-note").textContent = `${user.label} (@${user.username})`;
  $("#temp-password").value = password;
  const dialog = $("#temp-dialog");
  dialog.classList.remove("hidden");
  dialog.setAttribute("aria-hidden", "false");
  $("#temp-password").select();
}

function closeTempDialog() {
  const dialog = $("#temp-dialog");
  dialog.classList.add("hidden");
  dialog.setAttribute("aria-hidden", "true");
}

async function submitUser(event) {
  event.preventDefault();
  showUserError("");
  const username = $("#user-username").value.trim();
  const displayName = $("#user-display").value.trim();
  if (!username) {
    return showUserError("请输入登录名");
  }
  const body = { username, display_name: displayName };
  if (options.isSu) {
    body.role = $("#user-role-input").value;
  }
  const button = $("#user-form button[type='submit']");
  button.disabled = true;
  try {
    const res = await api("/api/users", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    closeUserDialog();
    showTempPassword(res.user, res.temporary_password);
    await refreshUsersView();
  } catch (err) {
    showUserError(err.message);
  } finally {
    button.disabled = false;
  }
}

async function handleAction(button) {
  const row = button.closest(".user-row");
  if (!row) {
    return;
  }
  const id = row.dataset.userId;
  const username = row.dataset.username;
  const action = button.dataset.action;

  if (action === "reset") {
    if (!confirm(`重置 ${username} 的密码？该用户会立即下线。`)) {
      return;
    }
    try {
      const res = await api(`/api/users/${id}/reset-password`, {
        method: "POST",
      });
      showTempPassword(res.user, res.temporary_password);
      await refreshUsersView();
    } catch (err) {
      toast(`重置失败：${err.message}`, "err");
    }
    return;
  }

  if (action === "disable") {
    if (!confirm(`停用 ${username}？该用户会立即下线，可随时重新启用。`)) {
      return;
    }
    try {
      await api(`/api/users/${id}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ is_active: false }),
      });
      toast(`已停用 ${username}`, "ok");
      await refreshUsersView();
    } catch (err) {
      toast(`停用失败：${err.message}`, "err");
    }
    return;
  }

  if (action === "enable") {
    try {
      await api(`/api/users/${id}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ is_active: true }),
      });
      toast(`已启用 ${username}`, "ok");
      await refreshUsersView();
    } catch (err) {
      toast(`启用失败：${err.message}`, "err");
    }
    return;
  }

  if (action === "delete") {
    if (
      !confirm(
        `删除 ${username}？账号会停用且不能再用这个登录名，历史数据保留。`
      )
    ) {
      return;
    }
    try {
      const res = await api(`/api/users/${id}`, { method: "DELETE" });
      toast(res.detail, "ok");
      await refreshUsersView();
    } catch (err) {
      toast(`删除失败：${err.message}`, "err");
    }
  }
}

async function changeRole(select) {
  const row = select.closest(".user-row");
  if (!row) {
    return;
  }
  const id = row.dataset.userId;
  const username = row.dataset.username;
  const role = select.value;
  try {
    await api(`/api/users/${id}/role`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ role }),
    });
    toast(
      `已把 ${username} 设为${role === "admin" ? "管理员" : "普通用户"}`,
      "ok"
    );
    await refreshUsersView();
  } catch (err) {
    toast(`修改角色失败：${err.message}`, "err");
    await refreshUsersView();
  }
}

/**
 * Bind the user management view and load the first page of users.
 *
 * @param {object} config - Current account context.
 * @param {boolean} config.isSu - Whether the user is the super admin.
 * @param {string} config.currentUsername - Login name of the current user.
 * @returns {Promise<void>} Resolves after the first refresh.
 */
export function initUsersView(config) {
  options = { ...options, ...config };
  if (!initialized) {
    initialized = true;
    $("#btn-user-new").addEventListener("click", openUserDialog);
    $("#btn-user-refresh").addEventListener("click", refreshUsersView);
    $("#user-form").addEventListener("submit", submitUser);
    $("#user-cancel").addEventListener("click", closeUserDialog);
    $("#user-dialog-close").addEventListener("click", closeUserDialog);
    $("#user-dialog").addEventListener("click", (event) => {
      if (event.target.id === "user-dialog") {
        closeUserDialog();
      }
    });
    $("#user-list").addEventListener("click", (event) => {
      const button = event.target.closest("[data-action]");
      if (button) {
        handleAction(button);
      }
    });
    $("#user-list").addEventListener("change", (event) => {
      const select = event.target.closest("[data-role]");
      if (select) {
        changeRole(select);
      }
    });
    $("#temp-done").addEventListener("click", closeTempDialog);
    $("#temp-dialog-close").addEventListener("click", closeTempDialog);
    $("#temp-copy").addEventListener("click", async () => {
      const field = $("#temp-password");
      if (await copyText(field.value)) {
        toast("已复制一次性密码", "ok");
      } else {
        field.select();
        toast("复制失败，请手动复制选中的密码", "err");
      }
    });
  }
  return refreshUsersView();
}

export { refreshUsersView };
