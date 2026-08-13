from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from techshorts.config import Settings
from techshorts.models import CalendarBatch
from techshorts.repository import DuplicateTopicError, create_job
from techshorts.schemas import CalendarCreate


class CalendarService:
    def __init__(self, settings: Settings, session: Session) -> None:
        self.settings = settings
        self.session = session

    def generate(self, request: CalendarCreate) -> CalendarBatch:
        if request.idempotency_key:
            existing = self.session.scalar(
                select(CalendarBatch).where(CalendarBatch.request_key == request.idempotency_key)
            )
            if existing:
                return existing
        batch = CalendarBatch(
            request_key=request.idempotency_key,
            start_date=request.start_date.isoformat(),
            days=request.days,
            posts_per_day=request.posts_per_day,
            posting_windows=request.posting_windows,
            categories=[item.value for item in request.categories],
            created_job_ids=[],
        )
        self.session.add(batch)
        self.session.commit()

        topic_index = 0
        created: list[str] = []
        slot_index = 0
        for day_offset in range(request.days):
            current_date = request.start_date + timedelta(days=day_offset)
            for daily_index in range(request.posts_per_day):
                category = request.categories[slot_index % len(request.categories)]
                hour, minute = (
                    int(value) for value in request.posting_windows[daily_index].split(":")
                )
                local_datetime = datetime(
                    current_date.year,
                    current_date.month,
                    current_date.day,
                    hour,
                    minute,
                    tzinfo=self.settings.timezone,
                )
                scheduled_for = local_datetime.astimezone(UTC)
                supplied_topic = (
                    request.topics[topic_index].strip() if topic_index < len(request.topics) else ""
                )
                if supplied_topic:
                    try:
                        job = create_job(
                            self.session,
                            self.settings,
                            supplied_topic,
                            category,
                            scheduled_for,
                        )
                    except DuplicateTopicError:
                        supplied_topic = ""
                if not supplied_topic:
                    placeholder = f"AUTO {category.value} {uuid.uuid4().hex[:10]}"
                    job = create_job(
                        self.session,
                        self.settings,
                        placeholder,
                        category,
                        scheduled_for,
                        auto_topic=True,
                    )
                created.append(job.id)
                slot_index += 1
                topic_index += 1
        batch.created_job_ids = created
        self.session.commit()
        return batch
