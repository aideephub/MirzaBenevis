# Copyright (C) 2026 MirzaBenevis Contributors
# License: GPL-3.0-or-later

"""Core data structures shared across ASR backends, LLM post-processors, and UI."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Optional


@dataclass
class TranscriptSegment:
    """A single timed speech segment. Timestamps are always in seconds."""

    index: int
    start: float
    end: float
    text: str
    uncertain_words: list[str] = field(default_factory=list)

    def clone(self, new_text: Optional[str] = None) -> "TranscriptSegment":
        return TranscriptSegment(
            index=self.index,
            start=self.start,
            end=self.end,
            text=self.text if new_text is None else new_text,
            uncertain_words=list(self.uncertain_words),
        )


class SegmentStatus(str, Enum):
    UNCHANGED = "unchanged"
    CHANGED = "changed"
    REJECTED_FALLBACK = "rejected_fallback"
    ERROR_FALLBACK = "error_fallback"


@dataclass
class SegmentDecision:
    """Audit record for one segment after LLM proofreading."""

    index: int
    start: float
    end: float
    raw_text: str
    candidate_text: str
    final_text: str
    status: SegmentStatus
    reason: str = ""


@dataclass
class PostProcessStats:
    total: int = 0
    changed: int = 0
    unchanged: int = 0
    rejected_fallback: int = 0
    error_fallback: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    elapsed_seconds: float = 0.0
    api_calls: int = 0
    last_error: str = ""

    @property
    def total_fallbacks(self) -> int:
        return self.rejected_fallback + self.error_fallback

    @property
    def tokens_per_second(self) -> float:
        if self.elapsed_seconds <= 0.05 or self.completion_tokens <= 0:
            return 0.0
        return self.completion_tokens / self.elapsed_seconds


@dataclass
class PostProcessResult:
    """Result returned by any TranscriptPostProcessor."""

    raw_segments: list[TranscriptSegment]
    corrected_segments: list[TranscriptSegment]
    decisions: list[SegmentDecision] = field(default_factory=list)
    stats: PostProcessStats = field(default_factory=PostProcessStats)
    warning_message: str = ""
    used_llm: bool = False
    formatted_plain_text: str = ""


@dataclass
class TranscriptionOptions:
    """Options passed into any TranscriptionBackend."""

    language: str = "auto"           # "auto" (None to Whisper) or ISO code like "fa", "en"
    task: str = "transcribe"         # "transcribe" or "translate" (Whisper -> English)
    vad_filter: bool = True
    initial_prompt: str = ""
    device_preference: str = "auto"  # "auto", "cuda", "cpu"
    compute_type: str = "auto"       # "auto", "int8", "float16", "int8_float16"
    beam_size: int = 5
    word_timestamps: bool = False
    uncertain_word_threshold: float = 0.70


@dataclass
class OutputArtifacts:
    """Paths written for a single transcribed media file."""

    source_file: Path
    raw_srt: Optional[Path] = None
    raw_txt: Optional[Path] = None
    corrected_srt: Optional[Path] = None
    corrected_txt: Optional[Path] = None
    post_process_result: Optional[PostProcessResult] = None
    raw_segments: list[TranscriptSegment] = field(default_factory=list)
    error_message: str = ""

    @property
    def succeeded(self) -> bool:
        return not bool(self.error_message)
