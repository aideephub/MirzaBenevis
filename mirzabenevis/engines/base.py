# Copyright (C) 2026 MirzaBenevis Contributors
# License: GPL-3.0-or-later

"""Abstract seams for ASR backends and transcript post-processors.

Keeping these interfaces clean allows future Cloud API providers (for ASR or
LLM proofreading) to plug in without changing the UI or pipeline.
"""

from __future__ import annotations

import threading
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Callable, Optional

from mirzabenevis.core.types import (
    PostProcessResult,
    PostProcessStats,
    SegmentDecision,
    SegmentStatus,
    TranscriptionOptions,
    TranscriptSegment,
)

ProgressFn = Callable[[int, str], None]  # percent (0..100), status_message


class TranscriptionCancelledError(Exception):
    """Raised when the user cancels transcription or LLM post-processing."""


class TranscriptionBackend(ABC):
    """Base contract for any offline or online speech-to-text engine."""

    @abstractmethod
    def transcribe(
        self,
        media_path: Path,
        options: TranscriptionOptions,
        progress_cb: Optional[ProgressFn] = None,
        cancel_event: Optional[threading.Event] = None,
    ) -> list[TranscriptSegment]:
        """Transcribe a media file into timestamped TranscriptSegments."""


class TranscriptPostProcessor(ABC):
    """Base contract for any local or cloud transcript proofreading step."""

    @abstractmethod
    def process(
        self,
        segments: list[TranscriptSegment],
        progress_cb: Optional[ProgressFn] = None,
        cancel_event: Optional[threading.Event] = None,
    ) -> PostProcessResult:
        """Proofread segments while preserving exact original timestamps."""


class NoOpPostProcessor(TranscriptPostProcessor):
    """Default pass-through when LLM proofreading is disabled."""

    def process(
        self,
        segments: list[TranscriptSegment],
        progress_cb: Optional[ProgressFn] = None,
        cancel_event: Optional[threading.Event] = None,
    ) -> PostProcessResult:
        cloned = [s.clone() for s in segments]
        decisions = [
            SegmentDecision(
                index=s.index,
                start=s.start,
                end=s.end,
                raw_text=s.text,
                candidate_text=s.text,
                final_text=s.text,
                status=SegmentStatus.UNCHANGED,
            )
            for s in segments
        ]
        stats = PostProcessStats(total=len(segments), unchanged=len(segments))
        return PostProcessResult(
            raw_segments=segments,
            corrected_segments=cloned,
            decisions=decisions,
            stats=stats,
            used_llm=False,
        )
