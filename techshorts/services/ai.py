from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, TypeVar

from openai import APIConnectionError, APIError, APITimeoutError, OpenAI, RateLimitError
from pydantic import BaseModel

from techshorts.config import Settings
from techshorts.domain import Category, Workload
from techshorts.model_router import ModelRouter
from techshorts.schemas import (
    HookGeneration,
    HookRanking,
    QualityReview,
    ScriptOutput,
    TikTokSEO,
    TopicIdeas,
    VisualPromptOutput,
    YouTubeSEO,
)
from techshorts.style import StyleBible

SchemaT = TypeVar("SchemaT", bound=BaseModel)


class AIServiceError(RuntimeError):
    def __init__(self, message: str, *, code: str = "OPENAI_ERROR", retryable: bool = True) -> None:
        super().__init__(message)
        self.code = code
        self.retryable = retryable


SYSTEM_INSTRUCTIONS = """
You are the editorial engine for TechShorts AI, a technology documentary channel.
Be precise, compact, and honest. Never invent a citation, performance metric, search volume,
API capability, date, person, company, or technical claim. Clearly distinguish sourced evidence
from inference. The narration must sound natural aloud and fit one approximately 12-second video.
Return only the requested structured output.
""".strip()


class AIService:
    def __init__(
        self,
        settings: Settings,
        router: ModelRouter,
        style_bible: StyleBible,
        client: OpenAI | None = None,
    ) -> None:
        if not settings.openai_api_key and client is None:
            raise AIServiceError(
                "OPENAI_API_KEY is not configured", code="OPENAI_NOT_CONFIGURED", retryable=False
            )
        self.settings = settings
        self.router = router
        self.style_bible = style_bible
        self.client = client or OpenAI(api_key=settings.openai_api_key, timeout=90, max_retries=0)

    def _parse(
        self,
        workload: Workload,
        prompt: str,
        schema: type[SchemaT],
        *,
        job_id: str,
        instructions: str = SYSTEM_INSTRUCTIONS,
    ) -> SchemaT:
        route = self.router.route(workload)
        kwargs: dict[str, Any] = {
            "model": route.model,
            "instructions": instructions,
            "input": prompt,
            "text_format": schema,
            "safety_identifier": f"techshorts-{job_id}",
        }
        if route.reasoning_effort:
            kwargs["reasoning"] = {"effort": route.reasoning_effort}
        try:
            response = self.client.responses.parse(**kwargs)
        except RateLimitError as exc:
            raise AIServiceError("OpenAI rate limit reached", code="OPENAI_RATE_LIMIT") from exc
        except APITimeoutError as exc:
            raise AIServiceError("OpenAI request timed out", code="OPENAI_TIMEOUT") from exc
        except APIConnectionError as exc:
            raise AIServiceError("OpenAI connection failed", code="OPENAI_CONNECTION") from exc
        except APIError as exc:
            retryable = getattr(exc, "status_code", 500) >= 500
            raise AIServiceError(str(exc), code="OPENAI_API_ERROR", retryable=retryable) from exc
        parsed = response.output_parsed
        if parsed is None:
            raise AIServiceError(
                "OpenAI returned no parseable structured output",
                code="OPENAI_INVALID_OUTPUT",
                retryable=True,
            )
        return parsed

    def generate_topics(
        self,
        *,
        count: int,
        categories: list[Category],
        recent_topics: list[str],
        job_id: str,
    ) -> TopicIdeas:
        return self._parse(
            Workload.CREATIVE,
            (
                f"Generate {count} distinct, accurate topic ideas across these categories: "
                f"{', '.join(item.value for item in categories)}. Recent topics to avoid unless a "
                f"clearly labeled follow-up is justified: {recent_topics[-80:]}. Prefer one surprising, "
                "specific fact or mechanism that can be explained visually in 12 seconds."
            ),
            TopicIdeas,
            job_id=job_id,
        )

    def research(
        self, *, topic: str, category: Category, job_id: str
    ) -> tuple[str, list[dict[str, Any]]]:
        route = self.router.route(Workload.REVIEW)
        kwargs: dict[str, Any] = {
            "model": route.model,
            "instructions": (
                "Research the topic using web search. Write a compact factual brief for another model. "
                "Use only claims supported by retrieved sources and explicitly flag uncertainty. Do not "
                "invent URLs or citations."
            ),
            "input": f"Topic: {topic}\nCategory: {category.value}",
            "tools": [{"type": "web_search"}],
            "safety_identifier": f"techshorts-{job_id}",
        }
        if route.reasoning_effort:
            kwargs["reasoning"] = {"effort": route.reasoning_effort}
        try:
            response = self.client.responses.create(**kwargs)
        except (APIConnectionError, APITimeoutError, RateLimitError, APIError) as exc:
            raise AIServiceError(f"Research request failed: {exc}", code="RESEARCH_FAILED") from exc
        payload = response.model_dump(mode="json")
        sources = self._extract_url_citations(payload)
        if category == Category.TECH_HISTORY and not sources:
            raise AIServiceError(
                "Tech-history research returned no retrievable source citations",
                code="RESEARCH_UNSOURCED",
                retryable=True,
            )
        return response.output_text.strip(), sources

    @staticmethod
    def _extract_url_citations(payload: Any) -> list[dict[str, Any]]:
        found: dict[str, dict[str, Any]] = {}

        def walk(value: Any) -> None:
            if isinstance(value, dict):
                if value.get("type") == "url_citation" and isinstance(value.get("url"), str):
                    url = value["url"]
                    if url.startswith(("https://", "http://")):
                        found[url] = {
                            "url": url,
                            "title": str(value.get("title", ""))[:500],
                            "source_type": "retrieved_url_citation",
                            "verified_at": datetime.now(UTC).isoformat(),
                        }
                for child in value.values():
                    walk(child)
            elif isinstance(value, list):
                for child in value:
                    walk(child)

        walk(payload)
        return list(found.values())

    def generate_hooks(
        self, *, topic: str, category: Category, research: str, job_id: str
    ) -> HookGeneration:
        return self._parse(
            Workload.CREATIVE,
            (
                "Generate 8 hook candidates. Each must be immediately clear, curiosity-rich, accurate, "
                "non-clickbait, and speakable in under 2 seconds. Do not write the full script.\n"
                f"Topic: {topic}\nCategory: {category.value}\nResearch brief: {research}"
            ),
            HookGeneration,
            job_id=job_id,
        )

    def rank_hooks(
        self,
        *,
        topic: str,
        research: str,
        candidates: list[str],
        job_id: str,
    ) -> HookRanking:
        numbered = "\n".join(f"{index}: {text}" for index, text in enumerate(candidates))
        return self._parse(
            Workload.REVIEW,
            (
                "Score every hook from 0-10 for clarity, curiosity, novelty, accuracy, information "
                "density, and short-form fit. These are model judgments, not measured performance. "
                "Select exactly one winner and penalize misleading framing.\n"
                f"Topic: {topic}\nResearch: {research}\nCandidates:\n{numbered}"
            ),
            HookRanking,
            job_id=job_id,
        )

    def write_script(
        self,
        *,
        topic: str,
        category: Category,
        hook: str,
        research: str,
        job_id: str,
    ) -> ScriptOutput:
        return self._parse(
            Workload.CREATIVE,
            (
                "Write one narration script around the selected hook. Target 28-34 spoken words and "
                "approximately 12 seconds: hook, context, core fact, payoff. No CTA, throat-clearing, "
                "citation recital, or unsupported claim. The first words must be the selected hook or "
                "a grammatically seamless version of it.\n"
                f"Topic: {topic}\nCategory: {category.value}\nSelected hook: {hook}\n"
                f"Research brief: {research}"
            ),
            ScriptOutput,
            job_id=job_id,
        )

    def review_content(
        self,
        *,
        topic: str,
        category: Category,
        hook: str,
        script: str,
        research: str,
        sources: list[dict[str, Any]],
        job_id: str,
    ) -> QualityReview:
        return self._parse(
            Workload.REVIEW,
            (
                "Act as the paid-render gate. Fail the gate for unsupported or misleading claims, "
                "contradictions, weak clarity, timing outside roughly 12 seconds, or a concept that "
                "cannot be depicted under the visual constraints. Treat retrieved URLs as source "
                "records, not automatic proof; treat all scores as model judgments.\n"
                f"Topic: {topic}\nCategory: {category.value}\nHook: {hook}\nScript: {script}\n"
                f"Research: {research}\nRetrieved source records: {sources}"
            ),
            QualityReview,
            job_id=job_id,
        )

    def build_visual_prompt(
        self, *, topic: str, category: Category, script: str, job_id: str
    ) -> VisualPromptOutput:
        return self._parse(
            Workload.CREATIVE,
            (
                "Create a production-ready video-generation prompt that faithfully applies the Style "
                "Bible below. Describe exact subject, lighting, 12-second mechanical choreography, "
                "stable 5% push-in, safe zones, and final two-second resolve hold. Use a single unbroken "
                "shot and prohibit legible text.\n\n"
                f"TOPIC: {topic}\nSCRIPT: {script}\n\n{self.style_bible.prompt_context(category)}"
            ),
            VisualPromptOutput,
            job_id=job_id,
        )

    def youtube_seo(
        self, *, topic: str, category: Category, hook: str, script: str, research: str, job_id: str
    ) -> YouTubeSEO:
        return self._parse(
            Workload.CREATIVE,
            (
                "Generate YouTube Shorts metadata only. Title <=100 characters. Keep hashtags separate "
                "from keyword tags and the total encoded tag budget <=500 characters. Use relevant "
                "entities; never claim measured search volume. Include #Shorts only when natural.\n"
                f"Topic: {topic}\nCategory: {category.value}\nHook: {hook}\nScript: {script}\n"
                f"Verified context: {research}"
            ),
            YouTubeSEO,
            job_id=job_id,
        )

    def tiktok_seo(
        self, *, topic: str, category: Category, hook: str, script: str, research: str, job_id: str
    ) -> TikTokSEO:
        return self._parse(
            Workload.CREATIVE,
            (
                "Generate TikTok metadata only. Write a concise, search-friendly caption with relevant "
                "entities and a small set of meaningful hashtags. No #fyp stuffing, fake metrics, or "
                "claims beyond the provided context. The operator must be able to edit it before post.\n"
                f"Topic: {topic}\nCategory: {category.value}\nHook: {hook}\nScript: {script}\n"
                f"Verified context: {research}"
            ),
            TikTokSEO,
            job_id=job_id,
        )
