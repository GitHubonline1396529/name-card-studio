"""Batch extraction, job polling and export download routes."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse

from ... import config, exporter, messages
from ...auth.permissions import ROLE_ADMIN, ROLE_SU
from ...core.errors import CardError, CardNotFound
from ..deps import AppContext
from ..security import current_user


def build_router(ctx: AppContext) -> APIRouter:
    """Build the batch and job router."""
    router = APIRouter()

    def ensure_idle() -> None:
        if ctx.jobs.batch_job and ctx.jobs.is_running(ctx.jobs.batch_job):
            raise CardError(messages.BATCH_RUNNING)

    @router.post("/api/batch/extract")
    async def batch_extract(request: Request):
        actor = current_user(request)
        body = {}
        try:
            body = await request.json()
        except Exception:
            body = {}
        ensure_idle()
        force = bool(body.get("force"))
        use_llm = body.get("use_llm", True) is not False
        export = body.get("export", True) is not False
        selected = str(body.get("provider") or "").strip()
        provider = None if selected in ("", "auto") else selected
        if provider == "off":
            provider = None
            use_llm = False

        def task(progress):
            return ctx.service.batch_extract(
                force=force,
                provider=provider,
                use_llm=use_llm,
                export=export,
                progress=progress,
            )

        job_id = ctx.jobs.submit("extract", task, owner=actor.username)
        ctx.jobs.batch_job = job_id
        return {"job": job_id}

    @router.post("/api/batch/export")
    async def export_only(request: Request):
        actor = current_user(request)
        ensure_idle()

        def task(progress):
            progress({"stage": "export", "message": "生成 Excel…"})
            path = exporter.export_cards(
                ctx.store, user_labels=ctx.auth.label_map()
            )
            return {"exported": str(path)}

        job_id = ctx.jobs.submit("export", task, owner=actor.username)
        ctx.jobs.batch_job = job_id
        return {"job": job_id}

    @router.get("/api/jobs")
    async def list_jobs(request: Request, active: int = 0):
        actor = current_user(request)
        return {
            "jobs": ctx.jobs.list(
                owner=actor.username,
                active_only=bool(active),
            )
        }

    @router.get("/api/jobs/{job_id}")
    async def get_job(job_id: str, request: Request):
        user = current_user(request)
        job = ctx.jobs.get(job_id)
        if not job:
            raise CardNotFound(messages.JOB_NOT_FOUND)
        owner = job.get("owner") or ""
        if (
            owner
            and owner != user.username
            and user.role not in {ROLE_SU, ROLE_ADMIN}
        ):
            raise CardNotFound(messages.JOB_NOT_FOUND)
        return job

    @router.get("/api/export/download")
    async def download_export():
        path = Path(config.EXCEL_PATH)
        if not path.exists():
            raise CardNotFound(messages.NO_EXCEL_YET)
        return FileResponse(
            path,
            filename=path.name,
            media_type=(
                "application/vnd.openxmlformats-officedocument"
                ".spreadsheetml.sheet"
            ),
        )

    return router
