from __future__ import annotations

import logging
import socket
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from techshorts.config import Settings
from techshorts.domain import Category, JobStatus, PublishingMode
from techshorts.model_router import ModelRouter
from techshorts.models import AppSetting, HookCandidate, Job, TopicHistory
from techshorts.publishing.base import PublishingError
from techshorts.publishing.service import PublishingService
from techshorts.repository import (
    DuplicateTopicError,
    assert_unique_topic,
    claim_next_job,
    get_publishing_mode,
    normalize_topic,
    record_failure,
    release_claim,
    resume_retryable_failure,
    topic_fingerprint,
    transition_job,
)
from techshorts.services.ai import AIService, AIServiceError
from techshorts.services.export import ExportService
from techshorts.services.media import MediaError, MediaService
from techshorts.style import StyleBible

logger = logging.getLogger(__name__)


class Pipeline:
    def __init__(
        self,
        settings: Settings,
        session: Session,
        *,
        ai: AIService | None = None,
        media: MediaService | None = None,
        exporter: ExportService | None = None,
        publisher: PublishingService | None = None,
    ) -> None:
        self.settings = settings
        self.session = session
        style = StyleBible.load(settings.style_bible_path)
        self.ai = ai or AIService(settings, ModelRouter(settings), style)
        self.media = media or MediaService(settings)
        self.exporter = exporter or ExportService(settings)
        self.publisher = publisher or PublishingService(settings, session)

    def process(self, job: Job) -> None:
        status = JobStatus(job.status)
        handlers = {
            JobStatus.IDEA: self._idea,
            JobStatus.RESEARCH: self._research,
            JobStatus.HOOK: self._hook,
            JobStatus.SCRIPT: self._script,
            JobStatus.REVIEW: self._review,
            JobStatus.READY_TO_RENDER: self._ready_to_render,
            JobStatus.RENDERING: self._rendering,
            JobStatus.COMPOSITING: self._compositing,
            JobStatus.SEO: self._seo,
            JobStatus.READY: self._ready,
            JobStatus.SCHEDULED: self._scheduled,
            JobStatus.PUBLISHING: self._publishing,
            JobStatus.FAILED: self._failed,
        }
        handler = handlers.get(status)
        if handler:
            handler(job)

    def _idea(self, job: Job) -> None:
        if job.auto_topic:
            recent = self.session.scalars(
                select(TopicHistory.topic).order_by(TopicHistory.created_at.desc()).limit(100)
            ).all()
            output = self.ai.generate_topics(
                count=1,
                categories=[Category(job.category)],
                recent_topics=list(recent),
                job_id=job.id,
            )
            if not output.ideas:
                raise AIServiceError(
                    "Topic generation returned no ideas", code="TOPIC_OUTPUT_EMPTY"
                )
            idea = output.ideas[0]
            try:
                assert_unique_topic(self.session, idea.topic, exclude_job_id=job.id)
            except DuplicateTopicError as exc:
                raise AIServiceError(str(exc), code="DUPLICATE_TOPIC", retryable=True) from exc
            job.topic = idea.topic
            job.normalized_topic = normalize_topic(idea.topic)
            job.category = idea.category.value
            job.auto_topic = False
            self.session.add(
                TopicHistory(
                    job_id=job.id,
                    topic=job.topic,
                    normalized_topic=job.normalized_topic,
                    fingerprint=topic_fingerprint(job.topic),
                )
            )
            self.session.commit()
        transition_job(self.session, job, JobStatus.RESEARCH, 8)

    def _research(self, job: Job) -> None:
        summary, sources = self.ai.research(
            topic=job.topic, category=Category(job.category), job_id=job.id
        )
        job.research_summary = summary
        job.sources = sources
        self.session.commit()
        transition_job(self.session, job, JobStatus.HOOK, 18)

    def _hook(self, job: Job) -> None:
        research = job.research_summary or "No external research was required."
        generated = self.ai.generate_hooks(
            topic=job.topic,
            category=Category(job.category),
            research=research,
            job_id=job.id,
        )
        ranked = self.ai.rank_hooks(
            topic=job.topic,
            research=research,
            candidates=generated.candidates,
            job_id=job.id,
        )
        if ranked.selected_index >= len(generated.candidates):
            raise AIServiceError("Selected hook index is invalid", code="HOOK_RANKING_INVALID")
        judgments = {item.index: item for item in ranked.judgments}
        if set(judgments) != set(range(len(generated.candidates))):
            raise AIServiceError(
                "Hook ranking did not score every candidate exactly once",
                code="HOOK_RANKING_INVALID",
            )
        job.hooks.clear()
        ordered = sorted(
            enumerate(generated.candidates),
            key=lambda pair: sum(
                [
                    judgments[pair[0]].clarity,
                    judgments[pair[0]].curiosity,
                    judgments[pair[0]].novelty,
                    judgments[pair[0]].accuracy,
                    judgments[pair[0]].density,
                    judgments[pair[0]].short_form_fit,
                ]
            ),
            reverse=True,
        )
        rank_by_index = {
            candidate_index: rank + 1 for rank, (candidate_index, _) in enumerate(ordered)
        }
        for index, text in enumerate(generated.candidates):
            judgment = judgments[index]
            self.session.add(
                HookCandidate(
                    job_id=job.id,
                    text=text,
                    scores={
                        "clarity": judgment.clarity,
                        "curiosity": judgment.curiosity,
                        "novelty": judgment.novelty,
                        "accuracy": judgment.accuracy,
                        "density": judgment.density,
                        "short_form_fit": judgment.short_form_fit,
                    },
                    model_judgment=judgment.rationale,
                    rank=rank_by_index[index],
                    selected=index == ranked.selected_index,
                )
            )
        job.selected_hook = generated.candidates[ranked.selected_index]
        review = dict(job.review or {})
        review["hook_selection_reason"] = ranked.selection_reason
        review["hook_scores_are_model_judgments"] = True
        job.review = review
        self.session.commit()
        transition_job(self.session, job, JobStatus.SCRIPT, 30)

    def _script(self, job: Job) -> None:
        output = self.ai.write_script(
            topic=job.topic,
            category=Category(job.category),
            hook=job.selected_hook or "",
            research=job.research_summary or "",
            job_id=job.id,
        )
        job.script = output.script
        review = dict(job.review or {})
        review["script_beats"] = [item.model_dump(mode="json") for item in output.beats]
        review["estimated_spoken_seconds"] = output.estimated_spoken_seconds
        job.review = review
        self.session.commit()
        transition_job(self.session, job, JobStatus.REVIEW, 42)

    def _review(self, job: Job) -> None:
        review = self.ai.review_content(
            topic=job.topic,
            category=Category(job.category),
            hook=job.selected_hook or "",
            script=job.script or "",
            research=job.research_summary or "",
            sources=job.sources or [],
            job_id=job.id,
        )
        merged = dict(job.review or {})
        merged["quality_gate"] = review.model_dump(mode="json")
        job.review = merged
        self.session.commit()
        if not review.pass_gate:
            raise AIServiceError(
                "Quality gate failed: " + review.rationale,
                code="QUALITY_GATE_FAILED",
                retryable=False,
            )
        visual = self.ai.build_visual_prompt(
            topic=job.topic,
            category=Category(job.category),
            script=job.script or "",
            job_id=job.id,
        )
        job.visual_prompt = visual.prompt
        self.session.commit()
        transition_job(self.session, job, JobStatus.READY_TO_RENDER, 52)

    def _ready_to_render(self, job: Job) -> None:
        if not job.narration_path:
            self.media.synthesize_narration(job)
            self.session.commit()
        if not (job.review or {}).get("caption_cues"):
            self.media.align_narration(job)
            self.session.commit()
        transition_job(self.session, job, JobStatus.RENDERING, 58)

    def _rendering(self, job: Job) -> None:
        self.media.render_remotion(job)
        self.session.commit()
        transition_job(self.session, job, JobStatus.COMPOSITING, 78)

    def _compositing(self, job: Job) -> None:
        if not job.output_video_path:
            raise MediaError("Remotion output is missing", code="REMOTION_OUTPUT_MISSING")
        transition_job(self.session, job, JobStatus.SEO, 86)

    def _seo(self, job: Job) -> None:
        common: dict[str, Any] = {
            "topic": job.topic,
            "category": Category(job.category),
            "hook": job.selected_hook or "",
            "script": job.script or "",
            "research": job.research_summary or "",
            "job_id": job.id,
        }
        if not job.youtube_seo:
            job.youtube_seo = self.ai.youtube_seo(**common).model_dump(mode="json")
            self.session.commit()
        if not job.tiktok_seo:
            job.tiktok_seo = self.ai.tiktok_seo(**common).model_dump(mode="json")
            self.session.commit()
        transition_job(self.session, job, JobStatus.READY, 94)

    def _ready(self, job: Job) -> None:
        now = datetime.now(UTC)
        scheduled = job.scheduled_for
        if scheduled and scheduled.tzinfo is None:
            scheduled = scheduled.replace(tzinfo=UTC)
        if scheduled and scheduled > now:
            transition_job(self.session, job, JobStatus.SCHEDULED, 96)
            return
        self._dispatch_or_export(job)

    def _scheduled(self, job: Job) -> None:
        self._dispatch_or_export(job)

    def _dispatch_or_export(self, job: Job) -> None:
        mode = get_publishing_mode(self.session, self.settings)
        if mode == PublishingMode.OFFLINE:
            export_dir, zip_path = self.exporter.export(job)
            job.export_path = str(export_dir)
            job.export_zip_path = str(zip_path)
            self.session.commit()
            transition_job(self.session, job, JobStatus.EXPORTED, 100)
        elif mode == PublishingMode.APPROVAL_REQUIRED and job.approved_at is None:
            job.next_retry_at = datetime.now(UTC) + timedelta(minutes=5)
            self.session.commit()
        else:
            transition_job(self.session, job, JobStatus.PUBLISHING, 97)

    def _publishing(self, job: Job) -> None:
        if self.publisher.process(job):
            self.publisher.mark_published(job)
            transition_job(self.session, job, JobStatus.PUBLISHED, 100)
        else:
            job.next_retry_at = datetime.now(UTC) + timedelta(seconds=20)
            self.session.commit()

    def _failed(self, job: Job) -> None:
        resume_retryable_failure(self.session, job)


