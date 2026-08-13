from __future__ import annotations

from dataclasses import asdict, dataclass

from techshorts.config import Settings
from techshorts.domain import Workload


@dataclass(frozen=True)
class ModelRoute:
    workload: Workload
    model: str
    reasoning_effort: str | None = None


class ModelRouter:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def route(self, workload: Workload) -> ModelRoute:
        routes = {
            Workload.UTILITY: ModelRoute(
                Workload.UTILITY,
                self.settings.openai_utility_model,
                self.settings.openai_reasoning_utility,
            ),
            Workload.CREATIVE: ModelRoute(
                Workload.CREATIVE,
                self.settings.openai_creative_model,
                self.settings.openai_reasoning_creative,
            ),
            Workload.REVIEW: ModelRoute(
                Workload.REVIEW,
                self.settings.openai_review_model,
                self.settings.openai_reasoning_review,
            ),
            Workload.VIDEO: ModelRoute(Workload.VIDEO, f"{self.settings.render_engine}/v4"),
            Workload.SPEECH: ModelRoute(Workload.SPEECH, self.settings.openai_tts_model),
            Workload.TRANSCRIPTION: ModelRoute(
                Workload.TRANSCRIPTION, self.settings.openai_transcription_model
            ),
        }
        return routes[workload]

    def public_map(self) -> list[dict[str, str | None]]:
        return [asdict(self.route(workload)) for workload in Workload]
