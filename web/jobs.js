/* 后台任务轮询：归档与数据视图共用顶部进度条 */

import { $, api, toast } from "./shared.js";

const watching = new Set();

export function isWatching() {
  return watching.size > 0;
}

function showJob(job) {
  const bar = $("#jobbar");
  bar.classList.remove("hidden", "error");
  const pct = job.total ? Math.round((job.done / job.total) * 100) : (job.state === "running" ? 12 : 0);
  $("#jobprogress").style.width = `${Math.max(3, Math.min(100, pct))}%`;
  const stageMap = {
    ocr: "识别文字", llm: "抽取字段", export: "导出 Excel", import: "导入",
  };
  const stage = stageMap[job.stage] || "处理中";
  const total = job.total ? ` ${job.done}/${job.total}` : "";
  $("#jobtext").textContent = job.state === "queued" ? "排队中…" : `${stage}${total}${job.message ? ` · ${job.message}` : ""}`;
}

function hideJobSoon() {
  setTimeout(() => {
    $("#jobbar").classList.add("hidden");
    $("#jobprogress").style.width = "0";
  }, 700);
}

export async function watchJob(jobId) {
  if (!jobId || watching.has(jobId)) return null;
  watching.add(jobId);
  try {
    for (;;) {
      const job = await api(`/api/jobs/${jobId}`);
      showJob(job);
      if (job.state === "done") {
        hideJobSoon();
        return job.result;
      }
      if (job.state === "error") {
        $("#jobbar").classList.add("error");
        $("#jobtext").textContent = `失败：${job.error}`;
        toast(`任务失败：${job.error}`, "err");
        hideJobSoon();
        return null;
      }
      await new Promise((r) => setTimeout(r, 700));
    }
  } finally {
    watching.delete(jobId);
  }
}
