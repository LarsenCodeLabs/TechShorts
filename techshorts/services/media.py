from __future__ import annotations

import json
import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from openai import APIError, OpenAI

from techshorts.config import Settings
from techshorts.models import Job


class MediaError(RuntimeError):
    def __init__(self, message: str, *, code: str = "MEDIA_ERROR", retryable: bool = False) -> None:
        super().__init__(message)
        self.code = code
        self.retryable = retryable


@dataclass(frozen=True)
class MediaProbe:
    duration: float
    width: int
    height: int
    has_video: bool
    has_audio: bool
    format_name: str


def caption_cues_from_words(
    words: list[tuple[str, float, float]], *, max_words: int = 5
) -> list[dict[str, Any]]:
    cues: list[dict[str, Any]] = []
    group: list[tuple[str, float, float]] = []
    for word, start, end in words:
        cleaned = word.strip()
        if not cleaned or end <= start:
            continue
        group.append((cleaned, max(0.0, start), end))
        closes_phrase = cleaned.endswith((".", "?", "!", ",", ";", ":")) and len(group) >= 3
        if len(group) >= max_words or closes_phrase:
            cues.append(
                {
                    "text": " ".join(item[0] for item in group),
                    "start": round(group[0][1], 3),
                    "end": round(group[-1][2], 3),
                }
            )
            group = []
    if group:
        cues.append(
            {
                "text": " ".join(item[0] for item in group),
                "start": round(group[0][1], 3),
                "end": round(group[-1][2], 3),
            }
        )
    return cues


def _openai_error_retryable(exc: APIError) -> bool:
    error_code = getattr(exc, "code", None)
    if error_code == "billing_not_active":
        return False
    status_code = int(getattr(exc, "status_code", 500) or 500)
    return status_code == 429 or status_code >= 500


def resolve_binary(binary: str) -> str:
    candidate = Path(binary)
    if candidate.is_file():
        return str(candidate.resolve())
    discovered = shutil.which(binary)
    if discovered:
        return discovered
    if os.name == "nt" and binary.casefold() in {"ffmpeg", "ffprobe"}:
        local_app_data = os.environ.get("LOCALAPPDATA")
        if local_app_data:
            packages = Path(local_app_data) / "Microsoft" / "WinGet" / "Packages"
            matches = sorted(packages.glob(f"Gyan.FFmpeg*/**/{binary}.exe"), reverse=True)
            if matches:
                return str(matches[0].resolve())
    return binary


def _run(args: list[str], *, timeout: int = 600) -> subprocess.CompletedProcess[str]:
    executable_args = [resolve_binary(args[0]), *args[1:]]
    try:
        # Every caller supplies an argument array; no command is evaluated by a shell.
        result = subprocess.run(  # noqa: S603
            executable_args,
            check=False,
            capture_output=True,
            text=True,
            timeout=timeout,
            encoding="utf-8",
            errors="replace",
        )
    except FileNotFoundError as exc:
        raise MediaError(
            f"Required media binary not found: {args[0]}", code="MEDIA_BINARY_MISSING"
        ) from exc
    except subprocess.TimeoutExpired as exc:
        raise MediaError(
            f"Media command timed out: {args[0]}", code="MEDIA_TIMEOUT", retryable=True
        ) from exc
    if result.returncode != 0:
        message = result.stderr.strip()[-3500:] or result.stdout.strip()[-3500:]
        raise MediaError(f"{args[0]} failed: {message}", code="MEDIA_COMMAND_FAILED")
    return result


def probe_media(path: Path, ffprobe_binary: str = "ffprobe") -> MediaProbe:
    if not path.is_file() or path.stat().st_size == 0:
        raise MediaError(f"Media file is missing or empty: {path}", code="MEDIA_FILE_MISSING")
    result = _run(
        [
            ffprobe_binary,
            "-v",
            "error",
            "-show_streams",
            "-show_format",
            "-of",
            "json",
            str(path),
        ],
        timeout=60,
    )
    try:
        payload = json.loads(result.stdout)
        streams = payload.get("streams", [])
        video = next((item for item in streams if item.get("codec_type") == "video"), None)
        audio = next((item for item in streams if item.get("codec_type") == "audio"), None)
        duration = float(payload.get("format", {}).get("duration", 0))
    except (json.JSONDecodeError, TypeError, ValueError) as exc:
        raise MediaError(
            "FFprobe returned malformed output", code="FFPROBE_INVALID_OUTPUT"
        ) from exc
    return MediaProbe(
        duration=duration,
        width=int(video.get("width", 0)) if video else 0,
        height=int(video.get("height", 0)) if video else 0,
        has_video=video is not None,
        has_audio=audio is not None,
        format_name=str(payload.get("format", {}).get("format_name", "")),
    )


