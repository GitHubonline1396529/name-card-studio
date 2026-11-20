"""In-memory job registry used by the single-page WebUI."""

from __future__ import annotations

import logging
import threading
import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from typing import Any

log = logging.getLogger(__name__)


class JobManager:
    """Track background jobs so the page can poll `/api/jobs/{id}`."""

    def __init__(self, workers: int = 2):
        """Create the pool and the job table.

        Args:
            workers: Number of background worker threads.
        """
        self._jobs: dict[str, dict] = {}
        self._lock = threading.Lock()
        self._pool = ThreadPoolExecutor(
            max_workers=workers, thread_name_prefix="job"
        )
        self._card_jobs: dict[str, str] = {}
        self.batch_job: str | None = None

    def submit(
        self,
        kind: str,
        fn: Callable[..., Any],
        card_id: str = "",
        owner: str = "",
    ) -> str:
        """Queue `fn(progress)` and return a new job ID.

        Args:
            kind: Short job category shown by the UI.
            fn: Callable receiving a `progress(payload)` callback.
            card_id: Card the job belongs to, when applicable.
            owner: Login name that started the job, used for access checks.
        """
        job_id = uuid.uuid4().hex[:12]
        job = {
            "id": job_id,
            "kind": kind,
            "card_id": card_id,
            "owner": owner,
            "state": "queued",
            "stage": "",
            "done": 0,
            "total": 0,
            "message": "",
            "error": "",
            "result": None,
            "created_at": datetime.now().isoformat(timespec="seconds"),
            "finished_at": "",
        }
        with self._lock:
            self._jobs[job_id] = job
            if card_id:
                self._card_jobs[card_id] = job_id
            self._prune()
        self._pool.submit(self._run, job_id, fn)
        return job_id

    def _run(self, job_id: str, fn) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job:
                job["state"] = "running"

        def progress(payload: dict) -> None:
            with self._lock:
                current = self._jobs.get(job_id)
                if not current:
                    return
                for key in ("stage", "done", "total", "message", "card_id"):
                    if key in payload and payload[key] not in (None, ""):
                        current[key] = payload[key]

        try:
            result = fn(progress)
            with self._lock:
                current = self._jobs.get(job_id)
                if current:
                    current["state"] = "done"
                    current["result"] = result
                    current["finished_at"] = datetime.now().isoformat(
                        timespec="seconds"
                    )
        except Exception as exc:
            log.exception("Job failed: %s", job_id)
            with self._lock:
                current = self._jobs.get(job_id)
                if current:
                    current["state"] = "error"
                    current["error"] = str(exc)
                    current["finished_at"] = datetime.now().isoformat(
                        timespec="seconds"
                    )

    def get(self, job_id: str) -> dict | None:
        """Return a copy of the job payload, or `None` when unknown."""
        with self._lock:
            job = self._jobs.get(job_id)
            return dict(job) if job else None

    def is_running(self, job_id: str) -> bool:
        """Return whether the job is queued or running."""
        with self._lock:
            job = self._jobs.get(job_id)
            return bool(job and job["state"] in {"queued", "running"})

    def list(
        self,
        owner: str = "",
        active_only: bool = False,
        limit: int = 50,
    ) -> list[dict]:
        """Return job copies for the taskbar.

        Args:
            owner: Keep only jobs started by this login name when set.
            active_only: Keep queued and running jobs only.
            limit: Maximum number of jobs to return.

        Returns:
            Job payloads, running before queued and oldest first.
        """
        with self._lock:
            jobs = [dict(job) for job in self._jobs.values()]
        if owner:
            jobs = [job for job in jobs if job.get("owner") == owner]
        if active_only:
            jobs = [
                job for job in jobs if job.get("state") in {"queued", "running"}
            ]
        jobs.sort(
            key=lambda job: (
                0 if job.get("state") == "running" else 1,
                str(job.get("created_at") or ""),
            )
        )
        return jobs[: max(1, limit)]

    def _prune(self) -> None:
        if len(self._jobs) <= 80:
            return
        finished = [
            (job["finished_at"], job_id)
            for job_id, job in self._jobs.items()
            if job["state"] not in {"queued", "running"}
        ]
        finished.sort()
        for _, job_id in finished[: len(self._jobs) - 60]:
            self._jobs.pop(job_id, None)
