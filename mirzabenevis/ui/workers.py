# Copyright (C) 2026 MirzaBenevis Contributors
# License: GPL-3.0-or-later

"""Background QThread workers for transcription+LLM pipeline, standalone proofreading, and resumable downloads."""

from __future__ import annotations

import hashlib
import threading
import time
from pathlib import Path
from typing import Optional

from PyQt5.QtCore import QThread, pyqtSignal

from mirzabenevis.core.config import API_LLM_MODEL_ID, AppConfig, parse_glossary_terms
from mirzabenevis.core.hardware import HardwareProfile
from mirzabenevis.core.logging_setup import get_logger
from mirzabenevis.core.model_manager import (
    DownloadCancelledError,
    InsufficientDiskSpaceError,
    ModelIntegrityError,
    ModelManager,
)
from mirzabenevis.core.model_registry import ModelKind, ModelSpec, get_model_by_id
from mirzabenevis.core.paths import get_checkpoints_dir
from mirzabenevis.core.types import OutputArtifacts, TranscriptionOptions
from mirzabenevis.engines.base import NoOpPostProcessor, TranscriptionCancelledError
from mirzabenevis.engines.faster_whisper_engine import FasterWhisperBackend
from mirzabenevis.engines.tinyasr_engine import TinyAsrBackend
from mirzabenevis.engines.google_speech_engine import GoogleSpeechBackend
from mirzabenevis.engines.llama_cpp_engine import LlamaCppConfig, LlamaCppPostProcessor
from mirzabenevis.engines.llm_guards import GuardConfig
from mirzabenevis.engines.openai_compat_engine import (
    OpenAICompatConfig,
    OpenAICompatiblePostProcessor,
)
from mirzabenevis.engines.pipeline import TranscriptionPipeline

logger = get_logger("workers")


def _format_eta(seconds: float) -> str:
    secs = max(0, int(round(seconds)))
    mins, rem = divmod(secs, 60)
    hours, mins = divmod(mins, 60)
    if hours > 0:
        return f"{hours:d}:{mins:02d}:{rem:02d}"
    return f"{mins:02d}:{rem:02d}"


def _hidden_checkpoint_path(source_file: Path) -> Path:
    key = hashlib.sha256(str(source_file.resolve()).encode("utf-8", errors="replace")).hexdigest()[:16]
    return get_checkpoints_dir() / f"{key}.checkpoint.json"


class DownloadWorker(QThread):
    progress = pyqtSignal(int, str)
    finished_ok = pyqtSignal(str)
    failed = pyqtSignal(str, str)
    cancelled = pyqtSignal(str)

    def __init__(self, manager: ModelManager, spec: ModelSpec, lang: str = "fa") -> None:
        super().__init__()
        self.manager = manager
        self.spec = spec
        self.lang = lang
        self._cancel = threading.Event()

    def cancel(self) -> None:
        self._cancel.set()

    def run(self) -> None:
        start_time = time.monotonic()
        start_bytes: Optional[int] = None
        last_emit = 0.0

        try:
            def on_prog(downloaded: int, total: int, fname: str) -> None:
                nonlocal start_bytes, last_emit
                now = time.monotonic()
                if start_bytes is None:
                    start_bytes = downloaded
                if "retrying" not in fname and total > 0 and downloaded < total and (now - last_emit) < 0.15:
                    return
                last_emit = now

                pct = int((downloaded / total) * 100) if total > 0 else 0
                mb_done = downloaded / (1024 * 1024)
                mb_tot = total / (1024 * 1024)
                elapsed = max(0.05, now - start_time)
                session_bytes = max(0, downloaded - (start_bytes or 0))
                speed_mbs = (session_bytes / (1024 * 1024)) / elapsed

                if total > 0:
                    if speed_mbs > 0.05 and downloaded < total:
                        eta_s = (total - downloaded) / (speed_mbs * 1024 * 1024)
                        eta_str = _format_eta(eta_s)
                        status = f"{fname} · {mb_done:.0f}/{mb_tot:.0f} MB · {speed_mbs:.1f} MB/s · ETA {eta_str}"
                    else:
                        status = f"{fname} · {mb_done:.0f}/{mb_tot:.0f} MB"
                    self.progress.emit(min(100, pct), status)
                else:
                    self.progress.emit(0, fname)

            self.manager.download_model(
                self.spec,
                progress_cb=on_prog,
                cancel_event=self._cancel,
            )
            self.finished_ok.emit(self.spec.id)
        except DownloadCancelledError:
            self.cancelled.emit(self.spec.id)
        except InsufficientDiskSpaceError as exc:
            logger.error("Disk space error for %s: %s", self.spec.id, exc)
            msg = (
                "فضای خالی دیسک برای دانلود این مدل کافی نیست."
                if self.lang == "fa"
                else "Not enough free disk space to download this model."
            )
            self.failed.emit(self.spec.id, msg)
        except ModelIntegrityError as exc:
            logger.error("Integrity error for %s: %s", self.spec.id, exc)
            msg = (
                "فایل دانلودشده ناقص یا خراب است. لطفاً روی «ادامه / تلاش مجدد» کلیک کنید."
                if self.lang == "fa"
                else "Downloaded file failed integrity verification. Click Resume / Retry."
            )
            self.failed.emit(self.spec.id, msg)
        except Exception:
            logger.exception("Download failed for %s", self.spec.id)
            msg = (
                "اتصال قطع شد (بخش دانلودشده ذخیره شده است). VPN را بررسی/تغییر دهید و روی «ادامه / تلاش مجدد» کلیک کنید."
                if self.lang == "fa"
                else "Connection interrupted (partial progress was saved). Toggle VPN if needed and click Resume / Retry."
            )
            self.failed.emit(self.spec.id, msg)


