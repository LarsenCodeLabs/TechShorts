from __future__ import annotations

import json
import shutil
import zipfile
from pathlib import Path

from sqlalchemy.orm import Session

from techshorts.config import Settings
from techshorts.domain import Category
from techshorts.repository import create_job
from techshorts.services.export import ExportService, sanitize_filename


def test_filename_sanitization_blocks_path_traversal_and_reserved_names() -> None:
    assert sanitize_filename("../../hello:world") == "hello_world"
    assert sanitize_filename("CON").startswith("item_")
    assert "/" not in sanitize_filename("a/b/c")
    assert "\\" not in sanitize_filename("a\\b\\c")


def test_offline_export_package_and_zip_integrity(
    session: Session,
    settings: Settings,
    monkeypatch,
) -> None:
    job = create_job(session, settings, "How CSS Grid aligns tracks", Category.WEB_DESIGN)
    source = settings.media_dir / job.id / "final.mp4"
    source.parent.mkdir(parents=True)
    source.write_bytes(b"fake-but-mocked-mp4")
    job.output_video_path = str(source)
    job.selected_hook = "CSS Grid solves a two-dimensional problem."
    job.script = "CSS Grid aligns rows and columns as one coordinated layout system."
    job.review = {"quality_gate": {"pass_gate": True}}
    job.youtube_seo = {
        "title": "How CSS Grid Aligns Rows and Columns",
        "description": "One concise CSS Grid fact.",
        "hashtags": ["#CSS", "#Shorts"],
        "tags": ["CSS Grid", "web design"],
    }
    job.tiktok_seo = {"caption": "CSS Grid in one fact", "hashtags": ["#CSS"]}
    job.sources = []
    session.commit()

    def fake_run(args: list[str], **_kwargs) -> None:
        shutil.copy2(source, Path(args[-1]))

    monkeypatch.setattr("techshorts.services.export._run", fake_run)
    monkeypatch.setattr("techshorts.services.export.validate_finished_media", lambda *_: None)

    export_dir, zip_path = ExportService(settings).export(job)

    required = {
        "video.mp4",
        "metadata.json",
        "youtube.txt",
        "tiktok.txt",
        "sources.json",
        "checksums.sha256.json",
    }
    assert {item.name for item in export_dir.iterdir()} == required
    assert json.loads((export_dir / "sources.json").read_text(encoding="utf-8")) == []
    assert "TAGS\nCSS Grid, web design" in (export_dir / "youtube.txt").read_text(encoding="utf-8")
    checksums = json.loads((export_dir / "checksums.sha256.json").read_text(encoding="utf-8"))
    assert set(checksums) == required - {"checksums.sha256.json"}
    with zipfile.ZipFile(zip_path) as archive:
        assert set(archive.namelist()) == required
        assert archive.testzip() is None
