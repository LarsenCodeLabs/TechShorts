from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


class PublishingError(RuntimeError):
    def __init__(self, message: str, *, code: str, retryable: bool = False) -> None:
        super().__init__(message)
        self.code = code
        self.retryable = retryable


class OfflinePublishingBlocked(PublishingError):
    def __init__(self) -> None:
        super().__init__(
            "Publishing is technically disabled while OFFLINE mode is active",
            code="OFFLINE_PUBLISHING_BLOCKED",
            retryable=False,
        )


@dataclass(frozen=True)
class PublishResult:
    status: str
    external_id: str | None = None
    response: dict[str, Any] = field(default_factory=dict)
