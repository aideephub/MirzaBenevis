# Copyright (C) 2026 MirzaBenevis Contributors
# License: GPL-3.0-or-later

"""End-to-end transcription + optional LLM proofreading pipeline, plus standalone SRT/TXT proofreading."""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Callable, Optional

from mirzabenevis.core.logging_setup import get_logger
from mirzabenevis.core.subtitles import (
    parse_srt,
    segments_to_srt,
    segments_to_txt,
    validate_media_file,
    write_text_utf8,
)
from mirzabenevis.core.types import OutputArtifacts, TranscriptionOptions, TranscriptSegment
from mirzabenevis.engines.base import (
    NoOpPostProcessor,
    TranscriptionBackend,
    TranscriptPostProcessor,
)
from mirzabenevis.engines.persian_normalizer import normalize_persian_zwnj
from mirzabenevis.engines.prompts import deterministic_paragraph_segments

logger = get_logger("pipeline")

StageProgressFn = Callable[[str, int, str], None]  # stage ("asr"|"llm"|"save"), percent, message


def load_segments_from_transcript_file(path: Path) -> tuple[list[TranscriptSegment], bool]:
    """Load TranscriptSegments from an existing .srt or .txt file. Returns (segments, is_srt)."""
    raw_content = path.read_text(encoding="utf-8-sig")
    if path.suffix.lower() == ".srt":
        segs = parse_srt(raw_content)
        return segs, True

    lines = [ln.strip() for ln in raw_content.replace("\r\n", "\n").splitlines() if ln.strip()]
    segs = [
        TranscriptSegment(index=i, start=float((i - 1) * 4), end=float(i * 4), text=ln)
        for i, ln in enumerate(lines, start=1)
    ]
    return segs, False