def validate_finished_media(path: Path, settings: Settings) -> MediaProbe:
    probe = probe_media(path, settings.ffprobe_binary)
    problems: list[str] = []
    if not probe.has_video:
        problems.append("video stream missing")
    if not probe.has_audio:
        problems.append("audio stream missing")
    if (probe.width, probe.height) != (settings.video_width, settings.video_height):
        problems.append(
            f"expected {settings.video_width}x{settings.video_height}, got {probe.width}x{probe.height}"
        )
    if (
        abs(probe.duration - settings.video_duration_seconds)
        > settings.video_duration_tolerance_seconds
    ):
        problems.append(f"duration {probe.duration:.3f}s is outside tolerance")
    if "mp4" not in probe.format_name and "mov" not in probe.format_name:
        problems.append(f"unexpected container {probe.format_name}")
    if problems:
        raise MediaError("Final media QA failed: " + "; ".join(problems), code="MEDIA_QA_FAILED")
    return probe


class MediaService:
    def __init__(self, settings: Settings, client: OpenAI | None = None) -> None:
        self.settings = settings
        self.client = client or OpenAI(api_key=settings.openai_api_key, timeout=120, max_retries=0)

    def job_directory(self, job: Job) -> Path:
        directory = (self.settings.media_dir / job.id).resolve()
        if self.settings.media_dir not in directory.parents:
            raise MediaError("Resolved job media path escaped MEDIA_DIR", code="UNSAFE_MEDIA_PATH")
        directory.mkdir(parents=True, exist_ok=True)
        return directory

    def render_remotion(self, job: Job) -> Path:
        if self.settings.render_engine.casefold() != "remotion":
            raise MediaError(
                f"Unsupported deterministic render engine: {self.settings.render_engine}",
                code="RENDER_ENGINE_UNSUPPORTED",
            )
        if not job.script or not job.selected_hook or not job.narration_path:
            raise MediaError(
                "Script, selected hook, and narration are required for Remotion",
                code="REMOTION_INPUT_MISSING",
            )
        narration = Path(job.narration_path).resolve()
        if self.settings.media_dir.resolve() not in narration.parents or not narration.is_file():
            raise MediaError("Narration path is unsafe or missing", code="UNSAFE_MEDIA_PATH")
        if not self.settings.remotion_render_script.is_file():
            raise MediaError("Remotion render script is missing", code="REMOTION_SCRIPT_MISSING")
        public_job_dir = (self.settings.remotion_public_dir / "generated" / job.id).resolve()
        if self.settings.remotion_public_dir.resolve() not in public_job_dir.parents:
            raise MediaError("Remotion public path escaped its root", code="UNSAFE_MEDIA_PATH")
        public_job_dir.mkdir(parents=True, exist_ok=True)
        public_narration = public_job_dir / "narration.mp3"
        shutil.copy2(narration, public_narration)
        directory = self.job_directory(job)
        props_path = directory / "remotion-props.json"
        output = directory / "final.mp4"
        props = {
            "jobId": job.id,
            "topic": job.topic,
            "category": job.category,
            "hook": job.selected_hook,
            "script": job.script,
            "captionCues": (job.review or {}).get("caption_cues", []),
            "narrationFile": f"generated/{job.id}/narration.mp3",
            "durationSeconds": self.settings.video_duration_seconds,
        }
        props_path.write_text(json.dumps(props, ensure_ascii=False, indent=2), encoding="utf-8")
        _run(
            [
                self.settings.node_binary,
                str(self.settings.remotion_render_script),
                str(props_path),
                str(output),
            ],
            timeout=1200,
        )
        validate_finished_media(output, self.settings)
        job.output_video_path = str(output)
        return output

    def synthesize_narration(self, job: Job) -> Path:
        if not job.script:
            raise MediaError("Script is missing", code="SCRIPT_MISSING")
        output = self.job_directory(job) / "narration.mp3"
        try:
            with self.client.audio.speech.with_streaming_response.create(
                model=self.settings.openai_tts_model,
                voice=self.settings.openai_tts_voice,
                input=job.script,
                response_format="mp3",
                speed=1.05,
            ) as response:
                response.stream_to_file(output)
        except APIError as exc:
            raise MediaError(
                str(exc),
                code="NARRATION_API_ERROR",
                retryable=_openai_error_retryable(exc),
            ) from exc
        if not output.is_file() or output.stat().st_size == 0:
            raise MediaError("Narration output is empty", code="NARRATION_EMPTY", retryable=True)
        self._fit_narration_to_video(output)
        job.narration_path = str(output)
        return output

    def _fit_narration_to_video(self, path: Path) -> float:
        duration = probe_media(path, self.settings.ffprobe_binary).duration
        target = self.settings.video_duration_seconds - self.settings.narration_end_padding_seconds
        if duration <= target:
            return duration
        speed = duration / target
        if speed > 2:
            raise MediaError(
                f"Narration is too long to fit safely ({duration:.2f}s)",
                code="NARRATION_TOO_LONG",
            )
        adjusted = path.with_name("narration-fitted.mp3")
        _run(
            [
                self.settings.ffmpeg_binary,
                "-y",
                "-i",
                str(path),
                "-filter:a",
                f"atempo={speed:.6f}",
                "-vn",
                "-codec:a",
                "libmp3lame",
                "-q:a",
                "2",
                str(adjusted),
            ],
            timeout=180,
        )
        adjusted.replace(path)
        fitted_duration = probe_media(path, self.settings.ffprobe_binary).duration
        if fitted_duration > target + 0.1:
            raise MediaError(
                f"Narration still exceeds the render window ({fitted_duration:.2f}s)",
                code="NARRATION_TOO_LONG",
            )
        return fitted_duration

    def align_narration(self, job: Job) -> list[dict[str, Any]]:
        if not job.narration_path or not job.script:
            raise MediaError(
                "Narration and script are required for alignment",
                code="NARRATION_ALIGNMENT_INPUT_MISSING",
            )
        narration = Path(job.narration_path).resolve()
        if self.settings.media_dir.resolve() not in narration.parents or not narration.is_file():
            raise MediaError("Narration path is unsafe or missing", code="UNSAFE_MEDIA_PATH")
        try:
            with narration.open("rb") as audio_file:
                transcription = self.client.audio.transcriptions.create(
                    file=audio_file,
                    model=self.settings.openai_transcription_model,
                    response_format="verbose_json",
                    timestamp_granularities=["word"],
                    language="en",
                    prompt=job.script,
                )
        except APIError as exc:
            raise MediaError(
                str(exc),
                code="NARRATION_ALIGNMENT_API_ERROR",
                retryable=_openai_error_retryable(exc),
            ) from exc
        word_items = getattr(transcription, "words", None) or []
        words = [
            (str(item.word), float(item.start), float(item.end))
            for item in word_items
            if float(item.end) <= self.settings.video_duration_seconds
        ]
        cues = caption_cues_from_words(words)
        if not cues:
            raise MediaError(
                "Transcription returned no word timestamps",
                code="NARRATION_ALIGNMENT_EMPTY",
                retryable=True,
            )
        duration = probe_media(narration, self.settings.ffprobe_binary).duration
        review = dict(job.review or {})
        review["caption_cues"] = cues
        review["audio_sync"] = {
            "method": "word_timestamps",
            "model": self.settings.openai_transcription_model,
            "narration_duration_seconds": round(duration, 3),
            "cue_count": len(cues),
        }
        job.review = review
        cues_path = self.job_directory(job) / "caption-cues.json"
        cues_path.write_text(json.dumps(cues, ensure_ascii=False, indent=2), encoding="utf-8")
        return cues

    def availability(self) -> dict[str, bool]:
        return {
            "ffmpeg": Path(resolve_binary(self.settings.ffmpeg_binary)).is_file(),
            "ffprobe": Path(resolve_binary(self.settings.ffprobe_binary)).is_file(),
            "node": Path(resolve_binary(self.settings.node_binary)).is_file(),
            "remotion": self.settings.remotion_render_script.is_file(),
        }
