from __future__ import annotations

import pytest
from pydantic import ValidationError

from techshorts.schemas import HookGeneration, HookRanking, HookScore, YouTubeSEO


def test_hook_generation_requires_six_unique_candidates() -> None:
    with pytest.raises(ValidationError):
        HookGeneration(candidates=["Same hook"] * 8)


def test_hook_selection_parses_model_judgments() -> None:
    judgments = [
        HookScore(
            index=index,
            clarity=8,
            curiosity=7,
            novelty=6,
            accuracy=9,
            density=8,
            short_form_fit=9,
            rationale="Clear and accurate model judgment.",
        )
        for index in range(6)
    ]
    ranking = HookRanking(
        judgments=judgments,
        selected_index=3,
        selection_reason="Best balance of clarity and curiosity.",
    )

    assert ranking.selected_index == 3
    assert ranking.judgments[3].accuracy == 9


def test_youtube_tag_budget_is_enforced() -> None:
    with pytest.raises(ValidationError, match="500-character"):
        YouTubeSEO(
            title="A valid YouTube Shorts title",
            description="A sufficiently descriptive YouTube description.",
            hashtags=["#Tech"],
            tags=["very long keyword phrase " * 25, "another oversized keyword " * 25],
        )
