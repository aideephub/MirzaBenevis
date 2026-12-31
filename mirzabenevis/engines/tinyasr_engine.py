# Copyright (C) 2026 MirzaBenevis Contributors
# License: GPL-3.0-or-later

"""Offline Telegram TinyASR backend via pure-Python ctypes (no GPU, no PyTorch).

Supports TinyASR C API v10 streaming file API (`tinyasr_file_new`, `tinyasr_file_push`,
`tinyasr_file_finish`, `tinyasr_file_next`, `tinyasr_file_free`) as well as legacy v8
(`tinyasr_file_new` taking the whole PCM buffer), producing both:
  1. Word-timed `TranscriptSegment` cues for `.srt` subtitles, and
  2. Native `tinypar` paragraphed plain text (`last_formatted_plain_text`) for `.txt`.
"""

from __future__ import annotations

import ctypes
import gzip
import json
import os
import shutil
import subprocess
import threading
from pathlib import Path
from typing import Any, Callable, Optional

from mirzabenevis.core.logging_setup import get_logger
from mirzabenevis.core.paths import get_bundled_binary, get_bundled_library
from mirzabenevis.core.types import TranscriptionOptions, TranscriptSegment
from mirzabenevis.engines.base import (
    ProgressFn,
    TranscriptionBackend,
    TranscriptionCancelledError,
)

logger = get_logger("tinyasr_engine")

SAMPLE_RATE = 16_000
BYTES_PER_SAMPLE = 4  # float32le
# Push 2 seconds (32,000 samples = 128 KB) per chunk in v10 streaming mode
_PUSH_CHUNK_SAMPLES = SAMPLE_RATE * 2
# Legacy v8 chunking for ultra-long audio (>90 min)
_MAX_SINGLE_PASS_SECONDS = 90 * 60
_CHUNK_WINDOW_SECONDS = 45 * 60

_SENTENCE_END_CHARS = (".", "!", "?", "؟", "…")
_NO_SPACE_BEFORE_PUNCT = {",", ".", "!", "?", "؟", "،", "؛", ":", ";", ")", "]", "»", "…"}
_NO_SPACE_AFTER_OPEN = {"(", "[", "«"}


def find_tinyasr_files(model_dir: Path) -> tuple[Optional[Path], Optional[Path], Optional[Path]]:
    """Locate (asr_tzf, silero_vad_onnx, tinypar_tpar) inside model_dir or model_dir/models."""
    search_dirs = [model_dir, model_dir / "models"]
    asr_path: Optional[Path] = None
    vad_path: Optional[Path] = None
    para_path: Optional[Path] = None

    for d in search_dirs:
        if not d.is_dir():
            continue
        if asr_path is None:
            for pattern in ("fa.tzf.gz", "fa.tzf", "en-fa.tzf.gz", "en-fa.tzf", "*.tzf.gz", "*.tzf"):
                matches = sorted(p for p in d.glob(pattern) if p.is_file() and p.stat().st_size > 0)
                if matches:
                    asr_path = matches[0]
                    break
        if vad_path is None:
            for pattern in ("silero_vad.onnx.gz", "silero_vad.onnx", "*vad*.onnx.gz", "*vad*.onnx"):
                matches = sorted(p for p in d.glob(pattern) if p.is_file() and p.stat().st_size > 0)
                if matches:
                    vad_path = matches[0]
                    break
        if para_path is None:
            for pattern in ("tinypar.tpar.gz", "tinypar.tpar", "*.tpar.gz", "*.tpar"):
                matches = sorted(p for p in d.glob(pattern) if p.is_file() and p.stat().st_size > 0)
                if matches:
                    para_path = matches[0]
                    break

    return asr_path, vad_path, para_path


def _read_maybe_gzip(path: Path) -> bytes:
    """Read a model file, transparently decompressing gzip (.gz) payloads in memory."""
    raw = path.read_bytes()
    if len(raw) >= 2 and raw[0] == 0x1F and raw[1] == 0x8B:
        return gzip.decompress(raw)
    return raw


def _is_newline_token(text: str) -> bool:
    return bool(text) and text.strip("\r\n") == ""


