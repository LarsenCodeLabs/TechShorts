from __future__ import annotations

import hashlib
import json
import re
import shutil
import zipfile
from datetime import UTC, datetime
from pathlib import Path

from techshorts.config import Settings
from techshorts.models import Job
from techshorts.services.media import MediaError, _run, validate_finished_media

WINDOWS_RESERVED = {
    "CON",
    "PRN",
    "AUX",
    "NUL",
    *(f"COM{index}" for index in range(1, 10)),
    *(f"LPT{index}" for index in range(1, 10)),
}


def sanitize_filename(value: str, *, max_length: int = 80) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", value.strip())
    cleaned = re.sub(r"_+", "_", cleaned).strip("._ ")
    cleaned = cleaned[:max_length].rstrip(". ")
    if not cleaned or cleaned.upper() in WINDOWS_RESERVED:
        cleaned = f"item_{cleaned or 'untitled'}"
    return cleaned


def _write_json(path: Path, payload: object) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


class ExportService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def export(self, job: Job) -> tuple[Path, Path]:
        if not job.output_video_path:
            raise MediaError("Finished video is missing", code="EXPORT_VIDEO_MISSING")
        source_video = Path(job.output_video_path).resolve()
        if self.settings.media_dir.resolve() not in source_video.parents:
            raise MediaError("Export source escaped MEDIA_DIR", code="UNSAFE_EXPORT_PATH")
        validate_finished_media(source_video, self.settings)
        stamp = datetime.now(self.settings.timezone)
        slug = sanitize_filename(job.topic.casefold())
        sequence = job.created_at.strftime("%H%M%S")
        export_dir = (
            self.settings.export_dir / stamp.strftime("%Y-%m-%d") / f"{sequence}_{slug}"
        ).resolve()
        if self.settings.export_dir.resolve() not in export_dir.parents:
            raise MediaError("Export destination escaped EXPORT_DIR", code="UNSAFE_EXPORT_PATH")
        export_dir.mkdir(parents=True, exist_ok=True)

        video_out = export_dir / "video.mp4"
        youtube = job.youtube_seo or {}
        tiktok = job.tiktok_seo or {}
        keywords = ",".join(youtube.get("tags", []))
        _run(
            [
                self.settings.ffmpeg_binary,
                "-y",
                "-i",
                str(source_video),
                "-map",
                "0",
                "-c",
                "copy",
                "-metadata",
                f"title={youtube.get('title', job.topic)}",
                "-metadata",
                f"comment={youtube.get('description', job.script or '')}",
                "-metadata",
                f"keywords={keywords}",
                "-metadata",
                f"creation_time={datetime.now(UTC).isoformat()}",
                "-metadata",
                "encoder=TechShorts AI 1.0",
                "-movflags",
                "+faststart",
                str(video_out),
            ],
            timeout=180,
        )
        validate_finished_media(video_out, self.settings)

        metadata = {
            "schema_version": "1.0",
            "generator": "TechShorts AI 1.0",
            "job_id": job.id,
            "topic": job.topic,
            "category": job.category,
            "selected_hook": job.selected_hook,
            "script": job.script,
            "visual_prompt": job.visual_prompt,
            "quality_review": job.review,
            "youtube": youtube,
            "tiktok": tiktok,
            "scheduled_for": job.scheduled_for.isoformat() if job.scheduled_for else None,
            "created_at": job.created_at.isoformat(),
            "exported_at": datetime.now(UTC).isoformat(),
        }
        _write_json(export_dir / "metadata.json", metadata)
        _write_json(export_dir / "sources.json", job.sources or [])
        (export_dir / "youtube.txt").write_text(
            "\n\n".join(
                [
                    f"TITLE\n{youtube.get('title', '')}",
                    f"DESCRIPTION\n{youtube.get('description', '')}",
                    "HASHTAGS\n" + " ".join(youtube.get("hashtags", [])),
                    "TAGS\n" + ", ".join(youtube.get("tags", [])),
                ]
            )
            + "\n",
            encoding="utf-8",
        )
        (export_dir / "tiktok.txt").write_text(
            "\n\n".join(
                [
                    f"CAPTION\n{tiktok.get('caption', '')}",
                    "HASHTAGS\n" + " ".join(tiktok.get("hashtags", [])),
                ]
            )
            + "\n",
            encoding="utf-8",
        )
        payload_files = {"video.mp4", "metadata.json", "youtube.txt", "tiktok.txt", "sources.json"}
        checksums = {
            name: hashlib.sha256((export_dir / name).read_bytes()).hexdigest()
            for name in sorted(payload_files)
        }
        _write_json(export_dir / "checksums.sha256.json", checksums)
        required = payload_files | {"checksums.sha256.json"}
        present = {item.name for item in export_dir.iterdir() if item.is_file()}
        if not required.issubset(present):
            raise MediaError("Export package is incomplete", code="EXPORT_INCOMPLETE")

        zip_path = export_dir.with_suffix(".zip")
        with zipfile.ZipFile(
            zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6
        ) as archive:
            for name in sorted(required):
                archive.write(export_dir / name, arcname=name)
        with zipfile.ZipFile(zip_path, "r") as archive:
            if archive.testzip() is not None or set(archive.namelist()) != required:
                raise MediaError("Export ZIP integrity check failed", code="EXPORT_ZIP_INVALID")
        return export_dir, zip_path

    def remove_partial(self, path: Path) -> None:
        resolved = path.resolve()
        if self.settings.export_dir.resolve() not in resolved.parents:
            raise MediaError("Refused to remove path outside EXPORT_DIR", code="UNSAFE_EXPORT_PATH")
        if resolved.is_dir():
            shutil.rmtree(resolved)
