/* 后台任务轮询：任务栏与归档、数据视图共用同一份任务表 */

import { api, toast } from "./shared.js";

const registry = new Map();
const waiters = new Map();
const listeners = new Set();
const notified = new Set();

const ACTIVE_STATES = new Set(["queued", "running"]);
const ACTIVE_INTERVAL = 1000;
const IDLE_INTERVAL = 5000;

let timer = null;
let polling = false;

function emit() {
  const jobs = [...registry.values()];
  listeners.forEach((fn) => {
    try {
      fn(jobs);
    } catch (_) { /* ignore listener errors */ }
  });
}

export function subscribeJobs(fn) {
  listeners.add(fn);
  fn([...registry.values()]);
  return () => listeners.delete(fn);
}

export function hasActiveJobs() {
  return [...registry.values()].some((job) => ACTIVE_STATES.has(job.state));
}

export function isWatching() {
  return hasActiveJobs();
}

export function dismissJob(jobId) {
  registry.delete(jobId);
  waiters.delete(jobId);
  notified.delete(jobId);
  emit();
}

function update(job) {
  if (!job || !job.id) return;
  registry.set(job.id, job);
  if (job.state === "done" && waiters.has(job.id) && !notified.has(job.id)) {
    notified.add(job.id);
    for (const resolve of waiters.get(job.id)) resolve(job.result);
    waiters.delete(job.id);
  }
  if (job.state === "error" && waiters.has(job.id) && !notified.has(job.id)) {
    notified.add(job.id);
    toast(`任务失败：${job.error}`, "err");
    for (const resolve of waiters.get(job.id)) resolve(null);
    waiters.delete(job.id);
  }
  emit();
}

function prune() {
  const cutoff = Date.now() - 10 * 60 * 1000;
  for (const [id, job] of registry) {
    if (ACTIVE_STATES.has(job.state)) continue;
    const finished = Date.parse(job.finished_at || job.created_at || "");
    if (!Number.isNaN(finished) && finished < cutoff) {
      registry.delete(id);
      notified.delete(id);
    }
  }
}

function schedule(delay) {
  clearTimeout(timer);
  timer = setTimeout(tick, delay);
}

async function tick() {
  if (polling) return;
  if (document.visibilityState === "hidden") {
    schedule(IDLE_INTERVAL);
    return;
  }
  polling = true;
  try {
    const data = await api("/api/jobs?active=1");
    const active = data.jobs || [];
    const activeIds = new Set(active.map((job) => job.id));
    active.forEach(update);
    const missing = [...registry.values()].filter(
      (job) => ACTIVE_STATES.has(job.state) && !activeIds.has(job.id),
    );
    for (const job of missing) {
      try {
        update(await api(`/api/jobs/${job.id}`));
      } catch (_) { /* job pruned on the server */ }
    }
    prune();
  } catch (_) {
    /* keep the last known state; the next tick retries */
  } finally {
    polling = false;
  }
  schedule(hasActiveJobs() ? ACTIVE_INTERVAL : IDLE_INTERVAL);
}

function ensurePolling() {
  if (timer !== null) return;
  schedule(0);
}

export function startJobPolling() {
  ensurePolling();
}

export async function watchJob(jobId) {
  if (!jobId) return null;
  const known = registry.get(jobId);
  if (known?.state === "done") return known.result;
  if (known?.state === "error") return null;
  const result = new Promise((resolve) => {
    if (!waiters.has(jobId)) waiters.set(jobId, new Set());
    waiters.get(jobId).add(resolve);
  });
  ensurePolling();
  try {
    update(await api(`/api/jobs/${jobId}`));
  } catch (_) {
    /* the regular poll will retry */
  }
  return result;
}
