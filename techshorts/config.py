from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from techshorts.domain import PublishingMode


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", ".env.local"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_env: str = "development"
    app_url: str = "http://localhost:8000"
    app_timezone: str = "America/Phoenix"
    app_encryption_key: str = ""
    dashboard_username: str = ""
    dashboard_password: str = ""

    database_url: str = "sqlite:///./data/techshorts.db"
    data_dir: Path = Path("./data")
    media_dir: Path = Path("./media")
    export_dir: Path = Path("./exports")
    publishing_mode: PublishingMode = PublishingMode.OFFLINE
    worker_poll_seconds: float = Field(default=5.0, ge=0.2, le=300)
    worker_lease_seconds: int = Field(default=300, ge=30, le=3600)
    max_job_retries: int = Field(default=3, ge=0, le=10)

    openai_api_key: str = ""
    openai_utility_model: str = "gpt-5.6-luna"
    openai_creative_model: str = "gpt-5.6-terra"
    openai_review_model: str = "gpt-5.6-sol"
    openai_tts_model: str = "tts-1"
    openai_tts_voice: str = "onyx"
    openai_transcription_model: str = "whisper-1"
    openai_reasoning_utility: str = "none"
    openai_reasoning_creative: str = "low"
    openai_reasoning_review: str = "high"

    ffmpeg_binary: str = "ffmpeg"
    ffprobe_binary: str = "ffprobe"
    node_binary: str = "node"
    render_engine: str = "remotion"
    remotion_render_script: Path = Path("./video/render.mjs")
    remotion_public_dir: Path = Path("./video/public")
    video_width: int = 1080
    video_height: int = 1920
    video_duration_seconds: int = Field(default=12, ge=10, le=20)
    video_duration_tolerance_seconds: float = Field(default=0.35, ge=0.05, le=2)
    narration_end_padding_seconds: float = Field(default=0.25, ge=0.1, le=1.0)
    style_bible_path: Path = Path("./STYLE BIBLE.txt")
    style_frame_path: Path = Path("./Style Frame.png")
    grid_plate_path: Path = Path("./Grid Plate.png")

    scheduler_default_posts_per_day: int = Field(default=2, ge=1, le=12)
    scheduler_default_windows: str = "09:30,17:30"

    youtube_client_id: str = ""
    youtube_client_secret: str = ""
    youtube_redirect_uri: str = "http://localhost:8000/oauth/youtube/callback"
    youtube_category_id: str = "28"
    youtube_privacy_status: str = "private"

    tiktok_client_key: str = ""
    tiktok_client_secret: str = ""
    tiktok_redirect_uri: str = "https://your-domain.example/oauth/tiktok/callback"
    tiktok_privacy_level: str = "SELF_ONLY"
    tiktok_auto_publish_acknowledged: bool = False

    @field_validator(
        "data_dir",
        "media_dir",
        "export_dir",
        "style_bible_path",
        "style_frame_path",
        "grid_plate_path",
        "remotion_render_script",
        "remotion_public_dir",
        mode="after",
    )
    @classmethod
    def resolve_path(cls, value: Path) -> Path:
        return value.expanduser().resolve()

    @model_validator(mode="after")
    def production_guards(self) -> Settings:
        if self.video_width * 16 != self.video_height * 9:
            raise ValueError("VIDEO_WIDTH and VIDEO_HEIGHT must form a 9:16 frame")
        if self.app_env.lower() == "production":
            if not self.dashboard_username or not self.dashboard_password:
                raise ValueError("Dashboard authentication is required in production")
            if not self.app_encryption_key:
                raise ValueError("APP_ENCRYPTION_KEY is required in production")
        return self

    @property
    def timezone(self) -> ZoneInfo:
        return ZoneInfo(self.app_timezone)

    @property
    def schedule_windows(self) -> list[str]:
        return [
            value.strip() for value in self.scheduler_default_windows.split(",") if value.strip()
        ]

    def ensure_directories(self) -> None:
        for directory in (self.data_dir, self.media_dir, self.export_dir, self.remotion_public_dir):
            directory.mkdir(parents=True, exist_ok=True)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
