# Copyright (C) 2026 MirzaBenevis Contributors
# License: GPL-3.0-or-later

"""Local GGUF LLM proofreading engine powered by a persistent llama-server subprocess."""

from __future__ import annotations

import os
import shutil
import socket
import subprocess
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import requests

from mirzabenevis.core.logging_setup import get_logger
from mirzabenevis.core.paths import get_bundled_binary, get_logs_dir
from mirzabenevis.core.types import (
    PostProcessResult,
    PostProcessStats,
    SegmentDecision,
    SegmentStatus,
    TranscriptSegment,
)
from mirzabenevis.engines.base import (
    ProgressFn,
    TranscriptionCancelledError,
    TranscriptPostProcessor,
)
from mirzabenevis.engines.llm_guards import GuardConfig
from mirzabenevis.engines.prompts import clean_llm_output
from mirzabenevis.engines.proofread_runner import ProofreadOptions, run_proofread_loop

logger = get_logger("llama_cpp_engine")


@dataclass
class LlamaCppConfig:
    model_path: Path
    guard_config: GuardConfig = GuardConfig()
    timeout_seconds: int = 60
    context_window: int = 2
    use_gpu: bool = True
    gpu_offload: str = "auto"  # "auto" | "hybrid_75" | "hybrid_50" | "hybrid_25" | "cpu"
    n_ctx: int = 8192
    llama_server_bin: Optional[Path] = None
    only_uncertain_words: bool = False
    paragraph_plain_text: bool = False
    retry_on_reject: bool = True
    punctuation_pass: bool = False
    deterministic_zwnj: bool = False
    glossary: str = ""
    output_language: str = "fa"
    translate_mode: bool = False
    checkpoint_path: Optional[Path] = None
    enable_thinking: bool = False
    use_two_stage: bool = True
    paragraph_only: bool = False


def find_llama_server(explicit_path: Optional[Path] = None) -> Optional[Path]:
    if explicit_path and explicit_path.is_file():
        return explicit_path
    bundled = get_bundled_binary("llama-server")
    if bundled:
        return bundled
    found = shutil.which("llama-server")
    return Path(found) if found else None


def _pick_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


