# Copyright (C) 2026 MirzaBenevis Contributors
# License: GPL-3.0-or-later

"""SRT & plain-text formatting, parsing, media validation, and safe temp-file cleanup."""

from __future__ import annotations

import contextlib
import os
import re
import shutil
import tempfile
from pathlib import Path
from typing import Iterator

from mirzabenevis.core.types import TranscriptSegment

SUPPORTED_MEDIA_EXTENSIONS = frozenset(
    {
        ".mp3",
        ".wav",
        ".m4a",
        ".ogg",
        ".flac",
        ".aac",
        ".wma",
        ".opus",
        ".mp4",
        ".mkv",
        ".mov",
        ".avi",
        ".webm",
        ".ts",
        ".ogv",
    }
)

_SRT_TIME_RE = re.compile(
    r"(\d{2}):(\d{2}):(\d{2}),(\d{3})\s*-->\s*(\d{2}):(\d{2}):(\d{2}),(\d{3})"
)


def format_srt_timestamp(seconds: float) -> str:
    """Format non-negative seconds as HH:MM:SS,mmm."""
    clamped = max(0.0, float(seconds))
    total_ms = int(round(clamped * 1000))
    hours, rem = divmod(total_ms, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    secs, millis = divmod(rem, 1_000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


def parse_srt_timestamp(h: str, m: str, s: str, ms: str) -> float:
    return int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000.0


def segments_to_srt(segments: list[TranscriptSegment]) -> str:
    """Render segments to standard SRT while preserving exact original start/end timestamps."""
    blocks: list[str] = []
    for idx, seg in enumerate(segments, start=1):
        start_str = format_srt_timestamp(seg.start)
        end_str = format_srt_timestamp(seg.end)
        text = seg.text.strip()
        blocks.append(f"{idx}\n{start_str} --> {end_str}\n{text}")
    return "\n\n".join(blocks) + ("\n" if blocks else "")


def segments_to_txt(segments: list[TranscriptSegment]) -> str:
    """Render segments to clean plain text (one segment per line, never dropping digit-leading lines)."""
    lines = [seg.text.strip() for seg in segments if seg.text and seg.text.strip()]
    return "\n".join(lines) + ("\n" if lines else "")


def parse_srt(content: str) -> list[TranscriptSegment]:
    """Parse an SRT string (with or without UTF-8 BOM) back into TranscriptSegments."""
    cleaned = content.lstrip("\ufeff").replace("\r\n", "\n").strip()
    if not cleaned:
        return []

    segments: list[TranscriptSegment] = []
    blocks = re.split(r"\n{2,}", cleaned)
    for block in blocks:
        lines = [ln for ln in block.split("\n") if ln.strip() != ""]
        if len(lines) < 2:
            continue
        match = None
        time_line_idx = -1
        for i, ln in enumerate(lines):
            m = _SRT_TIME_RE.search(ln)
            if m:
                match = m
                time_line_idx = i
                break
        if not match:
            continue
        start = parse_srt_timestamp(*match.groups()[:4])
        end = parse_srt_timestamp(*match.groups()[4:])
        text = "\n".join(lines[time_line_idx + 1 :]).strip()
        segments.append(
            TranscriptSegment(
                index=len(segments) + 1,
                start=start,
                end=end,
                text=text,
            )
        )
    return segments


def write_text_utf8(path: Path, content: str, with_bom: bool = True) -> None:
    """Write UTF-8 text (UTF-8-SIG with BOM by default for Windows media players/Notepad)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    encoding = "utf-8-sig" if with_bom else "utf-8"
    path.write_text(content, encoding=encoding)


def validate_media_file(path: Path | str, min_free_mb: int = 200) -> tuple[bool, str]:
    """Validate existence, extension, readability, non-zero size, and temp disk space."""
    p = Path(path)
    if not p.is_file():
        return False, f"File not found: {p.name}"
    if p.suffix.lower() not in SUPPORTED_MEDIA_EXTENSIONS:
        return False, f"Unsupported media format ({p.suffix or 'unknown'}): {p.name}"
    try:
        size = p.stat().st_size
    except OSError as exc:
        return False, f"Cannot read file {p.name}: {exc}"
    if size <= 0:
        return False, f"File is empty: {p.name}"

    tmp_dir = Path(tempfile.gettempdir())
    try:
        free_mb = shutil.disk_usage(str(tmp_dir)).free / (1024 * 1024)
        if free_mb < min_free_mb:
            return False, f"Insufficient temporary disk space ({free_mb:.0f} MB free)."
    except OSError:
        pass
    return True, ""


@contextlib.contextmanager
def managed_temp_dir(prefix: str = "mirzabenevis_") -> Iterator[Path]:
    """Context manager guaranteeing temp audio cleanup even on cancel or exception."""
    tmp = Path(tempfile.mkdtemp(prefix=prefix))
    try:
        yield tmp
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
