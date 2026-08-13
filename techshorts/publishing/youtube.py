from __future__ import annotations

import json
from datetime import UTC
from pathlib import Path
from typing import Any

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaFileUpload
from sqlalchemy.orm import Session

from techshorts.config import Settings
from techshorts.crypto import CredentialEncryptionError, SecretBox
from techshorts.domain import Platform
from techshorts.models import Job, OAuthCredential
from techshorts.publishing.base import PublishingError, PublishResult
from techshorts.services.oauth import YOUTUBE_SCOPES


class YouTubePublisher:
    def __init__(self, settings: Settings, session: Session) -> None:
        self.settings = settings
        self.session = session

    def _credentials(self) -> Credentials:
        record = (
            self.session.query(OAuthCredential)
            .filter_by(platform=Platform.YOUTUBE.value)
            .one_or_none()
        )
        if record is None:
            raise PublishingError(
                "YouTube is not connected", code="YOUTUBE_NOT_CONNECTED", retryable=False
            )
        try:
            payload = SecretBox(self.settings.app_encryption_key).decrypt_json(
                record.encrypted_payload
            )
            credentials = Credentials.from_authorized_user_info(payload, YOUTUBE_SCOPES)
        except (CredentialEncryptionError, ValueError) as exc:
            raise PublishingError(
                "YouTube credential is unreadable",
                code="YOUTUBE_CREDENTIAL_INVALID",
                retryable=False,
            ) from exc
        if credentials.expired and credentials.refresh_token:
            try:
                credentials.refresh(Request())
            except Exception as exc:
                raise PublishingError(
                    "YouTube OAuth refresh failed", code="YOUTUBE_REFRESH_FAILED", retryable=True
                ) from exc
            record.encrypted_payload = SecretBox(self.settings.app_encryption_key).encrypt_json(
                json.loads(credentials.to_json())
            )
            self.session.commit()
        if not credentials.valid:
            raise PublishingError(
                "YouTube credential is not valid",
                code="YOUTUBE_CREDENTIAL_INVALID",
                retryable=False,
            )
        return credentials

    def publish(self, job: Job) -> PublishResult:
        if not job.output_video_path or not Path(job.output_video_path).is_file():
            raise PublishingError("Finished video is missing", code="YOUTUBE_VIDEO_MISSING")
        body = build_youtube_body(job, self.settings)
        try:
            youtube = build("youtube", "v3", credentials=self._credentials(), cache_discovery=False)
            request = youtube.videos().insert(
                part="snippet,status",
                body=body,
                media_body=MediaFileUpload(
                    job.output_video_path, chunksize=4 * 1024 * 1024, resumable=True
                ),
                notifySubscribers=False,
            )
            response: dict[str, Any] | None = None
            while response is None:
                _, response = request.next_chunk()
        except HttpError as exc:
            status_code = int(getattr(exc.resp, "status", 500))
            retryable = status_code in {408, 429, 500, 502, 503, 504}
            code = "YOUTUBE_QUOTA" if status_code == 403 else "YOUTUBE_API_ERROR"
            raise PublishingError(
                f"YouTube upload failed ({status_code})", code=code, retryable=retryable
            ) from exc
        except OSError as exc:
            raise PublishingError(
                "YouTube upload could not read video", code="YOUTUBE_FILE_ERROR"
            ) from exc
        video_id = response.get("id") if response else None
        if not video_id:
            raise PublishingError(
                "YouTube returned no video ID", code="YOUTUBE_INVALID_RESPONSE", retryable=True
            )
        return PublishResult(
            status="COMPLETE", external_id=str(video_id), response={"id": video_id}
        )


def build_youtube_body(job: Job, settings: Settings) -> dict[str, Any]:
    seo = job.youtube_seo or {}
    status: dict[str, Any] = {
        "privacyStatus": settings.youtube_privacy_status,
        "selfDeclaredMadeForKids": False,
        "containsSyntheticMedia": False,
    }
    if job.scheduled_for:
        status["privacyStatus"] = "private"
        scheduled = job.scheduled_for
        if scheduled.tzinfo is None:
            scheduled = scheduled.replace(tzinfo=UTC)
        status["publishAt"] = scheduled.astimezone(UTC).isoformat().replace("+00:00", "Z")
    return {
        "snippet": {
            "title": seo.get("title", job.topic)[:100],
            "description": seo.get("description", job.script or "")[:5000],
            "tags": seo.get("tags", []),
            "categoryId": settings.youtube_category_id,
        },
        "status": status,
    }
