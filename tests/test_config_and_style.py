from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from techshorts.config import Settings
from techshorts.domain import Category, Workload
from techshorts.model_router import ModelRouter
from techshorts.style import StyleBible, StyleBibleError


def test_model_router_uses_central_configuration(settings: Settings) -> None:
    router = ModelRouter(settings)

    assert router.route(Workload.UTILITY).model == settings.openai_utility_model
    assert router.route(Workload.CREATIVE).model == settings.openai_creative_model
    assert router.route(Workload.REVIEW).model == settings.openai_review_model
    assert router.route(Workload.VIDEO).model == "remotion/v4"
    assert router.route(Workload.SPEECH).model == settings.openai_tts_model
    assert router.route(Workload.TRANSCRIPTION).model == settings.openai_transcription_model


def test_configuration_rejects_non_vertical_dimensions(test_runtime_dir: Path) -> None:
    with pytest.raises(ValidationError, match="9:16"):
        Settings(
            _env_file=None,
            video_width=1080,
            video_height=1080,
            data_dir=test_runtime_dir,
        )


def test_style_bible_loads_and_contributes_category_rules(settings: Settings) -> None:
    style = StyleBible.load(settings.style_bible_path)

    prompt = style.prompt_context(Category.ARTIFICIAL_INTELLIGENCE)
    assert "High-dimensional vectors" in prompt
    assert "10.0-12.0" in prompt
    assert len(style.sha256) == 64


def test_style_bible_rejects_incomplete_document(test_runtime_dir: Path) -> None:
    incomplete = test_runtime_dir / "style.txt"
    incomplete.write_text("The Navy Void", encoding="utf-8")

    with pytest.raises(StyleBibleError, match="missing required sections"):
        StyleBible.load(incomplete)
