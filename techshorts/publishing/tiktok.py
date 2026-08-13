from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
from sqlalchemy.orm import Session

from techshorts.config import Settings
from techshorts.crypto import CredentialEncryptionError, SecretBox
from techshorts.domain import Platform
from techshorts.models import Job, OAuthCredential
from techshorts.publishing.base import PublishingError, PublishResult

BASE_URL = "https://open.tiktokapis.com"


class TikTokPublisher:
    def __init__(
        self, settings: Settings, session: Session, client: httpx.Client | None = None
    ) -> None:
        self.settings = settings
        self.session = session
        self.client = client or httpx.Client(timeout=httpx.Timeout(60, connect=20))
        self._owns_client = client is None

    def close(self) -> None:
        if self._owns_client:
            self.client.close()

    def _record(self) -> tuple[OAuthCredential, dict[str, Any]]:
        record = (
            self.session.query(OAuthCredential)
            .filter_by(platform=Platform.TIKTOK.value)
            .one_or_none()
        )
        if record is None:
            raise PublishingError("TikTok is not connected", code="TIKTOK_NOT_CONNECTED")
        try:
            payload = SecretBox(self.settings.app_encryption_key).decrypt_json(
                record.encrypted_payload
            )
        except CredentialEncryptionError as exc:
            raise PublishingError(
                "TikTok credential is unreadable", code="TIKTOK_CREDENTIAL_INVALID"
            ) from exc
        return record, payload

    def _access_token(self) -> str:
        record, payload = self._record()
        now = datetime.now(UTC)
        expires_at = record.expires_at
        if expires_at and expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=UTC)
        if expires_at and expires_at <= now + timedelta(minutes=5):
            response = self.client.post(
                f"{BASE_URL}/v2/oauth/token/",
                data={
                    "client_key": self.settings.tiktok_client_key,
                    "client_secret": self.settings.tiktok_client_secret,
                    "grant_type": "refresh_token",
                    "refresh_token": payload.get("refresh_token", ""),
                },
            )
            if response.status_code >= 400:
                raise PublishingError(
                    "TikTok OAuth refresh failed", code="TIKTOK_REFRESH_FAILED", retryable=True
                )
            refreshed = response.json()
            if "access_token" not in refreshed or "refresh_token" not in refreshed:
                raise PublishingError(
                    "TikTok refresh response is incomplete", code="TIKTOK_REFRESH_INVALID"
                )
            record.encrypted_payload = SecretBox(self.settings.app_encryption_key).encrypt_json(
                refreshed
            )
            record.expires_at = now + timedelta(seconds=int(refreshed.get("expires_in", 0)))
            self.session.commit()
            payload = refreshed
        token = payload.get("access_token")
        if not isinstance(token, str) or not token:
            raise PublishingError(
                "TikTok access token is missing", code="TIKTOK_CREDENTIAL_INVALID"
            )
        return token

    @staticmethod
    def _error(response: httpx.Response, operation: str) -> PublishingError:
        retryable = response.status_code in {408, 429, 500, 502, 503, 504}
        try:
            payload = response.json()
            error = payload.get("error", {})
            code = str(error.get("code") or f"HTTP_{response.status_code}")
            message = str(error.get("message") or operation)
        except ValueError:
            code = f"HTTP_{response.status_code}"
            message = operation
        return PublishingError(
            f"TikTok {operation} failed: {message}",
            code=f"TIKTOK_{code.upper()}",
            retryable=retryable,
        )

    def creator_info(self) -> dict[str, Any]:
        response = self.client.post(
            f"{BASE_URL}/v2/post/publish/creator_info/query/",
            headers={"Authorization": f"Bearer {self._access_token()}"},
        )
        if response.status_code >= 400:
            raise self._error(response, "creator-info query")
        payload = response.json()
        if payload.get("error", {}).get("code") not in {None, "ok"}:
            raise self._error(response, "creator-info query")
        return payload.get("data", {})

    def dispatch(self, job: Job) -> PublishResult:
        if not self.settings.tiktok_auto_publish_acknowledged:
            raise PublishingError(
                "TikTok automatic publishing requires explicit operator acknowledgement",
                code="TIKTOK_AUTO_NOT_ACKNOWLEDGED",
            )
        if not job.output_video_path:
            raise PublishingError("Finished video is missing", code="TIKTOK_VIDEO_MISSING")
        video_path = Path(job.output_video_path)
        if not video_path.is_file():
            raise PublishingError("Finished video is missing", code="TIKTOK_VIDEO_MISSING")
        creator = self.creator_info()
        privacy_options = creator.get("privacy_level_options", [])
        size = video_path.stat().st_size
        body = build_tiktok_init_body(job, self.settings, size, privacy_options)
        response = self.client.post(
            f"{BASE_URL}/v2/post/publish/video/init/",
            headers={
                "Authorization": f"Bearer {self._access_token()}",
                "Content-Type": "application/json; charset=UTF-8",
            },
            json=body,
        )
        if response.status_code >= 400:
            raise self._error(response, "post initialization")
        payload = response.json()
        data = payload.get("data", {})
        upload_url = data.get("upload_url")
        publish_id = data.get("publish_id")
        if not isinstance(upload_url, str) or not isinstance(publish_id, str):
            raise PublishingError(
                "TikTok returned an incomplete initialization response",
                code="TIKTOK_INVALID_RESPONSE",
                retryable=True,
            )
        with video_path.open("rb") as video_file:
            upload = self.client.put(
                upload_url,
                headers={
                    "Content-Type": "video/mp4",
                    "Content-Length": str(size),
                    "Content-Range": f"bytes 0-{size - 1}/{size}",
                },
                content=video_file,
            )
        if upload.status_code not in {200, 201, 204}:
            raise self._error(upload, "media upload")
        return PublishResult(
            status="PROCESSING", external_id=publish_id, response={"publish_id": publish_id}
        )

    def status(self, publish_id: str) -> PublishResult:
        response = self.client.post(
            f"{BASE_URL}/v2/post/publish/status/fetch/",
            headers={
                "Authorization": f"Bearer {self._access_token()}",
                "Content-Type": "application/json; charset=UTF-8",
            },
            json={"publish_id": publish_id},
        )
        if response.status_code >= 400:
            raise self._error(response, "status query")
        payload = response.json()
        data = payload.get("data", {})
        status = str(data.get("status", "PROCESSING_UPLOAD"))
        if status == "FAILED":
            raise PublishingError(
                f"TikTok processing failed: {data.get('fail_reason', 'unknown')}",
                code="TIKTOK_PROCESSING_FAILED",
            )
        mapped = "COMPLETE" if status == "PUBLISH_COMPLETE" else "PROCESSING"
        return PublishResult(status=mapped, external_id=publish_id, response={"status": status})


def build_tiktok_init_body(
    job: Job,
    settings: Settings,
    size: int,
    privacy_options: list[str],
) -> dict[str, Any]:
    if settings.tiktok_privacy_level not in privacy_options:
        raise PublishingError(
            "Configured TikTok privacy level is not allowed for this creator",
            code="TIKTOK_PRIVACY_MISMATCH",
        )
    seo = job.tiktok_seo or {}
    caption = " ".join([seo.get("caption", ""), *seo.get("hashtags", [])]).strip()
    if len(caption.encode("utf-16-le")) // 2 > 2200:
        raise PublishingError(
            "TikTok caption exceeds 2200 UTF-16 units",
            code="TIKTOK_CAPTION_TOO_LONG",
        )
    return {
        "post_info": {
            "title": caption,
            "privacy_level": settings.tiktok_privacy_level,
            "disable_duet": False,
            "disable_comment": False,
            "disable_stitch": False,
            "video_cover_timestamp_ms": 1000,
            "is_aigc": True,
        },
        "source_info": {
            "source": "FILE_UPLOAD",
            "video_size": size,
            "chunk_size": size,
            "total_chunk_count": 1,
        },
    }
