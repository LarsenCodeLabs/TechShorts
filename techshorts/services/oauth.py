from __future__ import annotations

import json
import secrets
from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode

import httpx
from google_auth_oauthlib.flow import Flow
from sqlalchemy.orm import Session

from techshorts.config import Settings
from techshorts.crypto import SecretBox
from techshorts.domain import Platform
from techshorts.models import OAuthCredential, OAuthState


class OAuthError(RuntimeError):
    pass


YOUTUBE_SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]
TIKTOK_SCOPES = ["user.info.basic", "video.publish"]


class OAuthService:
    def __init__(self, settings: Settings, session: Session) -> None:
        self.settings = settings
        self.session = session
        self.secret_box = SecretBox(settings.app_encryption_key)

    def _create_state(self, platform: Platform, *, code_verifier: str | None = None) -> str:
        state = secrets.token_urlsafe(48)
        self.session.add(
            OAuthState(
                state=state,
                platform=platform.value,
                code_verifier=code_verifier,
                expires_at=datetime.now(UTC) + timedelta(minutes=10),
            )
        )
        self.session.commit()
        return state

    def _consume_state(self, state: str, platform: Platform) -> OAuthState:
        record = self.session.get(OAuthState, state)
        now = datetime.now(UTC)
        expires = (
            record.expires_at.replace(tzinfo=UTC)
            if record and record.expires_at.tzinfo is None
            else (record.expires_at if record else now)
        )
        if (
            record is None
            or not secrets.compare_digest(record.platform, platform.value)
            or record.used_at is not None
            or expires <= now
        ):
            raise OAuthError("OAuth state is invalid, expired, or already used")
        record.used_at = now
        self.session.commit()
        return record

    def youtube_authorization_url(self) -> str:
        if not self.settings.youtube_client_id or not self.settings.youtube_client_secret:
            raise OAuthError("YouTube OAuth client is not configured")
        verifier = secrets.token_urlsafe(64)
        state = self._create_state(Platform.YOUTUBE, code_verifier=verifier)
        flow = Flow.from_client_config(
            self._youtube_client_config(),
            scopes=YOUTUBE_SCOPES,
            state=state,
            code_verifier=verifier,
        )
        flow.redirect_uri = self.settings.youtube_redirect_uri
        authorization_url, _ = flow.authorization_url(
            access_type="offline",
            include_granted_scopes="true",
            prompt="consent",
        )
        return authorization_url

    def youtube_callback(self, *, state: str, code: str) -> None:
        record = self._consume_state(state, Platform.YOUTUBE)
        flow = Flow.from_client_config(
            self._youtube_client_config(),
            scopes=YOUTUBE_SCOPES,
            state=state,
            code_verifier=record.code_verifier,
        )
        flow.redirect_uri = self.settings.youtube_redirect_uri
        flow.fetch_token(code=code)
        payload = json.loads(flow.credentials.to_json())
        self._store_credential(
            Platform.YOUTUBE, payload, scopes=list(flow.credentials.scopes or [])
        )

    def tiktok_authorization_url(self) -> str:
        if not self.settings.tiktok_client_key or not self.settings.tiktok_client_secret:
            raise OAuthError("TikTok OAuth client is not configured")
        state = self._create_state(Platform.TIKTOK)
        query = urlencode(
            {
                "client_key": self.settings.tiktok_client_key,
                "scope": ",".join(TIKTOK_SCOPES),
                "response_type": "code",
                "redirect_uri": self.settings.tiktok_redirect_uri,
                "state": state,
            }
        )
        return f"https://www.tiktok.com/v2/auth/authorize/?{query}"

    def tiktok_callback(self, *, state: str, code: str) -> None:
        self._consume_state(state, Platform.TIKTOK)
        with httpx.Client(timeout=30) as client:
            response = client.post(
                "https://open.tiktokapis.com/v2/oauth/token/",
                data={
                    "client_key": self.settings.tiktok_client_key,
                    "client_secret": self.settings.tiktok_client_secret,
                    "code": code,
                    "grant_type": "authorization_code",
                    "redirect_uri": self.settings.tiktok_redirect_uri,
                },
            )
        if response.status_code >= 400:
            raise OAuthError(f"TikTok token exchange failed ({response.status_code})")
        payload = response.json()
        if "access_token" not in payload or "refresh_token" not in payload:
            raise OAuthError("TikTok token exchange returned an incomplete response")
        expires = datetime.now(UTC) + timedelta(seconds=int(payload.get("expires_in", 0)))
        self._store_credential(
            Platform.TIKTOK,
            payload,
            account_label=payload.get("open_id"),
            expires_at=expires,
            scopes=str(payload.get("scope", "")).split(","),
        )

    def _youtube_client_config(self) -> dict[str, object]:
        return {
            "web": {
                "client_id": self.settings.youtube_client_id,
                "client_secret": self.settings.youtube_client_secret,
                "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                "token_uri": "https://oauth2.googleapis.com/token",
                "redirect_uris": [self.settings.youtube_redirect_uri],
            }
        }

    def _store_credential(
        self,
        platform: Platform,
        payload: dict[str, object],
        *,
        account_label: str | None = None,
        expires_at: datetime | None = None,
        scopes: list[str] | None = None,
    ) -> None:
        encrypted = self.secret_box.encrypt_json(payload)
        record = (
            self.session.query(OAuthCredential).filter_by(platform=platform.value).one_or_none()
        )
        if record is None:
            record = OAuthCredential(platform=platform.value, encrypted_payload=encrypted)
            self.session.add(record)
        else:
            record.encrypted_payload = encrypted
        record.account_label = account_label
        record.expires_at = expires_at
        record.scopes = scopes or []
        self.session.commit()
