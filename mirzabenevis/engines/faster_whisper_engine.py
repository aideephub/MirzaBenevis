# Copyright (C) 2026 MirzaBenevis Contributors
# License: GPL-3.0-or-later

"""Offline Faster-Whisper (CTranslate2) backend running in an isolated subprocess."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Optional

from mirzabenevis.core.hardware import check_ct2_cuda_ready
from mirzabenevis.core.logging_setup import get_logger
from mirzabenevis.core.model_manager import enforce_offline_env
from mirzabenevis.core.subtitles import managed_temp_dir
from mirzabenevis.core.types import TranscriptionOptions, TranscriptSegment
from mirzabenevis.engines.base import (
    ProgressFn,
    TranscriptionBackend,
    TranscriptionCancelledError,
)

logger = get_logger("faster_whisper_engine")


class FasterWhisperBackend(TranscriptionBackend):
    """Runs local CTranslate2 Whisper models completely offline via an isolated worker process."""

    def __init__(self, model_dir: Path | str) -> None:
        self.model_dir = Path(model_dir)

    def _resolve_device_and_compute(
        self, options: TranscriptionOptions
    ) -> tuple[str, str]:
        pref = (options.device_preference or "auto").lower()
        if pref == "cpu":
            device = "cpu"
        elif pref == "cuda":
            device = "cuda" if check_ct2_cuda_ready() else "cpu"
            if device == "cpu":
                logger.warning("CUDA requested but CTranslate2 CUDA runtime unavailable; falling back to CPU.")
        else:
            device = "cuda" if check_ct2_cuda_ready() else "cpu"

        compute = (options.compute_type or "auto").lower()
        if compute == "auto":
            compute = "float16" if device == "cuda" else "int8"
        return device, compute

    def _build_worker_cmd(self, request_json: Path) -> list[str]:
        if getattr(sys, "frozen", False):
            return [sys.executable, "--asr-worker", str(request_json)]
        return [sys.executable, "-m", "mirzabenevis.engines.asr_worker", str(request_json)]

    def _run_subprocess(
        self,
        media_path: Path,
        options: TranscriptionOptions,
        device: str,
        compute_type: str,
        progress_cb: Optional[ProgressFn],
        cancel_event: Optional[threading.Event],
    ) -> list[TranscriptSegment]:
        with managed_temp_dir("mirzabenevis_asr_") as tmp_dir:
            req_path = tmp_dir / "request.json"
            out_path = tmp_dir / "segments.json"
            req_payload = {
                "model_dir": str(self.model_dir),
                "media_path": str(media_path),
                "device": device,
                "compute_type": compute_type,
                "language": (options.language or "auto").strip() or "auto",
                "task": (options.task or "transcribe").strip() or "transcribe",
                "beam_size": options.beam_size,
                "vad_filter": bool(options.vad_filter),
                "initial_prompt": options.initial_prompt or "",
                "word_timestamps": bool(options.word_timestamps),
                "uncertain_word_threshold": float(options.uncertain_word_threshold),
                "output_json": str(out_path),
            }
            req_path.write_text(json.dumps(req_payload, ensure_ascii=False), encoding="utf-8")

            cmd = self._build_worker_cmd(req_path)
            env = os.environ.copy()
            env["HF_HUB_OFFLINE"] = "1"
            env["TRANSFORMERS_OFFLINE"] = "1"
            env["PYTHONIOENCODING"] = "utf-8"

            kw: dict = {
                "stdout": subprocess.PIPE,
                "stderr": subprocess.PIPE,
                "text": True,
                "encoding": "utf-8",
                "errors": "replace",
                "env": env,
            }
            if os.name == "nt":
                kw["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)

            logger.info("Launching ASR worker subprocess (device=%s, compute=%s)", device, compute_type)
            proc = subprocess.Popen(cmd, **kw)
            last_error = ""

            stop_watcher = threading.Event()

            def _watch_cancel() -> None:
                while not stop_watcher.is_set():
                    if cancel_event and cancel_event.is_set():
                        try:
                            proc.terminate()
                        except Exception:
                            pass
                        return
                    time.sleep(0.2)

            watcher = threading.Thread(target=_watch_cancel, daemon=True)
            watcher.start()

            try:
                assert proc.stdout is not None
                for line in proc.stdout:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        evt = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    etype = evt.get("type")
                    if etype == "progress" and progress_cb:
                        progress_cb(int(evt.get("pct", 0)), str(evt.get("msg", "")))
                    elif etype == "error":
                        last_error = str(evt.get("msg", ""))

                rc = proc.wait()
                stderr_txt = proc.stderr.read().strip() if proc.stderr else ""
            finally:
                stop_watcher.set()
                if proc.poll() is None:
                    try:
                        proc.kill()
                    except Exception:
                        pass

            if cancel_event and cancel_event.is_set():
                raise TranscriptionCancelledError("Transcription cancelled by user.")

            if rc != 0:
                detail = last_error or stderr_txt or f"ASR worker exited with code {rc}"
                raise RuntimeError(detail)

            if not out_path.is_file():
                raise RuntimeError("ASR worker finished without producing transcript output.")

            raw_items = json.loads(out_path.read_text(encoding="utf-8"))
            return [
                TranscriptSegment(
                    index=int(item["index"]),
                    start=float(item["start"]),
                    end=float(item["end"]),
                    text=str(item["text"]),
                    uncertain_words=list(item.get("uncertain_words") or []),
                )
                for item in raw_items
            ]

    def transcribe(
        self,
        media_path: Path,
        options: TranscriptionOptions,
        progress_cb: Optional[ProgressFn] = None,
        cancel_event: Optional[threading.Event] = None,
    ) -> list[TranscriptSegment]:
        enforce_offline_env(offline=True)

        if not self.model_dir.is_dir():
            raise FileNotFoundError(
                f"ASR model directory not found: {self.model_dir}. Please download the model first."
            )

        if cancel_event and cancel_event.is_set():
            raise TranscriptionCancelledError("Cancelled before loading model.")

        if not getattr(sys, "frozen", False):
            import importlib.util

            if importlib.util.find_spec("faster_whisper") is None:
                raise RuntimeError(
                    "Optional Whisper (faster-whisper) package is not installed in this lean environment. "
                    "Use TinyASR (built-in) or install optional Whisper support via: pip install -r requirements-cpu.txt\n"
                    "بسته اختیاری faster-whisper در این محیط سبک نصب نیست. از TinyASR استفاده کنید یا برای مدل‌های Whisper دستور pip install -r requirements-cpu.txt را اجرا کنید."
                )

        device, compute_type = self._resolve_device_and_compute(options)
        try:
            return self._run_subprocess(
                media_path=media_path,
                options=options,
                device=device,
                compute_type=compute_type,
                progress_cb=progress_cb,
                cancel_event=cancel_event,
            )
        except TranscriptionCancelledError:
            raise
        except Exception as exc:
            if device == "cuda" and (options.device_preference or "auto").lower() != "cpu":
                logger.warning(
                    "CUDA ASR worker failed (%s); automatically failing over to CPU int8.",
                    exc,
                )
                if progress_cb:
                    progress_cb(2, "CUDA unavailable; switching to CPU...")
                return self._run_subprocess(
                    media_path=media_path,
                    options=options,
                    device="cpu",
                    compute_type="int8",
                    progress_cb=progress_cb,
                    cancel_event=cancel_event,
                )
            raise