class LlamaCppPostProcessor(TranscriptPostProcessor):
    """Proofreads TranscriptSegments via a local llama-server subprocess."""

    def __init__(self, config: LlamaCppConfig) -> None:
        self.config = config
        self._proc: Optional[subprocess.Popen] = None
        self._log_handle = None
        self._effective_ngl: int = 0
        self._prompt_tokens = 0
        self._completion_tokens = 0
        self._total_tokens = 0
        self._api_calls = 0

    def _start_server(self, server_bin: Path, port: int, gpu_layers: int) -> subprocess.Popen:
        cmd = [
            str(server_bin),
            "-m",
            str(self.config.model_path),
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
            "-c",
            str(self.config.n_ctx),
            "-ngl",
            str(gpu_layers),
            "--no-webui",
        ]
        stderr_target = subprocess.DEVNULL
        try:
            log_path = get_logs_dir() / "llama-server.log"
            log_path.parent.mkdir(parents=True, exist_ok=True)
            self._log_handle = open(log_path, "a", encoding="utf-8", errors="replace")
            stderr_target = self._log_handle
        except Exception:
            self._log_handle = None
            stderr_target = subprocess.DEVNULL

        kw: dict = {
            "stdout": subprocess.DEVNULL,
            "stderr": stderr_target,
        }
        if os.name == "nt":
            kw["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        self._effective_ngl = gpu_layers
        logger.info("Starting llama-server on port %d (ngl=%d)", port, gpu_layers)
        return subprocess.Popen(cmd, **kw)

    def _wait_for_health(
        self,
        proc: subprocess.Popen,
        base_url: str,
        cancel_event: Optional[threading.Event],
        max_wait: float = 60.0,
    ) -> bool:
        deadline = time.monotonic() + max_wait
        while time.monotonic() < deadline:
            if cancel_event and cancel_event.is_set():
                return False
            if proc.poll() is not None:
                return False
            try:
                r = requests.get(f"{base_url}/health", timeout=2)
                if r.status_code == 200:
                    data = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
                    if data.get("status") in (None, "ok"):
                        return True
            except Exception:
                pass
            time.sleep(0.4)
        return False

    def abort(self) -> None:
        """Immediately terminate llama-server to unblock any in-flight HTTP call on Cancel."""
        self._stop_server()

    def _stop_server(self) -> None:
        if self._proc is None:
            return
        try:
            self._proc.terminate()
            self._proc.wait(timeout=5)
        except Exception:
            try:
                self._proc.kill()
            except Exception:
                pass
        finally:
            self._proc = None
            if self._log_handle is not None:
                try:
                    self._log_handle.close()
                except Exception:
                    pass
                self._log_handle = None

    def _query_chat(
        self,
        base_url: str,
        system_prompt: str,
        user_prompt: str,
        max_tokens: int = 1024,
    ) -> str:
        payload = {
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": 0.1,
            "top_p": 0.9,
            "max_tokens": max_tokens,
            "stream": False,
            "chat_template_kwargs": {"enable_thinking": bool(self.config.enable_thinking)},
        }
        is_cpu_or_hybrid = (
            self._effective_ngl == 0
            or not self.config.use_gpu
            or self.config.gpu_offload != "auto"
        )
        effective_timeout = (
            max(self.config.timeout_seconds, 180)
            if is_cpu_or_hybrid
            else max(self.config.timeout_seconds, 90)
        )
        resp = requests.post(
            f"{base_url}/v1/chat/completions",
            json=payload,
            timeout=effective_timeout,
        )
        resp.raise_for_status()
        data = resp.json()
        usage = data.get("usage") or {}
        pt = int(usage.get("prompt_tokens") or 0)
        ct = int(usage.get("completion_tokens") or 0)
        self._prompt_tokens += pt
        self._completion_tokens += ct
        self._total_tokens += int(usage.get("total_tokens") or (pt + ct))
        self._api_calls += 1
        choices = data.get("choices") or []
        if not choices:
            return ""
        msg = choices[0].get("message") or {}
        return clean_llm_output(msg.get("content") or "")

    def _fallback_all(self, segments: list[TranscriptSegment], warning: str) -> PostProcessResult:
        decisions = [
            SegmentDecision(
                index=s.index,
                start=s.start,
                end=s.end,
                raw_text=s.text,
                candidate_text="",
                final_text=s.text,
                status=SegmentStatus.ERROR_FALLBACK,
                reason=warning,
            )
            for s in segments
        ]
        stats = PostProcessStats(total=len(segments), error_fallback=len(segments))
        return PostProcessResult(
            raw_segments=segments,
            corrected_segments=[s.clone() for s in segments],
            decisions=decisions,
            stats=stats,
            warning_message=warning,
            used_llm=False,
        )

    def process(
        self,
        segments: list[TranscriptSegment],
        progress_cb: Optional[ProgressFn] = None,
        cancel_event: Optional[threading.Event] = None,
    ) -> PostProcessResult:
        if not segments:
            return PostProcessResult(raw_segments=[], corrected_segments=[], used_llm=True)

        if not self.config.model_path.is_file():
            return self._fallback_all(
                segments,
                f"LLM model file not found ({self.config.model_path.name}). Saved raw transcript instead.",
            )

        server_bin = find_llama_server(self.config.llama_server_bin)
        if not server_bin:
            return self._fallback_all(
                segments,
                "llama-server binary not found. Saved raw transcript instead.",
            )

        port = _pick_free_port()
        base_url = f"http://127.0.0.1:{port}"
        warning_msg = ""

        try:
            if progress_cb:
                progress_cb(2, "Starting local LLM proofreader...")

            offload_map = {
                "auto": [99, 0],
                "hybrid_75": [24, 12, 0],
                "hybrid_50": [16, 8, 0],
                "hybrid_25": [8, 0],
                "cpu": [0],
            }
            gpu_attempts = offload_map.get(self.config.gpu_offload, [99, 0]) if self.config.use_gpu else [0]
            started = False
            for ngl in gpu_attempts:
                self._stop_server()
                self._proc = self._start_server(server_bin, port, ngl)
                if self._wait_for_health(self._proc, base_url, cancel_event):
                    started = True
                    if ngl == 0 and self.config.use_gpu:
                        warning_msg = "LLM GPU acceleration unavailable; running on CPU (slower)."
                        logger.warning(warning_msg)
                    break
                if cancel_event and cancel_event.is_set():
                    raise TranscriptionCancelledError("Cancelled while starting LLM.")
                logger.warning("llama-server failed to start with ngl=%d", ngl)

            if not started:
                return self._fallback_all(
                    segments,
                    "Local LLM failed to start (out of memory or missing runtime). Saved raw transcript.",
                )

            opts = ProofreadOptions(
                guard_config=self.config.guard_config,
                context_window=self.config.context_window,
                only_uncertain_words=self.config.only_uncertain_words,
                paragraph_plain_text=self.config.paragraph_plain_text,
                retry_on_reject=self.config.retry_on_reject,
                punctuation_pass=self.config.punctuation_pass,
                deterministic_zwnj=self.config.deterministic_zwnj,
                glossary=self.config.glossary,
                output_language=self.config.output_language,
                translate_mode=self.config.translate_mode,
                use_two_stage=self.config.use_two_stage,
                paragraph_only=self.config.paragraph_only,
                checkpoint_path=self.config.checkpoint_path,
                label="Pass 1 — Lexical & ZWNJ" if self.config.use_two_stage else "Proofreading",
            )
            self._prompt_tokens = 0
            self._completion_tokens = 0
            self._total_tokens = 0
            self._api_calls = 0
            t_start = time.monotonic()
            res = run_proofread_loop(
                segments=segments,
                chat_fn=lambda sys_p, usr_p, mt: self._query_chat(base_url, sys_p, usr_p, mt),
                opts=opts,
                alive_fn=lambda: self._proc is not None and self._proc.poll() is None,
                progress_cb=progress_cb,
                cancel_event=cancel_event,
                initial_warning=warning_msg,
            )
            res.stats.prompt_tokens = self._prompt_tokens
            res.stats.completion_tokens = self._completion_tokens
            res.stats.total_tokens = self._total_tokens
            res.stats.api_calls = self._api_calls
            res.stats.elapsed_seconds = max(0.0, time.monotonic() - t_start)
            return res
        finally:
            self._stop_server()