def words_to_paragraphed_text(words: list[dict[str, Any]]) -> str:
    """Assemble TinyASR's word tokens (including tinypar '\\n' / '\\n\\n' markers) into clean prose."""
    if not words:
        return ""

    out: list[str] = []
    at_line_start = True

    for w in words:
        tok = str(w.get("text", ""))
        if not tok:
            continue

        if _is_newline_token(tok):
            nl = "\n\n" if "\n\n" in tok.replace("\r\n", "\n") else "\n"
            if out and not out[-1].endswith("\n"):
                out.append(nl)
            elif out and nl == "\n\n" and not out[-1].endswith("\n\n"):
                out[-1] = "\n\n"
            at_line_start = True
            continue

        cleaned = tok.strip()
        if not cleaned:
            continue

        join_flag = bool(w.get("join", False))
        if at_line_start or not out:
            out.append(cleaned)
        elif join_flag or cleaned[0] in _NO_SPACE_BEFORE_PUNCT:
            out.append(cleaned)
        elif out[-1] and out[-1][-1] in _NO_SPACE_AFTER_OPEN:
            out.append(cleaned)
        else:
            out.append(" " + cleaned)

        at_line_start = False

    text = "".join(out)
    lines = [ln.rstrip() for ln in text.splitlines()]
    return "\n".join(lines).strip()


def words_to_transcript_segments(
    words: list[dict[str, Any]],
    max_chars: int = 84,
    max_duration: float = 6.5,
    pause_gap: float = 0.85,
) -> list[TranscriptSegment]:
    """Group TinyASR word-level timestamps into readable SRT-ready TranscriptSegments."""
    segments: list[TranscriptSegment] = []
    cur_tokens: list[dict[str, Any]] = []
    cur_text_len = 0
    cur_start: Optional[float] = None
    cur_end: float = 0.0

    def _flush() -> None:
        nonlocal cur_tokens, cur_text_len, cur_start, cur_end
        if not cur_tokens:
            return
        text = words_to_paragraphed_text(cur_tokens).replace("\n", " ").strip()
        if text:
            start = max(0.0, float(cur_start if cur_start is not None else 0.0))
            end = max(start + 0.1, float(cur_end))
            segments.append(
                TranscriptSegment(
                    index=len(segments) + 1,
                    start=start,
                    end=end,
                    text=text,
                )
            )
        cur_tokens = []
        cur_text_len = 0
        cur_start = None
        cur_end = 0.0

    for w in words:
        tok = str(w.get("text", ""))
        if not tok:
            continue

        if _is_newline_token(tok):
            if "\n\n" in tok.replace("\r\n", "\n") and cur_tokens:
                _flush()
            continue

        cleaned = tok.strip()
        if not cleaned:
            continue

        w_start = float(w.get("start", cur_end))
        w_end = float(w.get("end", w_start))

        if cur_tokens:
            gap = w_start - cur_end
            projected_dur = w_end - (cur_start if cur_start is not None else w_start)
            projected_len = cur_text_len + 1 + len(cleaned)
            if gap >= pause_gap or projected_len > max_chars or projected_dur > max_duration:
                _flush()

        if cur_start is None:
            cur_start = w_start
        cur_end = max(cur_end, w_end)
        cur_tokens.append(w)
        cur_text_len += (1 if cur_text_len else 0) + len(cleaned)

        if cleaned.endswith(_SENTENCE_END_CHARS) and cur_text_len >= 24:
            _flush()

    _flush()
    return segments


def _resolve_ffmpeg_exe() -> str:
    bundled = get_bundled_binary("ffmpeg")
    if bundled is not None:
        return str(bundled)
    found = shutil.which("ffmpeg")
    if found:
        return found
    raise FileNotFoundError(
        "ffmpeg not found. Place ffmpeg.exe in the bin\\ folder or add ffmpeg to PATH."
    )


