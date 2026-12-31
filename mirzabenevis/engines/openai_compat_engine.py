# Copyright (C) 2026 MirzaBenevis Contributors
# License: GPL-3.0-or-later

"""OpenAI-compatible API proofreading engine (OpenRouter, DeepSeek, Ollama, LiteLLM, Custom)."""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import requests

from mirzabenevis.core.logging_setup import get_logger
from mirzabenevis.core.types import (
    PostProcessResult,
    PostProcessStats,
    SegmentDecision,
    SegmentStatus,
    TranscriptSegment,
)
from mirzabenevis.engines.api_providers import _extract_error_message, build_provider_headers
from mirzabenevis.engines.base import ProgressFn, TranscriptPostProcessor
from mirzabenevis.engines.llm_guards import GuardConfig
from mirzabenevis.engines.prompts import clean_llm_output
from mirzabenevis.engines.proofread_runner import ProofreadOptions, run_proofread_loop

logger = get_logger("openai_compat_engine")


@dataclass
class OpenAICompatConfig:
    base_url: str
    model_name: str
    api_key: str = ""
    guard_config: GuardConfig = GuardConfig()
    timeout_seconds: int = 90
    context_window: int = 2
    only_uncertain_words: bool = False
    paragraph_plain_text: bool = False
    retry_on_reject: bool = True
    punctuation_pass: bool = False
    deterministic_zwnj: bool = False
    glossary: str = ""
    output_language: str = "fa"
    translate_mode: bool = False
    use_prose_first: bool = True
    use_two_stage: bool = True
    paragraph_only: bool = False
    enable_thinking: bool = False
    checkpoint_path: Optional[Path] = None