class TranscriptionWorker(QThread):
    progress = pyqtSignal(int, str)          # percent, status
    live_preview = pyqtSignal(str)           # live snippet during ASR or LLM proofreading
    file_finished = pyqtSignal(object)       # OutputArtifacts
    all_finished = pyqtSignal(list)          # list[OutputArtifacts]
    cancelled = pyqtSignal()
    failed = pyqtSignal(str)                 # user-friendly error message

    def __init__(
        self,
        files: list[Path],
        config: AppConfig,
        manager: ModelManager,
        hw: HardwareProfile,
        asr_model_id: str,
        use_llm: bool,
        export_paragraphed_txt: bool = False,
        llm_model_id: str = "",
        input_language: str = "",
        output_language: str = "",
        custom_glossary: str = "",
        paragraph_only: bool = False,
    ) -> None:
        super().__init__()
        self.files = files
        self.config = config
        self.manager = manager
        self.hw = hw
        self.asr_model_id = asr_model_id
        self.use_llm = use_llm
        self.export_paragraphed_txt = export_paragraphed_txt
        self.llm_model_id = llm_model_id or config.selected_llm_model_id
        self.input_language = input_language or config.input_language or "auto"
        self.output_language = output_language or config.output_language or "fa"
        self.custom_glossary = custom_glossary if custom_glossary is not None else config.custom_glossary
        self.paragraph_only = paragraph_only
        self._cancel = threading.Event()
        self._active_post_processor = None

    def cancel(self) -> None:
        self._cancel.set()
        pp = self._active_post_processor
        if pp is not None and hasattr(pp, "abort"):
            try:
                pp.abort()
            except Exception:
                pass

    def _needs_asr(self) -> bool:
        return any(p.suffix.lower() not in (".srt", ".txt") for p in self.files)

    def _resolve_language_routing(self) -> tuple[str, str, bool]:
        in_lang = self.input_language or "auto"
        out_lang = self.output_language or "fa"

        whisper_task = "transcribe"
        if out_lang == "en" and in_lang != "en":
            whisper_task = "translate"
            return whisper_task, "en", False

        if out_lang == "same":
            effective_out = in_lang if in_lang != "auto" else "fa"
            return whisper_task, effective_out, False

        translate_mode = bool(in_lang != "auto" and in_lang != out_lang)
        return whisper_task, out_lang, translate_mode

    def _build_asr_backend(self):
        if not self._needs_asr():
            return None
        for custom in self.config.custom_asr_models:
            if custom.get("id") == self.asr_model_id:
                return FasterWhisperBackend(Path(custom["path"]))

        spec = get_model_by_id(self.asr_model_id)
        if spec is None:
            raise ValueError(f"Unknown model: {self.asr_model_id}")
        if spec.kind == ModelKind.ASR_ONLINE:
            return GoogleSpeechBackend()
        info = self.manager.get_install_state(spec)
        model_path = info.path if info.path.exists() else self.manager.get_model_dir(spec)
        if spec.kind == ModelKind.ASR_TINYASR:
            return TinyAsrBackend(model_path)
        return FasterWhisperBackend(model_path)

    def _build_post_processor(
        self,
        llm_output_lang: str,
        translate_mode: bool,
        is_txt_source: bool,
        checkpoint_path: Optional[Path] = None,
    ):
        if not self.use_llm:
            return NoOpPostProcessor()

        guard_cfg = GuardConfig(
            min_length_ratio=self.config.llm_min_length_ratio,
            max_length_ratio=self.config.llm_max_length_ratio,
            max_word_edit_ratio=self.config.llm_max_word_edit_ratio,
            short_segment_char_slack=12,
            allow_cross_language=translate_mode,
        )
        paragraph_plain = self.paragraph_only or (
            (self.export_paragraphed_txt or is_txt_source) and bool(self.config.llm_paragraph_plain_text)
        )

        api_profile = self.config.get_api_profile(self.llm_model_id)
        if api_profile is not None:
            return OpenAICompatiblePostProcessor(
                OpenAICompatConfig(
                    base_url=api_profile.get("base_url", self.config.api_llm_base_url),
                    model_name=api_profile.get("model_name", self.config.api_llm_model_name),
                    api_key=api_profile.get("api_key", self.config.api_llm_api_key),
                    guard_config=guard_cfg,
                    timeout_seconds=self.config.llm_timeout_seconds,
                    context_window=self.config.llm_context_window,
                    only_uncertain_words=self.config.llm_only_uncertain_words,
                    paragraph_plain_text=paragraph_plain,
                    retry_on_reject=self.config.llm_retry_on_reject,
                    punctuation_pass=self.config.llm_punctuation_pass,
                    deterministic_zwnj=self.config.enable_deterministic_zwnj,
                    glossary=self.custom_glossary,
                    output_language=llm_output_lang,
                    translate_mode=translate_mode,
                    checkpoint_path=checkpoint_path,
                    enable_thinking=self.config.llm_enable_thinking,
                    paragraph_only=self.paragraph_only,
                )
            )

        gguf_path: Optional[Path] = None
        for custom in self.config.custom_llm_models:
            if custom.get("id") == self.llm_model_id:
                gguf_path = Path(custom["path"])
                break

        if gguf_path is None:
            spec = get_model_by_id(self.llm_model_id)
            if not spec:
                return NoOpPostProcessor()
            gguf_path = self.manager.get_gguf_path(spec)

        use_gpu = (
            self.config.device_preference != "cpu"
            and self.config.llm_gpu_offload != "cpu"
            and self.hw.has_nvidia_gpu
        )
        return LlamaCppPostProcessor(
            LlamaCppConfig(
                model_path=gguf_path,
                guard_config=guard_cfg,
                timeout_seconds=self.config.llm_timeout_seconds,
                context_window=self.config.llm_context_window,
                use_gpu=use_gpu,
                gpu_offload=self.config.llm_gpu_offload,
                only_uncertain_words=self.config.llm_only_uncertain_words,
                paragraph_plain_text=paragraph_plain,
                retry_on_reject=self.config.llm_retry_on_reject,
                punctuation_pass=self.config.llm_punctuation_pass,
                deterministic_zwnj=self.config.enable_deterministic_zwnj,
                glossary=self.custom_glossary,
                output_language=llm_output_lang,
                translate_mode=translate_mode,
                checkpoint_path=checkpoint_path,
                enable_thinking=self.config.llm_enable_thinking,
                paragraph_only=self.paragraph_only,
            )
        )

    def run(self) -> None:
        results: list[OutputArtifacts] = []
        try:
            asr_backend = self._build_asr_backend()
            whisper_task, llm_out_lang, translate_mode = self._resolve_language_routing()
            out_dir = Path(self.config.output_dir)
            out_dir.mkdir(parents=True, exist_ok=True)

            prompt_parts: list[str] = []
            terms = parse_glossary_terms(self.custom_glossary)
            if terms:
                prompt_parts.append("، ".join(terms))
            if self.config.initial_prompt.strip():
                prompt_parts.append(self.config.initial_prompt.strip())
            combined_prompt = " — ".join(prompt_parts)

            opts = TranscriptionOptions(
                language=self.input_language or "auto",
                task=whisper_task,
                vad_filter=self.config.vad_filter,
                initial_prompt=combined_prompt,
                device_preference=self.config.device_preference,
                word_timestamps=bool(self.use_llm and self.config.llm_only_uncertain_words),
                uncertain_word_threshold=float(self.config.llm_uncertain_word_threshold),
            )

            total_files = len(self.files)
            for idx, fpath in enumerate(self.files, start=1):
                if self._cancel.is_set():
                    raise TranscriptionCancelledError()

                try:
                    is_transcript_only = fpath.suffix.lower() in (".srt", ".txt")
                    is_txt_source = fpath.suffix.lower() == ".txt"
                    ckpt = _hidden_checkpoint_path(fpath)
                    post_processor = self._build_post_processor(
                        llm_output_lang=llm_out_lang,
                        translate_mode=translate_mode,
                        is_txt_source=is_txt_source,
                        checkpoint_path=ckpt,
                    )
                    self._active_post_processor = post_processor
                    pipeline = TranscriptionPipeline(asr_backend, post_processor)

                    def on_stage_progress(
                        stage: str,
                        pct: int,
                        msg: str,
                        _idx: int = idx,
                        _fname: str = fpath.name,
                        _is_tr: bool = is_transcript_only,
                    ) -> None:
                        prefix = f"[{_idx}/{total_files}] {_fname} — " if total_files > 1 else ""
                        if stage in ("asr", "llm") and " | " in msg:
                            status_part, preview_part = msg.split(" | ", 1)
                            self.live_preview.emit(preview_part.strip())
                            msg_clean = status_part.strip()
                        else:
                            msg_clean = msg

                        if _is_tr or not self.use_llm:
                            overall = pct
                        else:
                            overall = int(pct * 0.65) if stage == "asr" else 65 + int(pct * 0.35)
                        self.progress.emit(min(100, overall), f"{prefix}{msg_clean}")

                    artifacts = pipeline.run_file(
                        source_file=fpath,
                        output_dir=out_dir,
                        options=opts,
                        include_timestamps=True,
                        export_paragraphed_txt=self.export_paragraphed_txt or self.paragraph_only,
                        deterministic_zwnj=self.config.enable_deterministic_zwnj,
                        with_bom=self.config.srt_utf8_bom,
                        progress_cb=on_stage_progress,
                        cancel_event=self._cancel,
                    )
                    self._active_post_processor = None
                    results.append(artifacts)
                    self.file_finished.emit(artifacts)
                except TranscriptionCancelledError:
                    raise
                except Exception as exc:
                    self._active_post_processor = None
                    if self._cancel.is_set():
                        raise TranscriptionCancelledError() from exc
                    # Single-file run: preserve immediate error dialog behavior
                    if total_files == 1:
                        raise
                    # Multi-file overnight batch: isolate this file's failure and continue the queue!
                    logger.exception("Batch file %d/%d (%s) failed; continuing to next file", idx, total_files, fpath.name)
                    err_text = str(exc).strip() or type(exc).__name__
                    failed_art = OutputArtifacts(source_file=fpath, error_message=err_text[:240])
                    results.append(failed_art)
                    self.file_finished.emit(failed_art)

            self.all_finished.emit(results)
        except TranscriptionCancelledError:
            self.cancelled.emit()
        except ValueError as exc:
            logger.warning("Validation error during transcription: %s", exc)
            self.failed.emit(str(exc))
        except FileNotFoundError as exc:
            logger.error("Missing dependency or model file: %s", exc)
            self.failed.emit(str(exc))
        except Exception:
            if self._cancel.is_set():
                self.cancelled.emit()
                return
            logger.exception("Transcription failed unexpectedly")
            msg = (
                "در حین پردازش فایل خطایی رخ داد. جزئیات در فایل گزارش (Logs) ذخیره شد."
                if self.config.ui_language == "fa"
                else "An error occurred during processing. Full details were written to the log file."
            )
            self.failed.emit(msg)
        finally:
            self._active_post_processor = None
