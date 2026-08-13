from __future__ import annotations

from datetime import date, datetime
from typing import Annotated

from pydantic import BaseModel, Field, HttpUrl, field_validator, model_validator

from techshorts.domain import Category, PublishingMode

ShortText = Annotated[str, Field(min_length=2, max_length=240)]


class JobCreate(BaseModel):
    topic: ShortText
    category: Category = Category.TECH_FACTS
    scheduled_for: datetime | None = None


class ModeUpdate(BaseModel):
    mode: PublishingMode


class JobEdit(BaseModel):
    selected_hook: str | None = Field(default=None, min_length=2, max_length=500)
    script: str | None = Field(default=None, min_length=20, max_length=1000)
    youtube_title: str | None = Field(default=None, min_length=5, max_length=100)
    youtube_description: str | None = Field(default=None, min_length=5, max_length=5000)
    tiktok_caption: str | None = Field(default=None, min_length=5, max_length=1800)


class CalendarCreate(BaseModel):
    start_date: date
    days: int = Field(default=7, ge=1, le=90)
    posts_per_day: int = Field(default=2, ge=1, le=12)
    posting_windows: list[str] = Field(default_factory=lambda: ["09:30", "17:30"])
    categories: list[Category] = Field(default_factory=lambda: list(Category))
    topics: list[str] = Field(default_factory=list, max_length=250)
    idempotency_key: str | None = Field(default=None, min_length=8, max_length=100)

    @field_validator("posting_windows")
    @classmethod
    def valid_windows(cls, value: list[str]) -> list[str]:
        if not value:
            raise ValueError("At least one posting window is required")
        for window in value:
            try:
                hour, minute = (int(part) for part in window.split(":"))
            except (ValueError, TypeError) as exc:
                raise ValueError("Posting windows must use HH:MM") from exc
            if not (0 <= hour <= 23 and 0 <= minute <= 59):
                raise ValueError("Posting windows must use a valid 24-hour time")
        return value

    @model_validator(mode="after")
    def enough_windows(self) -> CalendarCreate:
        if len(self.posting_windows) < self.posts_per_day:
            raise ValueError("Provide at least one posting window for each daily post")
        return self


class TopicIdea(BaseModel):
    topic: str = Field(min_length=5, max_length=160)
    category: Category
    novelty_reason: str = Field(min_length=5, max_length=300)


class TopicIdeas(BaseModel):
    ideas: list[TopicIdea] = Field(min_length=1, max_length=24)


class HookGeneration(BaseModel):
    candidates: list[str] = Field(min_length=6, max_length=10)

    @field_validator("candidates")
    @classmethod
    def unique_hooks(cls, value: list[str]) -> list[str]:
        cleaned = [item.strip() for item in value if item.strip()]
        if len({item.casefold() for item in cleaned}) < 6:
            raise ValueError("At least six unique hook candidates are required")
        return cleaned


class HookScore(BaseModel):
    index: int = Field(ge=0, le=9)
    clarity: float = Field(ge=0, le=10)
    curiosity: float = Field(ge=0, le=10)
    novelty: float = Field(ge=0, le=10)
    accuracy: float = Field(ge=0, le=10)
    density: float = Field(ge=0, le=10)
    short_form_fit: float = Field(ge=0, le=10)
    rationale: str = Field(min_length=3, max_length=500)


class HookRanking(BaseModel):
    judgments: list[HookScore] = Field(min_length=6, max_length=10)
    selected_index: int = Field(ge=0, le=9)
    selection_reason: str = Field(min_length=5, max_length=600)


class ScriptBeat(BaseModel):
    start_seconds: float = Field(ge=0, le=12)
    end_seconds: float = Field(gt=0, le=12)
    purpose: str
    narration: str


class ScriptOutput(BaseModel):
    script: str = Field(min_length=35, max_length=700)
    beats: list[ScriptBeat] = Field(min_length=3, max_length=5)
    estimated_spoken_seconds: float = Field(ge=9.5, le=12.5)


class QualityReview(BaseModel):
    pass_gate: bool
    factual_plausibility: float = Field(ge=0, le=1)
    clarity: float = Field(ge=0, le=1)
    hook_quality: float = Field(ge=0, le=1)
    duration_fit: float = Field(ge=0, le=1)
    visual_feasible: bool
    unsupported_claims: list[str] = Field(default_factory=list)
    contradictions: list[str] = Field(default_factory=list)
    required_corrections: list[str] = Field(default_factory=list)
    evidence_assessment: str = Field(max_length=1000)
    rationale: str = Field(max_length=1200)


class VisualPromptOutput(BaseModel):
    prompt: str = Field(min_length=200, max_length=6000)


class YouTubeSEO(BaseModel):
    title: str = Field(min_length=10, max_length=100)
    description: str = Field(min_length=20, max_length=5000)
    hashtags: list[str] = Field(min_length=1, max_length=15)
    tags: list[str] = Field(min_length=1, max_length=30)
    entities: list[str] = Field(default_factory=list, max_length=20)

    @field_validator("tags")
    @classmethod
    def tags_fit_api(cls, value: list[str]) -> list[str]:
        cleaned = list(dict.fromkeys(tag.strip() for tag in value if tag.strip()))
        budget = sum(len(tag) + (2 if " " in tag else 0) for tag in cleaned) + max(
            0, len(cleaned) - 1
        )
        if budget > 500:
            raise ValueError("YouTube tags exceed the API's 500-character encoded budget")
        return cleaned


class TikTokSEO(BaseModel):
    caption: str = Field(min_length=10, max_length=1800)
    hashtags: list[str] = Field(min_length=1, max_length=12)
    entities: list[str] = Field(default_factory=list, max_length=20)


class SourceRecord(BaseModel):
    url: HttpUrl
    title: str = ""
    source_type: str = "retrieved_url_citation"
    verified_at: datetime