def decode_audio_to_f32_pcm(
    media_path: Path,
    cancel_event: Optional[threading.Event] = None,
) -> bytes:
    """Decode any audio/video file to 16 kHz mono float32le PCM bytes via ffmpeg."""
    ffmpeg = _resolve_ffmpeg_exe()
    cmd = [
        ffmpeg,
        "-nostdin",
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        str(media_path),
        "-f",
        "f32le",
        "-acodec",
        "pcm_f32le",
        "-ac",
        "1",
        "-ar",
        str(SAMPLE_RATE),
        "pipe:1",
    ]
    kw: dict[str, Any] = {
        "stdout": subprocess.PIPE,
        "stderr": subprocess.PIPE,
    }
    if os.name == "nt":
        kw["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)

    proc = subprocess.Popen(cmd, **kw)
    chunks: list[bytes] = []
    assert proc.stdout is not None
    try:
        while True:
            if cancel_event and cancel_event.is_set():
                proc.terminate()
                raise TranscriptionCancelledError("Cancelled during audio decoding.")
            data = proc.stdout.read(256 * 1024)
            if not data:
                break
            chunks.append(data)
        stderr_bytes = proc.stderr.read() if proc.stderr else b""
        ret = proc.wait()
        if ret != 0:
            err_msg = stderr_bytes.decode("utf-8", errors="replace").strip()
            raise RuntimeError(f"ffmpeg failed to decode audio (exit {ret}): {err_msg or media_path.name}")
    finally:
        if proc.poll() is None:
            try:
                proc.kill()
            except Exception:
                pass

    return b"".join(chunks)


def _configure_tinyasr_ctypes(lib: Any) -> Any:
    """Bind exact C API signatures from include/tinyasr.h (v10 streaming or legacy v8)."""
    lib.tinyasr_version.argtypes = []
    lib.tinyasr_version.restype = ctypes.c_uint32

    lib.tinyasr_load.argtypes = [
        ctypes.c_char_p,
        ctypes.c_size_t,
        ctypes.c_char_p,
        ctypes.c_size_t,
        ctypes.c_char_p,
        ctypes.c_size_t,
    ]
    lib.tinyasr_load.restype = ctypes.c_void_p

    if hasattr(lib, "tinyasr_set_para"):
        lib.tinyasr_set_para.argtypes = [
            ctypes.c_void_p,
            ctypes.c_char_p,
            ctypes.c_size_t,
            ctypes.c_char_p,
            ctypes.c_size_t,
        ]
        lib.tinyasr_set_para.restype = ctypes.c_int

    if hasattr(lib, "tinyasr_set_threads"):
        lib.tinyasr_set_threads.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        lib.tinyasr_set_threads.restype = None

    lib.tinyasr_free.argtypes = [ctypes.c_void_p]
    lib.tinyasr_free.restype = None

    if hasattr(lib, "tinyasr_file_push"):
        # TinyASR C API v10+: streaming push file decoder
        lib.tinyasr_file_new.argtypes = [
            ctypes.c_void_p,
            ctypes.c_char_p,
            ctypes.c_uint32,
            ctypes.c_char_p,
            ctypes.c_size_t,
        ]
        lib.tinyasr_file_new.restype = ctypes.c_void_p

        lib.tinyasr_file_push.argtypes = [
            ctypes.c_void_p,
            ctypes.POINTER(ctypes.c_float),
            ctypes.c_size_t,
        ]
        lib.tinyasr_file_push.restype = None

        if hasattr(lib, "tinyasr_file_finish"):
            lib.tinyasr_file_finish.argtypes = [ctypes.c_void_p]
            lib.tinyasr_file_finish.restype = None
    else:
        # Legacy TinyASR C API v8: whole-buffer file decoder
        lib.tinyasr_file_new.argtypes = [
            ctypes.c_void_p,
            ctypes.POINTER(ctypes.c_float),
            ctypes.c_size_t,
            ctypes.c_char_p,
            ctypes.c_uint32,
        ]
        lib.tinyasr_file_new.restype = ctypes.c_void_p

    lib.tinyasr_file_next.argtypes = [ctypes.c_void_p]
    lib.tinyasr_file_next.restype = ctypes.c_char_p

    if hasattr(lib, "tinyasr_file_progress"):
        lib.tinyasr_file_progress.argtypes = [ctypes.c_void_p]
        lib.tinyasr_file_progress.restype = ctypes.c_float

    lib.tinyasr_file_free.argtypes = [ctypes.c_void_p]
    lib.tinyasr_file_free.restype = None

    return lib


class TinyAsrBackend(TranscriptionBackend):
    """Offline Telegram TinyASR backend (INT4 Zipformer2 RNN-T + Silero VAD + optional tinypar)."""

    def __init__(
        self,
        model_dir: Path | str,
        library_path: Optional[Path | str] = None,
        beam_size: int = 4,
        threads: int = 0,
        _lib_override: Any = None,
        _audio_decoder: Optional[Callable[[Path, Optional[threading.Event]], bytes]] = None,
    ) -> None:
        self.model_dir = Path(model_dir)
        self.library_path = Path(library_path) if library_path else None
        self.beam_size = max(1, int(beam_size))
        self.threads = int(threads) if threads > 0 else min(max(os.cpu_count() or 4, 1), 8)
        self._lib_override = _lib_override
        self._audio_decoder = _audio_decoder or decode_audio_to_f32_pcm
        # Populated on each transcribe() run with native tinypar-formatted plain text
        self.last_formatted_plain_text: str = ""

    def _load_library(self) -> Any:
        if self._lib_override is not None:
            return self._lib_override

        lib_path = self.library_path or get_bundled_library("tinyasr")
        if lib_path is None or not lib_path.is_file():
            raise FileNotFoundError(
                "TinyASR native library (tinyasr.dll) was not found in bin\\. "
                "Run scripts\\setup_tinyasr.ps1 to build/install tinyasr.dll and the Persian model pack, "
                "or select another ASR model (such as Givia) in Model Manager.\n"
                "فایل اجرایی TinyASR (tinyasr.dll) در پوشه bin یافت نشد. "
                "اسکریپت scripts\\setup_tinyasr.ps1 را اجرا کنید یا از مدیر مدل‌ها مدل Givia را انتخاب کنید."
            )

        logger.info("Loading TinyASR shared library from %s", lib_path)
        raw_lib = ctypes.CDLL(str(lib_path))
        return _configure_tinyasr_ctypes(raw_lib)

    @staticmethod
    def _resolve_lang_code(options: TranscriptionOptions, asr_path: Path) -> bytes:
        """Resolve a single valid language code (required by TinyASR C API v10+)."""
        lang = (options.language or "auto").strip().lower()
        name = asr_path.name.lower()
        # Dedicated Persian pack (fa.tzf.gz) only supports "fa"
        if name.startswith("fa."):
            return b"fa"
        # Bilingual en-fa pack supports "fa" and "en"
        if lang == "en" and "en" in name:
            return b"en"
        return b"fa"

    @staticmethod
    def _drain_file_pieces(
        lib: Any,
        file_handle: Any,
        all_words: list[dict[str, Any]],
        offset_sec: float = 0.0,
    ) -> str:
        """Drain all currently available JSON word arrays from tinyasr_file_next(f). Returns last snippet."""
        last_snippet = ""
        while True:
            raw_json_ptr = lib.tinyasr_file_next(file_handle)
            if not raw_json_ptr:
                break
            piece_str = raw_json_ptr.decode("utf-8", errors="replace")
            piece_words = json.loads(piece_str)
            if isinstance(piece_words, list):
                for item in piece_words:
                    if not isinstance(item, dict):
                        continue
                    adjusted = dict(item)
                    if "start" in adjusted and offset_sec > 0:
                        adjusted["start"] = float(adjusted["start"]) + offset_sec
                    if "end" in adjusted and offset_sec > 0:
                        adjusted["end"] = float(adjusted["end"]) + offset_sec
                    all_words.append(adjusted)
                snippet = words_to_paragraphed_text(piece_words).replace("\n", " ").strip()
                if snippet:
                    last_snippet = snippet
        return last_snippet

    def _transcribe_v10_streaming(
        self,
        lib: Any,
        models_handle: Any,
        pcm_bytes: bytes,
        lang_bytes: bytes,
        progress_cb: Optional[ProgressFn],
        cancel_event: Optional[threading.Event],
    ) -> list[dict[str, Any]]:
        """Run TinyASR v10+ streaming push file API: new -> push chunks -> finish -> drain."""
        total_samples = len(pcm_bytes) // BYTES_PER_SAMPLE
        err_buf = ctypes.create_string_buffer(512)
        file_handle = lib.tinyasr_file_new(
            models_handle,
            lang_bytes,
            self.beam_size,
            err_buf,
            len(err_buf),
        )
        if not file_handle:
            detail = err_buf.value.decode("utf-8", errors="replace").strip()
            raise RuntimeError(
                f"TinyASR failed to initialize file decoder (lang={lang_bytes.decode()}): {detail or 'unknown error'}"
            )

        all_words: list[dict[str, Any]] = []
        try:
            pos = 0
            while pos < total_samples:
                if cancel_event and cancel_event.is_set():
                    raise TranscriptionCancelledError("Transcription cancelled by user.")

                end = min(pos + _PUSH_CHUNK_SAMPLES, total_samples)
                n_chunk = end - pos
                slice_bytes = pcm_bytes[pos * BYTES_PER_SAMPLE : end * BYTES_PER_SAMPLE]
                pcm_array = (ctypes.c_float * n_chunk).from_buffer_copy(slice_bytes)

                lib.tinyasr_file_push(file_handle, pcm_array, n_chunk)
                snippet = self._drain_file_pieces(lib, file_handle, all_words)
                pos = end

                if progress_cb:
                    pct = 10 + int((pos / float(total_samples)) * 82)
                    msg = f"TinyASR ({pct}%)"
                    if snippet:
                        msg = f"{msg} | {snippet[:140]}"
                    progress_cb(min(92, pct), msg)

            if cancel_event and cancel_event.is_set():
                raise TranscriptionCancelledError("Transcription cancelled by user.")

            if hasattr(lib, "tinyasr_file_finish"):
                lib.tinyasr_file_finish(file_handle)
            snippet = self._drain_file_pieces(lib, file_handle, all_words)
            if progress_cb:
                msg = "TinyASR (98%)"
                if snippet:
                    msg = f"{msg} | {snippet[:140]}"
                progress_cb(98, msg)
        finally:
            lib.tinyasr_file_free(file_handle)

        return all_words

    def _transcribe_v8_legacy(
        self,
        lib: Any,
        models_handle: Any,
        pcm_bytes: bytes,
        lang_bytes: bytes,
        progress_cb: Optional[ProgressFn],
        cancel_event: Optional[threading.Event],
    ) -> list[dict[str, Any]]:
        """Fallback for older TinyASR C API v8 (whole-buffer file decoder)."""
        total_samples = len(pcm_bytes) // BYTES_PER_SAMPLE
        total_seconds = total_samples / float(SAMPLE_RATE)
        if total_seconds <= _MAX_SINGLE_PASS_SECONDS:
            windows = [(0, total_samples)]
        else:
            step = _CHUNK_WINDOW_SECONDS * SAMPLE_RATE
            windows = [
                (start_i, min(start_i + step, total_samples))
                for start_i in range(0, total_samples, step)
            ]

        all_words: list[dict[str, Any]] = []
        num_windows = len(windows)
        for w_idx, (s_start, s_end) in enumerate(windows):
            if cancel_event and cancel_event.is_set():
                raise TranscriptionCancelledError("Transcription cancelled by user.")

            offset_sec = s_start / float(SAMPLE_RATE)
            slice_bytes = pcm_bytes[s_start * BYTES_PER_SAMPLE : s_end * BYTES_PER_SAMPLE]
            n_samples = s_end - s_start
            pcm_array = (ctypes.c_float * n_samples).from_buffer_copy(slice_bytes)

            file_handle = lib.tinyasr_file_new(
                models_handle,
                pcm_array,
                n_samples,
                lang_bytes,
                self.beam_size,
            )
            if not file_handle:
                raise RuntimeError("TinyASR (v8) failed to initialize file decoder.")

            try:
                while True:
                    if cancel_event and cancel_event.is_set():
                        raise TranscriptionCancelledError("Transcription cancelled by user.")
                    raw_json_ptr = lib.tinyasr_file_next(file_handle)
                    if not raw_json_ptr:
                        break
                    piece_str = raw_json_ptr.decode("utf-8", errors="replace")
                    piece_words = json.loads(piece_str)
                    if isinstance(piece_words, list):
                        for item in piece_words:
                            if not isinstance(item, dict):
                                continue
                            adjusted = dict(item)
                            if "start" in adjusted and offset_sec > 0:
                                adjusted["start"] = float(adjusted["start"]) + offset_sec
                            if "end" in adjusted and offset_sec > 0:
                                adjusted["end"] = float(adjusted["end"]) + offset_sec
                            all_words.append(adjusted)

                    if progress_cb:
                        local_prog = 0.0
                        if hasattr(lib, "tinyasr_file_progress"):
                            pval = float(lib.tinyasr_file_progress(file_handle))
                            if pval >= 0.0:
                                local_prog = min(1.0, pval)
                        overall_frac = (w_idx + local_prog) / float(num_windows)
                        pct = 10 + int(overall_frac * 86)
                        snippet = words_to_paragraphed_text(
                            piece_words if isinstance(piece_words, list) else []
                        ).replace("\n", " ").strip()
                        msg = f"TinyASR ({pct}%)"
                        if snippet:
                            msg = f"{msg} | {snippet[:140]}"
                        progress_cb(min(96, pct), msg)
            finally:
                lib.tinyasr_file_free(file_handle)

        return all_words

    def transcribe(
        self,
        media_path: Path,
        options: TranscriptionOptions,
        progress_cb: Optional[ProgressFn] = None,
        cancel_event: Optional[threading.Event] = None,
    ) -> list[TranscriptSegment]:
        self.last_formatted_plain_text = ""

        asr_path, vad_path, para_path = find_tinyasr_files(self.model_dir)
        if asr_path is None or vad_path is None:
            raise FileNotFoundError(
                f"TinyASR model files (.tzf/.tzf.gz and silero_vad.onnx/.onnx.gz) not found in {self.model_dir}. "
                "Download 'TinyASR Persian + English' from Model Manager or run scripts\\setup_tinyasr.ps1."
            )

        if cancel_event and cancel_event.is_set():
            raise TranscriptionCancelledError("Transcription cancelled before start.")

        if progress_cb:
            progress_cb(2, "Loading TinyASR model...")

        lib = self._load_library()
        asr_bytes = _read_maybe_gzip(asr_path)
        vad_bytes = _read_maybe_gzip(vad_path)
        para_bytes = _read_maybe_gzip(para_path) if para_path is not None else None

        err_buf = ctypes.create_string_buffer(512)
        models_handle = lib.tinyasr_load(
            asr_bytes,
            len(asr_bytes),
            vad_bytes,
            len(vad_bytes),
            err_buf,
            len(err_buf),
        )
        if not models_handle:
            err_detail = err_buf.value.decode("utf-8", errors="replace").strip()
            raise RuntimeError(f"TinyASR failed to load model: {err_detail or 'unknown error'}")

        try:
            if para_bytes is not None and hasattr(lib, "tinyasr_set_para"):
                para_err = ctypes.create_string_buffer(512)
                ok_para = lib.tinyasr_set_para(
                    models_handle,
                    para_bytes,
                    len(para_bytes),
                    para_err,
                    len(para_err),
                )
                if not ok_para:
                    logger.warning(
                        "tinypar paragraph model could not be loaded (continuing without it): %s",
                        para_err.value.decode("utf-8", errors="replace"),
                    )

            if hasattr(lib, "tinyasr_set_threads") and self.threads > 1:
                lib.tinyasr_set_threads(models_handle, self.threads)

            if progress_cb:
                progress_cb(8, "Decoding audio (16 kHz mono)...")

            pcm_bytes = self._audio_decoder(media_path, cancel_event)
            total_samples = len(pcm_bytes) // BYTES_PER_SAMPLE
            if total_samples == 0:
                if progress_cb:
                    progress_cb(100, "No audio samples found.")
                return []

            lang_bytes = self._resolve_lang_code(options, asr_path)
            if hasattr(lib, "tinyasr_file_push"):
                all_words = self._transcribe_v10_streaming(
                    lib=lib,
                    models_handle=models_handle,
                    pcm_bytes=pcm_bytes,
                    lang_bytes=lang_bytes,
                    progress_cb=progress_cb,
                    cancel_event=cancel_event,
                )
            else:
                all_words = self._transcribe_v8_legacy(
                    lib=lib,
                    models_handle=models_handle,
                    pcm_bytes=pcm_bytes,
                    lang_bytes=lang_bytes,
                    progress_cb=progress_cb,
                    cancel_event=cancel_event,
                )

            self.last_formatted_plain_text = words_to_paragraphed_text(all_words)
            segments = words_to_transcript_segments(all_words)

            if progress_cb:
                progress_cb(100, f"TinyASR complete ({len(segments)} segments).")
            return segments
        finally:
            lib.tinyasr_free(models_handle)
