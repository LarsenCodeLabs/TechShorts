from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.orm import Session, sessionmaker

from techshorts.config import Settings
from techshorts.domain import Category, JobStatus, PublishingMode
from techshorts.repository import (
    DuplicateTopicError,
    InvalidTransitionError,
    claim_next_job,
    create_job,
    get_publishing_mode,
    is_semantic_duplicate,
    record_failure,
    set_publishing_mode,
    transition_job,
)


def test_database_create_and_state_transitions(session: Session, settings: Settings) -> None:
    job = create_job(session, settings, "Why CSS Grid changed layout", Category.WEB_DESIGN)
    assert job.status == JobStatus.IDEA.value

    transition_job(session, job, JobStatus.RESEARCH, 10)
    assert job.status == JobStatus.RESEARCH.value
    assert job.progress == 10

    with pytest.raises(InvalidTransitionError):
        transition_job(session, job, JobStatus.PUBLISHED)


def test_duplicate_topics_allow_explicit_series_parts(session: Session, settings: Settings) -> None:
    create_job(session, settings, "History of JavaScript Part 1", Category.TECH_HISTORY)

    with pytest.raises(DuplicateTopicError):
        create_job(session, settings, "History of JavaScript Part 1", Category.TECH_HISTORY)

    follow_up = create_job(
        session,
        settings,
        "History of JavaScript Part 2",
        Category.TECH_HISTORY,
    )
    assert follow_up.id
    assert is_semantic_duplicate("The birth of CSS Grid", "Birth of CSS grid")


def test_publishing_mode_persists_in_database(session: Session, settings: Settings) -> None:
    assert get_publishing_mode(session, settings) == PublishingMode.OFFLINE
    set_publishing_mode(session, PublishingMode.AUTOMATIC)
    assert get_publishing_mode(session, settings) == PublishingMode.AUTOMATIC


def test_retry_records_error_and_bounded_backoff(session: Session, settings: Settings) -> None:
    job = create_job(session, settings, "A retryable rendering fact", Category.TECH_FACTS)
    transition_job(session, job, JobStatus.RESEARCH)

    record_failure(
        session,
        job,
        code="TEMPORARY",
        message="Transient provider failure",
        retryable=True,
    )

    assert job.status == JobStatus.FAILED.value
    assert job.resume_status == JobStatus.RESEARCH.value
    assert job.retry_count == 1
    assert job.next_retry_at is not None
    assert job.errors[0].code == "TEMPORARY"


def test_claim_prevents_duplicate_dispatch(
    session_factory: sessionmaker[Session], settings: Settings
) -> None:
    with session_factory() as first:
        job = create_job(first, settings, "Lease ownership test", Category.PROGRAMMING)
        claimed = claim_next_job(first, "worker-a", 300)
        assert claimed and claimed.id == job.id

    with session_factory() as second:
        assert claim_next_job(second, "worker-b", 300) is None
        locked = second.get(type(job), job.id)
        assert locked is not None
        locked.lease_until = datetime.now(UTC) - timedelta(seconds=1)
        second.commit()
        reclaimed = claim_next_job(second, "worker-b", 300)
        assert reclaimed and reclaimed.claimed_by == "worker-b"
