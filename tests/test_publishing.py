from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.orm import Session

from techshorts.config import Settings
from techshorts.domain import Category
from techshorts.publishing.base import OfflinePublishingBlocked, PublishingError
from techshorts.publishing.service import PublishingService
from techshorts.publishing.tiktok import build_tiktok_init_body
from techshorts.publishing.youtube import build_youtube_body
from techshorts.repository import create_job


def test_offline_mode_cannot_reach_publishers(session: Session, settings: Settings) -> None:
    job = create_job(session, settings, "Offline guard test", Category.TECH_FACTS)

    with pytest.raises(OfflinePublishingBlocked):
        PublishingService(settings, session).process(job)

    assert job.publishing_attempts == []


def test_youtube_mapping_keeps_tags_separate_and_schedules_private(
    session: Session, settings: Settings
) -> None:
    job = create_job(session, settings, "YouTube mapping", Category.WEB_DEVELOPMENT)
    job.youtube_seo = {
        "title": "Why browsers build a DOM #Shorts",
        "description": "A concise explanation.",
        "hashtags": ["#WebDev"],
        "tags": ["DOM", "web development"],
    }
    job.scheduled_for = datetime.now(UTC) + timedelta(days=1)

    body = build_youtube_body(job, settings)

    assert body["snippet"]["tags"] == ["DOM", "web development"]
    assert "#WebDev" not in body["snippet"]["tags"]
    assert body["status"]["privacyStatus"] == "private"
    assert body["status"]["publishAt"].endswith("Z")


def test_tiktok_mapping_discloses_ai_and_validates_creator_privacy(
    session: Session, settings: Settings
) -> None:
    job = create_job(session, settings, "TikTok mapping", Category.ARTIFICIAL_INTELLIGENCE)
    job.tiktok_seo = {"caption": "How model weights shape an answer", "hashtags": ["#AI"]}

    body = build_tiktok_init_body(job, settings, 2048, ["SELF_ONLY"])

    assert body["post_info"]["is_aigc"] is True
    assert body["post_info"]["title"].endswith("#AI")
    assert body["source_info"]["video_size"] == 2048

    with pytest.raises(PublishingError, match="privacy level"):
        build_tiktok_init_body(job, settings, 2048, ["PUBLIC_TO_EVERYONE"])
