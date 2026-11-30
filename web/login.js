/* Login page: submit credentials, force the first password change and redirect. */

window.__appBooted = true;

const params = new URLSearchParams(location.search);
const rawNext = params.get("next") || "/";
const next =
  rawNext.startsWith("/") && !rawNext.startsWith("//") ? rawNext : "/";

const loginForm = document.querySelector("#login-form");
const passwordForm = document.querySelector("#password-form");
const loginError = document.querySelector("#login-error");
const passwordError = document.querySelector("#password-error");

let pendingPassword = "";

function showError(el, message) {
  el.textContent = message;
  el.classList.remove("hidden");
}

function hideError(el) {
  el.classList.add("hidden");
}

async function post(path, body) {
  const res = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  let data = {};
  try {
    data = await res.json();
  } catch (_) {
    /* ignore */
  }
  if (!res.ok) {
    throw new Error(data.detail || `${res.status} ${res.statusText}`);
  }
  return data;
}

function setBusy(busy) {
  document.querySelectorAll(".login-form button").forEach((btn) => {
    btn.disabled = busy;
  });
}

loginForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  hideError(loginError);
  const username = document.querySelector("#login-username").value.trim();
  const password = document.querySelector("#login-password").value;
  if (!username || !password) {
    showError(loginError, "请输入用户名和密码");
    return;
  }
  setBusy(true);
  try {
    const res = await post("/api/auth/login", { username, password });
    pendingPassword = password;
    if (res.user?.must_change_password) {
      document.querySelector("#password-lead").textContent =
        `欢迎，${res.user.label}。首次登录请先设置新密码。`;
      loginForm.classList.add("hidden");
      passwordForm.classList.remove("hidden");
      document.querySelector("#new-password").focus();
      setBusy(false);
      return;
    }
    location.replace(next);
  } catch (err) {
    showError(loginError, err.message || "登录失败");
    setBusy(false);
  }
});

passwordForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  hideError(passwordError);
  const newPassword = document.querySelector("#new-password").value;
  const confirmPassword = document.querySelector("#confirm-password").value;
  if (newPassword.length < 8) {
    showError(passwordError, "密码至少 8 位");
    return;
  }
  if (newPassword !== confirmPassword) {
    showError(passwordError, "两次输入的密码不一致");
    return;
  }
  setBusy(true);
  try {
    await post("/api/auth/password", {
      current_password: pendingPassword,
      new_password: newPassword,
    });
    location.replace(next);
  } catch (err) {
    showError(passwordError, err.message || "修改失败");
    setBusy(false);
  }
});
