from __future__ import annotations

from enum import StrEnum


class PublishingMode(StrEnum):
    OFFLINE = "OFFLINE"
    APPROVAL_REQUIRED = "APPROVAL_REQUIRED"
    AUTOMATIC = "AUTOMATIC"


class JobStatus(StrEnum):
    IDEA = "IDEA"
    RESEARCH = "RESEARCH"
    HOOK = "HOOK"
    SCRIPT = "SCRIPT"
    REVIEW = "REVIEW"
    READY_TO_RENDER = "READY_TO_RENDER"
    RENDERING = "RENDERING"
    COMPOSITING = "COMPOSITING"
    SEO = "SEO"
    READY = "READY"
    SCHEDULED = "SCHEDULED"
    PUBLISHING = "PUBLISHING"
    PUBLISHED = "PUBLISHED"
    EXPORTED = "EXPORTED"
    FAILED = "FAILED"
    PAUSED = "PAUSED"
    CANCELED = "CANCELED"


class Category(StrEnum):
    TECH_HISTORY = "TECH_HISTORY"
    PROGRAMMING = "PROGRAMMING"
    ARTIFICIAL_INTELLIGENCE = "ARTIFICIAL_INTELLIGENCE"
    WEB_DEVELOPMENT = "WEB_DEVELOPMENT"
    WEB_DESIGN = "WEB_DESIGN"
    TECH_FACTS = "TECH_FACTS"


class Workload(StrEnum):
    UTILITY = "UTILITY"
    CREATIVE = "CREATIVE"
    REVIEW = "REVIEW"
    VIDEO = "VIDEO"
    SPEECH = "SPEECH"
    TRANSCRIPTION = "TRANSCRIPTION"


class Platform(StrEnum):
    YOUTUBE = "YOUTUBE"
    TIKTOK = "TIKTOK"


TERMINAL_STATUSES = {
    JobStatus.PUBLISHED,
    JobStatus.EXPORTED,
    JobStatus.CANCELED,
}

PIPELINE_ORDER = [
    JobStatus.IDEA,
    JobStatus.RESEARCH,
    JobStatus.HOOK,
    JobStatus.SCRIPT,
    JobStatus.REVIEW,
    JobStatus.READY_TO_RENDER,
    JobStatus.RENDERING,
    JobStatus.COMPOSITING,
    JobStatus.SEO,
    JobStatus.READY,
    JobStatus.SCHEDULED,
    JobStatus.PUBLISHING,
    JobStatus.PUBLISHED,
]

ALLOWED_TRANSITIONS: dict[JobStatus, set[JobStatus]] = {
    JobStatus.IDEA: {JobStatus.RESEARCH, JobStatus.PAUSED, JobStatus.CANCELED},
    JobStatus.RESEARCH: {JobStatus.HOOK, JobStatus.FAILED, JobStatus.PAUSED},
    JobStatus.HOOK: {JobStatus.SCRIPT, JobStatus.FAILED, JobStatus.PAUSED},
    JobStatus.SCRIPT: {JobStatus.REVIEW, JobStatus.FAILED, JobStatus.PAUSED},
    JobStatus.REVIEW: {JobStatus.READY_TO_RENDER, JobStatus.FAILED, JobStatus.PAUSED},
    JobStatus.READY_TO_RENDER: {JobStatus.RENDERING, JobStatus.PAUSED},
    JobStatus.RENDERING: {JobStatus.COMPOSITING, JobStatus.FAILED, JobStatus.PAUSED},
    JobStatus.COMPOSITING: {JobStatus.SEO, JobStatus.FAILED, JobStatus.PAUSED},
    JobStatus.SEO: {JobStatus.READY, JobStatus.FAILED, JobStatus.PAUSED},
    JobStatus.READY: {
        JobStatus.SCHEDULED,
        JobStatus.EXPORTED,
        JobStatus.PUBLISHING,
        JobStatus.PAUSED,
    },
    JobStatus.SCHEDULED: {
        JobStatus.PUBLISHING,
        JobStatus.EXPORTED,
        JobStatus.PAUSED,
        JobStatus.CANCELED,
    },
    JobStatus.PUBLISHING: {JobStatus.PUBLISHED, JobStatus.FAILED},
    JobStatus.FAILED: {
        JobStatus.IDEA,
        JobStatus.RESEARCH,
        JobStatus.HOOK,
        JobStatus.SCRIPT,
        JobStatus.REVIEW,
        JobStatus.READY_TO_RENDER,
        JobStatus.RENDERING,
        JobStatus.COMPOSITING,
        JobStatus.SEO,
        JobStatus.READY,
        JobStatus.SCHEDULED,
        JobStatus.PAUSED,
        JobStatus.CANCELED,
    },
    JobStatus.PAUSED: set(JobStatus) - {JobStatus.PAUSED},
    JobStatus.PUBLISHED: set(),
    JobStatus.EXPORTED: set(),
    JobStatus.CANCELED: set(),
}


def can_transition(current: JobStatus, target: JobStatus) -> bool:
    return target in ALLOWED_TRANSITIONS[current]
