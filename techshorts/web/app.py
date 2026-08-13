from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Annotated, Any

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from techshorts.config import Settings, get_settings
from techshorts.database import get_session
from techshorts.domain import JobStatus, Platform
from techshorts.model_router import ModelRouter
from techshorts.models import AppSetting, Job, OAuthCredential
from techshorts.repository import (
    DuplicateTopicError,
    create_job,
    get_job,
    get_publishing_mode,
    pipeline_counts,
    set_publishing_mode,
    transition_job,
)
from techshorts.schemas import CalendarCreate, JobCreate, JobEdit, ModeUpdate
from techshorts.serialization import job_detail, job_summary
from techshorts.services.calendar import CalendarService
from techshorts.services.export import ExportService
from techshorts.services.media import MediaError, MediaService
from techshorts.services.oauth import OAuthError, OAuthService
from techshorts.style import StyleBible, StyleBibleError
from techshorts.web.auth import BasicAuthMiddleware, SecurityHeadersMiddleware

SessionDep = Annotated[Session, Depends(get_session)]


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings: Settings = app.state.settings
    settings.ensure_directories()
    yield


def create_app(settings: Settings | None = None) -> FastAPI:
    cfg = settings or get_settings()
    app = FastAPI(
        title="TechShorts AI",
        version="1.0.0",
        docs_url="/api/docs" if cfg.app_env != "production" else None,
        redoc_url=None,
        lifespan=lifespan,
    )
    app.state.settings = cfg
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(BasicAuthMiddleware, settings=cfg)
    static_dir = Path(__file__).resolve().parent / "static"
    templates_dir = Path(__file__).resolve().parent / "templates"
    app.mount("/static", StaticFiles(directory=static_dir), name="static")
    templates = Jinja2Templates(directory=templates_dir)

    @app.get("/", response_class=HTMLResponse)
    def dashboard(request: Request) -> HTMLResponse:
        return templates.TemplateResponse(
            request=request,
            name="dashboard.html",
            context={"app_env": cfg.app_env},
        )

    @app.get("/health")
    def health(session: SessionDep) -> dict[str, Any]:
        session.execute(text("SELECT 1"))
        media = MediaService(cfg).availability()
        return {"status": "ok", "database": True, **media}

    @app.get("/brand/{asset_name}")
    def brand_asset(asset_name: str) -> FileResponse:
        assets = {"style-frame.png": cfg.style_frame_path, "grid-plate.png": cfg.grid_plate_path}
        target = assets.get(asset_name)
        if target is None or not target.is_file():
            raise HTTPException(status_code=404, detail="Brand reference not found")
        return FileResponse(target, media_type="image/png")

    @app.get("/api/dashboard")
    def dashboard_data(session: SessionDep) -> dict[str, Any]:
        now = datetime.now(UTC)
        local_now = now.astimezone(cfg.timezone)
        local_start = local_now.replace(hour=0, minute=0, second=0, microsecond=0)
        utc_start = local_start.astimezone(UTC)
        counts = pipeline_counts(session)
        running = (
            session.scalar(
                select(func.count(Job.id)).where(
                    Job.lease_until.is_not(None), Job.lease_until > now
                )
            )
            or 0
        )
        jobs_today = (
            session.scalar(select(func.count(Job.id)).where(Job.created_at >= utc_start)) or 0
        )
        awaiting = (
            session.scalar(
                select(func.count(Job.id)).where(
                    Job.status.in_([JobStatus.READY.value, JobStatus.SCHEDULED.value]),
                    Job.approved_at.is_(None),
                )
            )
            or 0
        )
        next_scheduled = session.scalar(
            select(Job.scheduled_for)
            .where(Job.scheduled_for > now, Job.status == JobStatus.SCHEDULED.value)
            .order_by(Job.scheduled_for.asc())
            .limit(1)
        )
        jobs = session.scalars(select(Job).order_by(Job.created_at.desc()).limit(50)).all()
        heartbeat = session.get(AppSetting, "worker_heartbeat")
        worker = _worker_status(heartbeat.value if heartbeat else None, now)
        mode = get_publishing_mode(session, cfg)
        connections = {
            platform.value.lower(): session.scalar(
                select(func.count(OAuthCredential.id)).where(
                    OAuthCredential.platform == platform.value
                )
            )
            > 0
            for platform in Platform
        }
        try:
            style = StyleBible.load(cfg.style_bible_path)
            style_status = {"loaded": True, "sha256": style.sha256[:12], "path": style.path.name}
        except StyleBibleError as exc:
            style_status = {"loaded": False, "error": str(exc)}
        return {
            "generated_at": now.isoformat(),
            "publishing_mode": mode.value,
            "metrics": {
                "jobs_today": jobs_today,
                "queued": sum(
                    counts.get(status.value, 0)
                    for status in [
                        JobStatus.IDEA,
                        JobStatus.RESEARCH,
                        JobStatus.HOOK,
                        JobStatus.SCRIPT,
                        JobStatus.REVIEW,
                        JobStatus.READY_TO_RENDER,
                    ]
                ),
                "running": running,
                "awaiting_approval": awaiting,
                "ready": counts.get(JobStatus.READY.value, 0),
                "scheduled": counts.get(JobStatus.SCHEDULED.value, 0),
                "published": counts.get(JobStatus.PUBLISHED.value, 0),
                "exported": counts.get(JobStatus.EXPORTED.value, 0),
                "failed": counts.get(JobStatus.FAILED.value, 0),
                "paused": counts.get(JobStatus.PAUSED.value, 0),
            },
            "pipeline": counts,
            "system": {
                "openai_configured": bool(cfg.openai_api_key),
                "youtube_connected": connections["youtube"],
                "tiktok_connected": connections["tiktok"],
                "worker": worker,
                "next_scheduled": next_scheduled.isoformat() if next_scheduled else None,
                "media": MediaService(cfg).availability(),
                "style": style_status,
            },
            "models": ModelRouter(cfg).public_map(),
            "jobs": [job_summary(job) for job in jobs],
        }

    @app.post("/api/jobs", status_code=201)
    def new_job(payload: JobCreate, session: SessionDep) -> dict[str, Any]:
        try:
            job = create_job(
                session,
                cfg,
                payload.topic,
                payload.category,
                payload.scheduled_for,
            )
        except DuplicateTopicError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return job_summary(job)

    @app.get("/api/jobs/{job_id}")
    def inspect_job(job_id: str, session: SessionDep) -> dict[str, Any]:
        job = get_job(session, job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="Job not found")
        return job_detail(job)

    @app.patch("/api/jobs/{job_id}")
    def edit_job(job_id: str, payload: JobEdit, session: SessionDep) -> dict[str, Any]:
        job = get_job(session, job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="Job not found")
        if job.status in {
            JobStatus.PUBLISHING.value,
            JobStatus.PUBLISHED.value,
            JobStatus.CANCELED.value,
        }:
            raise HTTPException(status_code=409, detail="Job can no longer be edited")
        changes = payload.model_dump(exclude_unset=True)
        if "selected_hook" in changes:
            job.selected_hook = changes["selected_hook"]
        if "script" in changes:
            job.script = changes["script"]
            job.youtube_seo = {}
            job.tiktok_seo = {}
            job.narration_path = None
            job.output_video_path = None
            review = dict(job.review or {})
            review.pop("caption_cues", None)
            review.pop("audio_sync", None)
            job.review = review
        youtube = dict(job.youtube_seo or {})
        tiktok = dict(job.tiktok_seo or {})
        if "youtube_title" in changes:
            youtube["title"] = changes["youtube_title"]
        if "youtube_description" in changes:
            youtube["description"] = changes["youtube_description"]
        if "tiktok_caption" in changes:
            tiktok["caption"] = changes["tiktok_caption"]
        job.youtube_seo = youtube
        job.tiktok_seo = tiktok
        session.commit()
        return job_detail(job)

    @app.post("/api/jobs/{job_id}/actions/{action}")
    def job_action(job_id: str, action: str, session: SessionDep) -> dict[str, Any]:
        job = get_job(session, job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="Job not found")
        now = datetime.now(UTC)
        try:
            if action == "approve":
                job.approved_at = now
                job.next_retry_at = None
                session.commit()
            elif action == "pause":
                if job.status == JobStatus.PAUSED.value:
                    return job_detail(job)
                job.paused_from = job.status
                transition_job(session, job, JobStatus.PAUSED, job.progress)
            elif action == "resume":
                if job.status != JobStatus.PAUSED.value or not job.paused_from:
                    raise HTTPException(status_code=409, detail="Job is not resumable")
                transition_job(session, job, JobStatus(job.paused_from), job.progress)
                job.paused_from = None
                job.next_retry_at = None
                session.commit()
            elif action == "retry":
                if job.status != JobStatus.FAILED.value or not job.resume_status:
                    raise HTTPException(status_code=409, detail="Job is not retryable")
                job.status = job.resume_status
                job.next_retry_at = None
                job.last_error_code = None
                session.commit()
            elif action == "export":
                export_dir, zip_path = ExportService(cfg).export(job)
                job.export_path = str(export_dir)
                job.export_zip_path = str(zip_path)
                if job.status in {JobStatus.READY.value, JobStatus.SCHEDULED.value}:
                    transition_job(session, job, JobStatus.EXPORTED, 100)
                else:
                    session.commit()
            elif action == "cancel":
                transition_job(session, job, JobStatus.CANCELED, job.progress)
            else:
                raise HTTPException(status_code=404, detail="Unknown action")
        except MediaError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return job_detail(job)

    @app.get("/api/jobs/{job_id}/video")
    def job_video(job_id: str, session: SessionDep) -> FileResponse:
        job = get_job(session, job_id, details=False)
        path = _validated_job_file(job, job.output_video_path if job else None, cfg.media_dir)
        return FileResponse(path, media_type="video/mp4", filename=f"{job_id}.mp4")

    @app.get("/api/jobs/{job_id}/export.zip")
    def job_export(job_id: str, session: SessionDep) -> FileResponse:
        job = get_job(session, job_id, details=False)
        path = _validated_job_file(job, job.export_zip_path if job else None, cfg.export_dir)
        return FileResponse(path, media_type="application/zip", filename=f"techshorts-{job_id}.zip")

    @app.post("/api/calendar", status_code=201)
    def generate_calendar(payload: CalendarCreate, session: SessionDep) -> dict[str, Any]:
        try:
            batch = CalendarService(cfg, session).generate(payload)
        except IntegrityError as exc:
            session.rollback()
            raise HTTPException(
                status_code=409, detail="Calendar request is already being processed"
            ) from exc
        return {
            "id": batch.id,
            "created_job_ids": batch.created_job_ids,
            "count": len(batch.created_job_ids),
        }

    @app.put("/api/settings/mode")
    def update_mode(payload: ModeUpdate, session: SessionDep) -> dict[str, str]:
        set_publishing_mode(session, payload.mode)
        return {"publishing_mode": payload.mode.value}

    @app.get("/api/style-bible")
    def style_bible() -> dict[str, str]:
        style = StyleBible.load(cfg.style_bible_path)
        return {"content": style.content, "sha256": style.sha256, "path": style.path.name}

    @app.get("/oauth/youtube/start")
    def youtube_start(session: SessionDep) -> RedirectResponse:
        try:
            return RedirectResponse(OAuthService(cfg, session).youtube_authorization_url())
        except OAuthError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @app.get("/oauth/youtube/callback")
    def youtube_callback(
        session: SessionDep,
        state: str = Query(min_length=20, max_length=200),
        code: str = Query(min_length=3, max_length=1000),
    ) -> RedirectResponse:
        try:
            OAuthService(cfg, session).youtube_callback(state=state, code=code)
        except OAuthError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return RedirectResponse("/?connected=youtube", status_code=303)

    @app.get("/oauth/tiktok/start")
    def tiktok_start(session: SessionDep) -> RedirectResponse:
        try:
            return RedirectResponse(OAuthService(cfg, session).tiktok_authorization_url())
        except OAuthError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @app.get("/oauth/tiktok/callback")
    def tiktok_callback(
        session: SessionDep,
        state: str = Query(min_length=20, max_length=200),
        code: str = Query(min_length=3, max_length=1000),
    ) -> RedirectResponse:
        try:
            OAuthService(cfg, session).tiktok_callback(state=state, code=code)
        except OAuthError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return RedirectResponse("/?connected=tiktok", status_code=303)

    return app


def _worker_status(value: str | None, now: datetime) -> dict[str, Any]:
    if not value or "|" not in value:
        return {"online": False, "worker_id": None, "last_seen": None}
    worker_id, stamp = value.split("|", 1)
    try:
        last_seen = datetime.fromisoformat(stamp)
        if last_seen.tzinfo is None:
            last_seen = last_seen.replace(tzinfo=UTC)
        online = now - last_seen < timedelta(seconds=45)
    except ValueError:
        return {"online": False, "worker_id": worker_id, "last_seen": None}
    return {"online": online, "worker_id": worker_id, "last_seen": last_seen.isoformat()}


def _validated_job_file(job: Job | None, path_value: str | None, root: Path) -> Path:
    if job is None or not path_value:
        raise HTTPException(status_code=404, detail="File not found")
    path = Path(path_value).resolve()
    resolved_root = root.resolve()
    if resolved_root not in path.parents or not path.is_file():
        raise HTTPException(status_code=404, detail="File not found")
    return path


app = create_app()