class OpenAICompatiblePostProcessor(TranscriptPostProcessor):
    """Proofreads TranscriptSegments using any OpenAI-compatible /chat/completions endpoint."""

    def __init__(self, config: OpenAICompatConfig) -> None:
        self.config = config
        self._prompt_tokens = 0
        self._completion_tokens = 0
        self._total_tokens = 0
        self._api_calls = 0
        self._last_error = ""
        self._t_start = 0.0

    def _endpoint(self) -> str:
        base = self.config.base_url.strip().rstrip("/")
        if base.endswith("/chat/completions"):
            return base
        return f"{base}/chat/completions"

    def _headers(self) -> dict[str, str]:
        return build_provider_headers(self.config.base_url, self.config.api_key)

    def _chat(self, system_prompt: str, user_prompt: str, max_tokens: int = 4096) -> str:
        # Give cloud/reasoning models plenty of output headroom so thinking tokens don't truncate content
        effective_max = max(max_tokens, 8192)
        payload: dict = {
            "model": self.config.model_name.strip(),
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": 0.1,
            "top_p": 0.9,
            "max_tokens": effective_max,
            "stream": False,
        }
        base_lower = (self.config.base_url or "").lower()
        thinking_key: str | None = None
        if "openrouter.ai" in base_lower:
            payload["reasoning"] = {"enabled": bool(self.config.enable_thinking)}
            thinking_key = "reasoning"
        elif ":11434" in base_lower or "ollama" in base_lower:
            payload["think"] = bool(self.config.enable_thinking)
            thinking_key = "think"

        self._api_calls += 1
        try:
            resp = requests.post(
                self._endpoint(),
                headers=self._headers(),
                json=payload,
                timeout=max(self.config.timeout_seconds, 90),
            )
            # Graceful fallback if a provider rejects the thinking/reasoning field with 400/422
            if thinking_key and isinstance(resp.status_code, int) and resp.status_code in (400, 422):
                retry_payload = {k: v for k, v in payload.items() if k != thinking_key}
                resp = requests.post(
                    self._endpoint(),
                    headers=self._headers(),
                    json=retry_payload,
                    timeout=max(self.config.timeout_seconds, 90),
                )
            if isinstance(resp.status_code, int) and resp.status_code != 200:
                err_msg = _extract_error_message(resp)
                self._last_error = err_msg
                raise RuntimeError(err_msg)
            resp.raise_for_status()
            data = resp.json()
            if isinstance(data, dict) and data.get("error"):
                err_msg = _extract_error_message(resp)
                self._last_error = err_msg
                raise RuntimeError(err_msg)

            usage = data.get("usage") or {}
            pt = int(usage.get("prompt_tokens") or 0)
            ct = int(usage.get("completion_tokens") or 0)
            tt = int(usage.get("total_tokens") or (pt + ct))
            self._prompt_tokens += pt
            self._completion_tokens += ct
            self._total_tokens += tt

            choices = data.get("choices") or []
            if not choices:
                self._last_error = "API returned 0 choices"
                return ""
            choice0 = choices[0]
            finish_reason = str(choice0.get("finish_reason") or "")
            msg = choice0.get("message") or {}
            raw_content = msg.get("content") or ""
            if finish_reason == "length" and not raw_content.strip():
                self._last_error = "Output truncated (max_tokens exhausted by reasoning)"
            elif finish_reason == "length":
                self._last_error = "Output truncated (finish_reason=length)"
            return clean_llm_output(raw_content)
        except Exception as exc:
            if not self._last_error:
                self._last_error = str(exc)[:180]
            raise

    def process(
        self,
        segments: list[TranscriptSegment],
        progress_cb: Optional[ProgressFn] = None,
        cancel_event: Optional[threading.Event] = None,
    ) -> PostProcessResult:
        if not segments:
            return PostProcessResult(raw_segments=[], corrected_segments=[], used_llm=True)

        if not self.config.base_url.strip() or not self.config.model_name.strip():
            decisions = [
                SegmentDecision(
                    index=s.index,
                    start=s.start,
                    end=s.end,
                    raw_text=s.text,
                    candidate_text="",
                    final_text=s.text,
                    status=SegmentStatus.ERROR_FALLBACK,
                    reason="api_not_configured",
                )
                for s in segments
            ]
            return PostProcessResult(
                raw_segments=segments,
                corrected_segments=[s.clone() for s in segments],
                decisions=decisions,
                stats=PostProcessStats(total=len(segments), error_fallback=len(segments)),
                warning_message="API proofreader Base URL or Model Name is empty; saved raw transcript.",
                used_llm=False,
            )

        self._prompt_tokens = 0
        self._completion_tokens = 0
        self._total_tokens = 0
        self._api_calls = 0
        self._last_error = ""
        self._t_start = time.monotonic()

        if progress_cb:
            progress_cb(3, f"Connecting to API ({self.config.model_name})...")

        def wrapped_progress(pct: int, msg: str) -> None:
            if not progress_cb:
                return
            if self._total_tokens > 0 and " | " not in msg:
                elapsed = max(0.1, time.monotonic() - self._t_start)
                tps = self._completion_tokens / elapsed
                msg = f"{msg} · {self._total_tokens:,} tok ({tps:.0f} tok/s)"
            elif self._total_tokens > 0 and " | " in msg:
                left, right = msg.split(" | ", 1)
                elapsed = max(0.1, time.monotonic() - self._t_start)
                tps = self._completion_tokens / elapsed
                msg = f"{left} · {self._total_tokens:,} tok ({tps:.0f} tok/s) | {right}"
            progress_cb(pct, msg)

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
            use_prose_first=self.config.use_prose_first,
            use_two_stage=self.config.use_two_stage,
            paragraph_only=self.config.paragraph_only,
            max_prose_chars=5000,
            checkpoint_path=self.config.checkpoint_path,
            label=f"API ({self.config.model_name})",
        )
        res = run_proofread_loop(
            segments=segments,
            chat_fn=self._chat,
            opts=opts,
            progress_cb=wrapped_progress,
            cancel_event=cancel_event,
        )
        res.stats.prompt_tokens = self._prompt_tokens
        res.stats.completion_tokens = self._completion_tokens
        res.stats.total_tokens = self._total_tokens
        res.stats.api_calls = self._api_calls
        res.stats.elapsed_seconds = max(0.0, time.monotonic() - self._t_start)
        res.stats.last_error = self._last_error

        # Surface the exact reason when fallbacks occurred so the user is never left guessing
        if res.stats.total_fallbacks > 0 and not res.warning_message:
            reasons = list(
                dict.fromkeys(
                    d.reason
                    for d in res.decisions
                    if d.status in (SegmentStatus.REJECTED_FALLBACK, SegmentStatus.ERROR_FALLBACK) and d.reason
                )
            )
            detail_parts = []
            if self._last_error:
                detail_parts.append(self._last_error)
            if reasons:
                detail_parts.append(", ".join(reasons[:3]))
            if detail_parts:
                res.warning_message = " | ".join(detail_parts)

        return res
