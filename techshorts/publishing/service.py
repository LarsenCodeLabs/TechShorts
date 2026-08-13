from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from techshorts.config import Settings
from techshorts.domain import Platform, PublishingMode
from techshorts.models import Job, PublishingAttempt
from techshorts.publishing.base import OfflinePublishingBlocked, PublishingError
from techshorts.publishing.tiktok import TikTokPublisher
from techshorts.publishing.youtube import YouTubePublisher
from techshorts.repository import get_publishing_mode


class PublishingService:
    def __init__(self, settings: Settings, session: Session) -> None:
        self.settings = settings
        self.session = session

    def _guard(self, job: Job) -> PublishingMode:
        mode = get_publishing_mode(self.session, self.settings)
        if mode == PublishingMode.OFFLINE:
            raise OfflinePublishingBlocked()
        if mode == PublishingMode.APPROVAL_REQUIRED and job.approved_at is None:
            raise PublishingError(
                "Job has not been approved", code="APPROVAL_REQUIRED", retryable=False
            )
        return mode

    def process(self, job: Job) -> bool:
        self._guard(job)
        youtube_complete = self._process_youtube(job)
        tiktok_complete = self._process_tiktok(job)
        return youtube_complete and tiktok_complete

    def _attempt(self, job: Job, platform: Platform) -> PublishingAttempt:
        key = f"{job.id}:{platform.value}"
        attempt = self.session.scalar(
            select(PublishingAttempt).where(PublishingAttempt.idempotency_key == key)
        )
        if attempt is None:
            attempt = PublishingAttempt(
                job_id=job.id,
                platform=platform.value,
                idempotency_key=key,
                status="PENDING",
            )
            self.session.add(attempt)
            self.session.commit()
        return attempt

    def _process_youtube(self, job: Job) -> bool:
        attempt = self._attempt(job, Platform.YOUTUBE)
        if attempt.status == "COMPLETE":
            return True
        attempt.status = "IN_PROGRESS"
        self.session.commit()
        try:
            result = YouTubePublisher(self.settings, self.session).publish(job)
        except PublishingError as exc:
            attempt.status = "FAILED"
            attempt.last_error = str(exc)
            self.session.commit()
            raise
        attempt.status = result.status
        attempt.external_id = result.external_id
        attempt.response = result.response
        attempt.last_error = None
        self.session.commit()
        return result.status == "COMPLETE"

    def _process_tiktok(self, job: Job) -> bool:
        attempt = self._attempt(job, Platform.TIKTOK)
        if attempt.status == "COMPLETE":
            return True
        publisher = TikTokPublisher(self.settings, self.session)
        try:
            if attempt.external_id:
                result = publisher.status(attempt.external_id)
            else:
                attempt.status = "IN_PROGRESS"
                self.session.commit()
                result = publisher.dispatch(job)
        except PublishingError as exc:
            attempt.status = "FAILED"
            attempt.last_error = str(exc)
            self.session.commit()
            raise
        finally:
            publisher.close()
        attempt.status = result.status
        attempt.external_id = result.external_id
        attempt.response = result.response
        attempt.last_error = None
        self.session.commit()
        return result.status == "COMPLETE"

    def mark_published(self, job: Job) -> None:
        job.published_at = datetime.now(UTC)
        self.session.commit()
