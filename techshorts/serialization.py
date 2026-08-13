from __future__ import annotations

from typing import Any

from techshorts.models import Job


def iso(value: Any) -> str | None:
    return value.isoformat() if value is not None else None


def job_summary(job: Job) -> dict[str, Any]:
    return {
        "id": job.id,
        "topic": job.topic,
        "category": job.category,
        "status": job.status,
        "progress": job.progress,
        "selected_hook": job.selected_hook,
        "scheduled_for": iso(job.scheduled_for),
        "approved_at": iso(job.approved_at),
        "published_at": iso(job.published_at),
        "created_at": iso(job.created_at),
        "updated_at": iso(job.updated_at),
        "retry_count": job.retry_count,
        "last_error_code": job.last_error_code,
        "has_video": bool(job.output_video_path),
        "export_path": job.export_path,
    }


def job_detail(job: Job) -> dict[str, Any]:
    result = job_summary(job)
    result.update(
        {
            "script": job.script,
            "research_summary": job.research_summary,
            "visual_prompt": job.visual_prompt,
            "review": job.review or {},
            "youtube_seo": job.youtube_seo or {},
            "tiktok_seo": job.tiktok_seo or {},
            "sources": job.sources or [],
            "output_video_url": f"/api/jobs/{job.id}/video" if job.output_video_path else None,
            "export_zip_url": f"/api/jobs/{job.id}/export.zip" if job.export_zip_path else None,
            "hooks": [
                {
                    "id": hook.id,
                    "text": hook.text,
                    "scores": hook.scores,
                    "model_judgment": hook.model_judgment,
                    "rank": hook.rank,
                    "selected": hook.selected,
                }
                for hook in job.hooks
            ],
            "errors": [
                {
                    "stage": error.stage,
                    "code": error.code,
                    "message": error.message,
                    "retryable": error.retryable,
                    "details": error.details,
                    "created_at": iso(error.created_at),
                }
                for error in reversed(job.errors)
            ],
            "publishing_attempts": [
                {
                    "platform": attempt.platform,
                    "status": attempt.status,
                    "external_id": attempt.external_id,
                    "response": attempt.response,
                    "last_error": attempt.last_error,
                    "updated_at": iso(attempt.updated_at),
                }
                for attempt in job.publishing_attempts
            ],
        }
    )
    return result