class TranscriptionPipeline:
    """Coordinates media validation, ASR, optional LLM proofreading, and standalone transcript proofreading."""

    def __init__(
        self,
        asr_backend: Optional[TranscriptionBackend],
        post_processor: Optional[TranscriptPostProcessor] = None,
    ) -> None:
        self.asr_backend = asr_backend
        self.post_processor = post_processor or NoOpPostProcessor()

    def run_file(
        self,
        source_file: Path | str,
        output_dir: Path | str,
        options: TranscriptionOptions,
        include_timestamps: bool = True,
        export_paragraphed_txt: bool = False,
        deterministic_zwnj: bool = False,
        with_bom: bool = True,
        progress_cb: Optional[StageProgressFn] = None,
        cancel_event: Optional[threading.Event] = None,
    ) -> OutputArtifacts:
        src = Path(source_file)

        if src.suffix.lower() in (".srt", ".txt"):
            return self.run_postprocess_file(
                transcript_file=src,
                output_dir=output_dir,
                include_timestamps=include_timestamps,
                export_paragraphed_txt=export_paragraphed_txt,
                deterministic_zwnj=deterministic_zwnj,
                with_bom=with_bom,
                progress_cb=progress_cb,
                cancel_event=cancel_event,
            )

        if self.asr_backend is None:
            raise ValueError("No ASR backend configured for media transcription.")

        ok, err = validate_media_file(src)
        if not ok:
            raise ValueError(err)

        out_dir = Path(output_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        stem = src.stem

        def asr_prog(pct: int, msg: str) -> None:
            if progress_cb:
                progress_cb("asr", pct, msg)

        raw_segments = self.asr_backend.transcribe(
            media_path=src,
            options=options,
            progress_cb=asr_prog,
            cancel_event=cancel_event,
        )

        # Optional conservative ZWNJ pass on raw output when enabled and LLM is not running
        if deterministic_zwnj and isinstance(self.post_processor, NoOpPostProcessor):
            raw_segments = [s.clone(normalize_persian_zwnj(s.text)) for s in raw_segments]

        artifacts = OutputArtifacts(source_file=src, raw_segments=raw_segments)

        # Always save SRT by default when include_timestamps is True
        if include_timestamps:
            artifacts.raw_srt = out_dir / f"{stem}.raw.srt"
            write_text_utf8(artifacts.raw_srt, segments_to_srt(raw_segments), with_bom=with_bom)
        if export_paragraphed_txt or not include_timestamps:
            artifacts.raw_txt = out_dir / f"{stem}.raw.txt"
            native_plain = str(getattr(self.asr_backend, "last_formatted_plain_text", "") or "").strip()
            if native_plain and export_paragraphed_txt:
                plain_raw = (
                    normalize_persian_zwnj(native_plain)
                    if (deterministic_zwnj and isinstance(self.post_processor, NoOpPostProcessor))
                    else native_plain
                )
            else:
                plain_raw = (
                    deterministic_paragraph_segments(raw_segments)
                    if export_paragraphed_txt
                    else segments_to_txt(raw_segments)
                )
            write_text_utf8(artifacts.raw_txt, plain_raw, with_bom=with_bom)

        return self._run_postprocess_on_segments(
            artifacts=artifacts,
            raw_segments=raw_segments,
            out_dir=out_dir,
            stem=stem,
            include_timestamps=include_timestamps,
            export_paragraphed_txt=export_paragraphed_txt,
            with_bom=with_bom,
            progress_cb=progress_cb,
            cancel_event=cancel_event,
        )

    def run_postprocess_file(
        self,
        transcript_file: Path | str,
        output_dir: Path | str,
        include_timestamps: bool = True,
        export_paragraphed_txt: bool = False,
        deterministic_zwnj: bool = False,
        with_bom: bool = True,
        progress_cb: Optional[StageProgressFn] = None,
        cancel_event: Optional[threading.Event] = None,
    ) -> OutputArtifacts:
        """Proofread and/or reformat an existing .srt or .txt file without re-transcribing audio."""
        src = Path(transcript_file)
        if not src.is_file():
            raise FileNotFoundError(f"Transcript file not found: {src}")

        out_dir = Path(output_dir)
        out_dir.mkdir(parents=True, exist_ok=True)

        stem = src.stem
        for suffix in (".raw", ".corrected"):
            if stem.endswith(suffix):
                stem = stem[: -len(suffix)]

        raw_segments, is_srt = load_segments_from_transcript_file(src)
        if not raw_segments:
            raise ValueError(f"Transcript file is empty or unreadable: {src.name}")

        emit_srt = include_timestamps and is_srt
        emit_txt = export_paragraphed_txt or (not is_srt) or (not include_timestamps)
        artifacts = OutputArtifacts(source_file=src, raw_segments=raw_segments)
        if is_srt:
            artifacts.raw_srt = src
        else:
            artifacts.raw_txt = src

        return self._run_postprocess_on_segments(
            artifacts=artifacts,
            raw_segments=raw_segments,
            out_dir=out_dir,
            stem=stem,
            include_timestamps=emit_srt,
            export_paragraphed_txt=emit_txt,
            with_bom=with_bom,
            progress_cb=progress_cb,
            cancel_event=cancel_event,
        )

    def _run_postprocess_on_segments(
        self,
        artifacts: OutputArtifacts,
        raw_segments: list[TranscriptSegment],
        out_dir: Path,
        stem: str,
        include_timestamps: bool,
        export_paragraphed_txt: bool,
        with_bom: bool,
        progress_cb: Optional[StageProgressFn],
        cancel_event: Optional[threading.Event],
    ) -> OutputArtifacts:
        def llm_prog(pct: int, msg: str) -> None:
            if progress_cb:
                progress_cb("llm", pct, msg)

        pp_result = self.post_processor.process(
            raw_segments,
            progress_cb=llm_prog,
            cancel_event=cancel_event,
        )
        artifacts.post_process_result = pp_result

        if pp_result.used_llm:
            if include_timestamps:
                artifacts.corrected_srt = out_dir / f"{stem}.corrected.srt"
                write_text_utf8(
                    artifacts.corrected_srt,
                    segments_to_srt(pp_result.corrected_segments),
                    with_bom=with_bom,
                )
            if export_paragraphed_txt or not include_timestamps:
                artifacts.corrected_txt = out_dir / f"{stem}.corrected.txt"
                plain_content = (
                    pp_result.formatted_plain_text
                    if pp_result.formatted_plain_text.strip()
                    else deterministic_paragraph_segments(pp_result.corrected_segments)
                )
                write_text_utf8(
                    artifacts.corrected_txt,
                    plain_content,
                    with_bom=with_bom,
                )

        if progress_cb:
            progress_cb("save", 100, "Saved output files.")

        return artifacts
