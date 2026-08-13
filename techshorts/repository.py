from __future__ import annotations

import hashlib
import re
from datetime import UTC, datetime, timedelta
from difflib import SequenceMatcher

from sqlalchemy import Select, func, or_, select, update
from sqlalchemy.orm import Session, selectinload

from techshorts.config import Settings
from techshorts.domain import TERMINAL_STATUSES, Category, JobStatus, PublishingMode, can_transition
from techshorts.models import AppSetting, ErrorEvent, Job, TopicHistory


class InvalidTransitionError(RuntimeError):
    pass


class DuplicateTopicError(RuntimeError):
    pass


def normalize_topic(topic: str) -> str:
    value = re.sub(r"[^a-z0-9\s]", " ", topic.casefold())
    value = re.sub(r"\b(part|episode|pt)\s+\d+\b", "", value)
    return " ".join(value.split())


def topic_fingerprint(topic: str) -> str:
    return hashlib.sha256(normalize_topic(topic).encode()).hexdigest()


def series_number(topic: str) -> int | None:
    match = re.search(r"\b(?:part|episode|pt)\s+(\d+)\b", topic.casefold())
    return int(match.group(1)) if match else None


def is_semantic_duplicate(candidate: str, previous: str, threshold: float = 0.88) -> bool:
    candidate_part = series_number(candidate)
    previous_part = series_number(previous)
    if candidate_part is not None and candidate_part != previous_part:
        return False
    left = normalize_topic(candidate)
    right = normalize_topic(previous)
    if left == right:
        return True
    left_tokens = set(left.split())
    right_tokens = set(right.split())
    union = left_tokens | right_tokens
    jaccard = len(left_tokens & right_tokens) / len(union) if union else 1.0
    return max(jaccard, SequenceMatcher(None, left, right).ratio()) >= threshold


def assert_unique_topic(session: Session, topic: str, exclude_job_id: str | None = None) -> None:
    statement = select(TopicHistory).order_by(TopicHistory.created_at.desc()).limit(250)
    history = session.scalars(statement).all()
    for item in history:
        if item.job_id != exclude_job_id and is_semantic_duplicate(topic, item.topic):
            raise DuplicateTopicError(f'Topic is too similar to prior topic "{item.topic}"')


def create_job(
    session: Session,
    settings: Settings,
    topic: str,
    category: Category,
    scheduled_for: datetime | None = None,
    *,
    auto_topic: bool = False,
) -> Job:
    if not auto_topic:
        assert_unique_topic(session, topic)
    job = Job(
        topic=topic.strip(),
        normalized_topic=normalize_topic(topic),
        category=category.value,
        status=JobStatus.IDEA.value,
        scheduled_for=scheduled_for,
        max_retries=settings.max_job_retries,
        auto_topic=auto_topic,
    )
    session.add(job)
    session.flush()
    if not auto_topic:
        session.add(
            TopicHistory(
                job_id=job.id,
                topic=job.topic,
                normalized_topic=job.normalized_topic,
                fingerprint=topic_fingerprint(job.topic),
            )
        )
    session.commit()
    session.refresh(job)
    return job


def get_job(session: Session, job_id: str, *, details: bool = True) -> Job | None:
    statement: Select[tuple[Job]] = select(Job).where(Job.id == job_id)
    if details:
        statement = statement.options(
            selectinload(Job.hooks), selectinload(Job.errors), selectinload(Job.publishing_attempts)
        )
    return session.scalar(statement)


def transition_job(
    session: Session, job: Job, target: JobStatus, progress: int | None = None
) -> Job:
    current = JobStatus(job.status)
    if not can_transition(current, target):
        raise InvalidTransitionError(f"Cannot transition {current.value} to {target.value}")
    job.status = target.value
    if progress is not None:
        job.progress = max(0, min(progress, 100))
    job.updated_at = datetime.now(UTC)
    session.commit()
    return job


def get_publishing_mode(session: Session, settings: Settings) -> PublishingMode:
    stored = session.get(AppSetting, "publishing_mode")
    if stored:
        return PublishingMode(stored.value)
    setting = AppSetting(key="publishing_mode", value=settings.publishing_mode.value)
    session.add(setting)
    session.commit()
    return settings.publishing_mode


def set_publishing_mode(session: Session, mode: PublishingMode) -> PublishingMode:
    setting = session.get(AppSetting, "publishing_mode")
    if setting:
        setting.value = mode.value
    else:
        session.add(AppSetting(key="publishing_mode", value=mode.value))
    session.commit()
    return mode


def claim_next_job(session: Session, worker_id: str, lease_seconds: int) -> Job | None:
    now = datetime.now(UTC)
    excluded = [status.value for status in TERMINAL_STATUSES | {JobStatus.PAUSED}]
    statement = (
        select(Job.id)
        .where(
            Job.status.not_in(excluded),
            or_(Job.lease_until.is_(None), Job.lease_until < now),
            or_(Job.next_retry_at.is_(None), Job.next_retry_at <= now),
            or_(
                Job.status != JobStatus.SCHEDULED.value,
                Job.scheduled_for.is_(None),
                Job.scheduled_for <= now,
            ),
        )
        .order_by(Job.created_at.asc())
        .limit(1)
    )
    candidate_id = session.scalar(statement)
    if not candidate_id:
        return None
    result = session.execute(
        update(Job)
        .where(
            Job.id == candidate_id,
            or_(Job.lease_until.is_(None), Job.lease_until < now),
        )
        .values(claimed_by=worker_id, lease_until=now + timedelta(seconds=lease_seconds))
    )
    session.commit()
    if result.rowcount != 1:
        return None
    return get_job(session, candidate_id)


def release_claim(session: Session, job: Job) -> None:
    job.claimed_by = None
    job.lease_until = None
    session.commit()


def record_failure(
    session: Session,
    job: Job,
    *,
    code: str,
    message: str,
    retryable: bool,
    details: dict[str, object] | None = None,
) -> None:
    failed_from = job.status
    job.resume_status = failed_from
    job.status = JobStatus.FAILED.value
    job.last_error_code = code
    job.retry_count += 1
    if retryable and job.retry_count <= job.max_retries:
        job.next_retry_at = datetime.now(UTC) + timedelta(seconds=min(300, 2**job.retry_count * 5))
    else:
        job.next_retry_at = None
    job.claimed_by = None
    job.lease_until = None
    session.add(
        ErrorEvent(
            job_id=job.id,
            stage=failed_from,
            code=code,
            message=message[:4000],
            retryable=retryable,
            details=details or {},
        )
    )
    session.commit()


def resume_retryable_failure(session: Session, job: Job) -> bool:
    if job.status != JobStatus.FAILED.value or not job.resume_status:
        return False
    if job.retry_count > job.max_retries:
        return False
    job.status = job.resume_status
    job.next_retry_at = None
    job.claimed_by = None
    job.lease_until = None
    session.commit()
    return True


def pipeline_counts(session: Session) -> dict[str, int]:
    rows = session.execute(select(Job.status, func.count(Job.id)).group_by(Job.status)).all()
    return {str(status): int(count) for status, count in rows}