class Worker:
    def __init__(self, settings: Settings, session_factory: Any) -> None:
        self.settings = settings
        self.session_factory = session_factory
        self.worker_id = f"{socket.gethostname()}-{uuid.uuid4().hex[:10]}"

    def run_once(self) -> bool:
        with self.session_factory() as session:
            heartbeat = session.get(AppSetting, "worker_heartbeat")
            heartbeat_value = f"{self.worker_id}|{datetime.now(UTC).isoformat()}"
            if heartbeat:
                heartbeat.value = heartbeat_value
            else:
                session.add(AppSetting(key="worker_heartbeat", value=heartbeat_value))
            session.commit()
            job = claim_next_job(session, self.worker_id, self.settings.worker_lease_seconds)
            if job is None:
                return False
            try:
                Pipeline(self.settings, session).process(job)
            except (AIServiceError, MediaError, PublishingError) as exc:
                record_failure(
                    session,
                    job,
                    code=getattr(exc, "code", "PIPELINE_ERROR"),
                    message=str(exc),
                    retryable=bool(getattr(exc, "retryable", False)),
                )
            except Exception as exc:
                logger.exception("Unhandled pipeline error for job %s", job.id)
                record_failure(
                    session,
                    job,
                    code="INTERNAL_ERROR",
                    message=f"{type(exc).__name__}: {exc}",
                    retryable=False,
                )
            finally:
                session.refresh(job)
                if job.claimed_by == self.worker_id:
                    release_claim(session, job)
            return True
