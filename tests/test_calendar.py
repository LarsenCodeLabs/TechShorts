from __future__ import annotations

from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from techshorts.config import Settings
from techshorts.domain import Category
from techshorts.models import Job
from techshorts.schemas import CalendarCreate
from techshorts.services.calendar import CalendarService


def test_calendar_is_idempotent_and_rotates_categories(
    session: Session, settings: Settings
) -> None:
    request = CalendarCreate(
        start_date=date(2026, 8, 13),
        days=2,
        posts_per_day=2,
        posting_windows=["09:30", "17:30"],
        categories=[Category.PROGRAMMING, Category.WEB_DESIGN],
        idempotency_key="calendar-request-001",
    )
    service = CalendarService(settings, session)

    first = service.generate(request)
    second = service.generate(request)

    assert first.id == second.id
    assert len(first.created_job_ids) == 4
    assert session.scalar(select(func.count(Job.id))) == 4
    jobs = session.scalars(select(Job).order_by(Job.created_at)).all()
    assert [job.category for job in jobs] == [
        Category.PROGRAMMING.value,
        Category.WEB_DESIGN.value,
        Category.PROGRAMMING.value,
        Category.WEB_DESIGN.value,
    ]
    assert all(job.scheduled_for is not None for job in jobs)
