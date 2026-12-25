/* Global taskbar: key counts, active jobs and the bottom-right job popover. */

import { $, api, esc } from "./shared.js";
import { dismissJob, subscribeJobs } from "./jobs.js";

const SUMMARY_INTERVAL = 25000;
const STAGE_LABELS = {
  ocr: "识别文字",
  llm: "抽取字段",
  export: "导出 Excel",
  import: "导入",
  recognize: "识别",
  extract: "批量识别",
};

const state = {
  bound: false,
  open: false,
  summaryTimer: null,
  jobs: [],
};

function number(value) {
  return Number(value || 0).toLocaleString("zh-CN");
}

function jobLabel(job) {
  const stage = STAGE_LABELS[job.stage] || STAGE_LABELS[job.kind] || "任务";
  const card = job.card_id ? ` · ${job.card_id.slice(0, 8)}` : "";
  return `${stage}${card}`;
}

function jobPercent(job) {
  if (job.total) {
    return Math.round((job.done / job.total) * 100);
  }
  return job.state === "running" ? 12 : 0;
}

function renderSummary(summary) {
  $("#taskbar-pending").textContent = number(summary.pending);
  $("#taskbar-duplicates").textContent = number(summary.duplicates);
  $("#taskbar-review").textContent = number(summary.needs_review);
}

/**
 * Refresh the three counters shown on the left side of the taskbar.
 *
 * @returns {Promise<object | null>} Summary payload, or `null` on failure.
 */
export async function refreshSummary() {
  try {
    const summary = await api("/api/stats/summary");
    renderSummary(summary);
    return summary;
  } catch (_) {
    /* the next refresh retries */
    return null;
  }
}

function scheduleSummary() {
  clearInterval(state.summaryTimer);
  state.summaryTimer = setInterval(() => {
    if (document.visibilityState !== "hidden") {
      refreshSummary();
    }
  }, SUMMARY_INTERVAL);
}

function renderJobs(jobs) {
  state.jobs = jobs;
  const active = jobs.filter(
    (job) => job.state === "queued" || job.state === "running"
  );
  const running = active.find((job) => job.state === "running") || active[0];
  const spinner = $("#taskbar-spinner");
  const text = $("#taskbar-current-text");
  const more = $("#taskbar-more");
  if (running) {
    spinner.classList.remove("hidden");
    text.textContent =
      running.state === "queued"
        ? `排队中 · ${jobLabel(running)}`
        : `${jobLabel(running)}${running.total ? ` ${running.done}/${running.total}` : ""}`;
    more.textContent = active.length > 1 ? `+${active.length - 1}` : "";
    more.classList.toggle("hidden", active.length <= 1);
  } else {
    spinner.classList.add("hidden");
    text.textContent = "空闲";
    more.classList.add("hidden");
  }
  renderPopover(jobs);
}

function renderPopover(jobs) {
  const list = $("#taskbar-job-list");
  if (!jobs.length) {
    list.innerHTML = '<p class="taskbar-empty">暂无任务</p>';
    return;
  }
  const rows = jobs.map((job) => {
    const pct = Math.max(0, Math.min(100, jobPercent(job)));
    const failed = job.state === "error";
    const done = job.state === "done";
    const queued = job.state === "queued";
    const status = failed
      ? `<span class="taskbar-job-note err">失败：${esc(job.error || "")}</span>`
      : done
        ? '<span class="taskbar-job-note ok">已完成</span>'
        : queued
          ? '<span class="taskbar-job-note">排队中</span>'
          : `<span class="taskbar-job-note">${job.total ? `${job.done}/${job.total} · ${pct}%` : "进行中"}</span>`;
    const bar =
      done || failed
        ? ""
        : `<span class="taskbar-bar"><i style="width:${Math.max(3, pct)}%"></i></span>`;
    const dismiss =
      failed || done
        ? `<button class="taskbar-dismiss" type="button" data-job="${job.id}" aria-label="移除任务">✕</button>`
        : "";
    return `
      <div class="taskbar-job ${failed ? "error" : ""}">
        <div class="taskbar-job-head">
          <span class="taskbar-job-name">${esc(jobLabel(job))}</span>
          ${status}
          ${dismiss}
        </div>
        ${bar}
      </div>`;
  });
  list.innerHTML = rows.join("");
  list.querySelectorAll(".taskbar-dismiss").forEach((button) => {
    button.addEventListener("click", () => dismissJob(button.dataset.job));
  });
}

function setOpen(open) {
  state.open = open;
  const popover = $("#taskbar-popover");
  const toggle = $("#taskbar-toggle");
  popover.classList.toggle("hidden", !open);
  toggle.setAttribute("aria-expanded", String(open));
}

function toggleOpen() {
  setOpen(!state.open);
}

/**
 * Bind the taskbar and start listening for job updates.
 *
 * @returns {void}
 */
export function initTaskbar() {
  if (state.bound) {
    return;
  }
  state.bound = true;
  subscribeJobs(renderJobs);
  $("#taskbar-toggle").addEventListener("click", (event) => {
    event.stopPropagation();
    toggleOpen();
  });
  $("#taskbar-close").addEventListener("click", () => setOpen(false));
  $("#taskbar-popover").addEventListener("click", (event) => {
    event.stopPropagation();
  });
  document.addEventListener("click", () => {
    if (state.open) {
      setOpen(false);
    }
  });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && state.open) {
      setOpen(false);
    }
  });
  refreshSummary();
  scheduleSummary();
}
