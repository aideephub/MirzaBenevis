# Copyright (C) 2026 MirzaBenevis Contributors
# License: GPL-3.0-or-later

"""Persistent JSON configuration stored in %LOCALAPPDATA%\\MirzaBenevis\\config.json."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from mirzabenevis.core.logging_setup import get_logger
from mirzabenevis.core.paths import (
    get_config_path,
    get_default_models_dir,
    get_default_output_dir,
)

logger = get_logger("config")

# Special sentinel ID used when the user selects the OpenAI-compatible API proofreader
API_LLM_MODEL_ID = "openai-compatible-api"


def parse_glossary_terms(raw_text: str) -> list[str]:
    """Parse newline, English comma (,), and Persian comma (،) separated glossary terms, deduplicated."""
    if not raw_text or not raw_text.strip():
        return []
    normalized = raw_text.replace("،", ",").replace("\r\n", "\n").replace("\n", ",")
    seen: set[str] = set()
    terms: list[str] = []
    for item in normalized.split(","):
        tok = item.strip()
        if tok and tok not in seen:
            seen.add(tok)
            terms.append(tok)
    return terms


@dataclass
class AppConfig:
    ui_language: str = "fa"  # "fa" (Persian RTL) or "en" (English LTR)
    theme_color: str = "turquoise"  # "turquoise" | "indigo" | "terracotta" | "emerald"
    theme_mode: str = "light"       # "light" | "dark"
    first_run_completed: bool = False

    # Directories
    models_dir: str = ""
    output_dir: str = ""

    # Transcription defaults (SRT + paragraphed TXT ready out-of-the-box)
    transcription_language: str = "auto"  # Legacy alias kept in sync with input_language
    input_language: str = "auto"          # "auto" | "fa" | "en" | "ar" | "tr" | ...
    output_language: str = "fa"           # "fa" (default) | "same" | "en" | "ar" | ...
    selected_asr_model_id: str = ""
    include_timestamps: bool = True       # Kept for legacy compat; SRT is always exported by default
    export_paragraphed_txt: bool = True   # Export clean paragraphed .txt alongside .srt by default
    vad_filter: bool = True
    initial_prompt: str = ""
    custom_glossary: str = ""             # Comma/newline-separated terms fed to Whisper & LLM
    device_preference: str = "auto"       # "auto" | "cuda" | "cpu"
    llm_gpu_offload: str = "auto"         # "auto" | "hybrid_75" | "hybrid_50" | "hybrid_25" | "cpu"
    srt_utf8_bom: bool = True

    # LLM Proofreading defaults (OFF by default — TinyASR needs no LLM polish for clean audio)
    enable_llm_correction: bool = False
    selected_llm_model_id: str = ""
    llm_min_length_ratio: float = 0.78
    llm_max_length_ratio: float = 1.28
    llm_max_word_edit_ratio: float = 0.45
    llm_timeout_seconds: int = 60
    llm_context_window: int = 3
    llm_only_uncertain_words: bool = False
    llm_uncertain_word_threshold: float = 0.70
    llm_paragraph_plain_text: bool = True
    llm_retry_on_reject: bool = True
    llm_punctuation_pass: bool = False         # Optional nuanced editorial/punctuation polish
    enable_deterministic_zwnj: bool = False    # Optional rule-based ZWNJ pass (OFF by default)
    llm_enable_thinking: bool = False          # Allow model reasoning/thinking tokens (OFF by default)

    # External / Local OpenAI-Compatible API Proofreader (Ollama, LiteLLM, OpenRouter, DeepSeek, Custom)
    api_llm_enabled: bool = False
    api_llm_preset: str = "ollama"  # "ollama" | "litellm" | "openrouter" | "deepseek" | "custom"
    api_llm_base_url: str = "http://localhost:11434/v1"
    api_llm_api_key: str = ""
    api_llm_model_name: str = ""
    # Saved multi-provider API profiles: [{id, name, preset, base_url, api_key, model_name}]
    api_profiles: list[dict[str, str]] = field(default_factory=list)

    # Anti-clutter visibility: model_id -> bool (True = shown in main window dropdown)
    visible_asr_models: dict[str, bool] = field(default_factory=dict)
    visible_llm_models: dict[str, bool] = field(default_factory=dict)

    # Online fallback (Google Speech) — strictly OFF by default
    enable_online_google: bool = False

    # User-imported local CTranslate2 folders & GGUF files: list of dicts {id, name, path}
    custom_asr_models: list[dict[str, str]] = field(default_factory=list)
    custom_llm_models: list[dict[str, str]] = field(default_factory=list)

    def ensure_defaults(self) -> None:
        if not self.models_dir:
            self.models_dir = str(get_default_models_dir())
        if not self.output_dir:
            self.output_dir = str(get_default_output_dir())
        if self.theme_color not in ("turquoise", "indigo", "terracotta", "emerald"):
            self.theme_color = "turquoise"
        if self.theme_mode not in ("light", "dark"):
            self.theme_mode = "light"
        if self.llm_gpu_offload not in ("auto", "hybrid_75", "hybrid_50", "hybrid_25", "cpu"):
            self.llm_gpu_offload = "auto"
        if not self.input_language:
            self.input_language = self.transcription_language or "auto"
        if not self.output_language:
            self.output_language = "fa"
        Path(self.models_dir).mkdir(parents=True, exist_ok=True)
        Path(self.output_dir).mkdir(parents=True, exist_ok=True)

    def is_asr_visible(self, model_id: str) -> bool:
        """Installed ASR models default to visible (checked) unless explicitly unchecked."""
        return self.visible_asr_models.get(model_id, True)

    def is_llm_visible(self, model_id: str) -> bool:
        """Installed LLM models default to visible (checked) unless explicitly unchecked."""
        return self.visible_llm_models.get(model_id, True)

    def is_api_llm_configured(self) -> bool:
        return bool(
            self.api_llm_enabled
            and self.api_llm_base_url.strip()
            and self.api_llm_model_name.strip()
        )

    def get_api_profiles(self) -> list[dict[str, str]]:
        """Return saved API profiles, auto-including legacy single API config if no profiles exist."""
        profiles = [dict(p) for p in self.api_profiles if p.get("base_url", "").strip()]
        if not profiles and self.is_api_llm_configured():
            profiles.append(
                {
                    "id": API_LLM_MODEL_ID,
                    "name": f"{self.api_llm_preset.title()} ({self.api_llm_model_name})",
                    "preset": self.api_llm_preset or "custom",
                    "base_url": self.api_llm_base_url.strip(),
                    "api_key": self.api_llm_api_key.strip(),
                    "model_name": self.api_llm_model_name.strip(),
                }
            )
        return profiles

    def get_api_profile(self, profile_id: str) -> dict[str, str] | None:
        for p in self.get_api_profiles():
            if p.get("id") == profile_id:
                return p
        if profile_id == API_LLM_MODEL_ID and self.is_api_llm_configured():
            return {
                "id": API_LLM_MODEL_ID,
                "name": f"{self.api_llm_preset.title()} ({self.api_llm_model_name})",
                "preset": self.api_llm_preset or "custom",
                "base_url": self.api_llm_base_url.strip(),
                "api_key": self.api_llm_api_key.strip(),
                "model_name": self.api_llm_model_name.strip(),
            }
        return None

    def combined_whisper_prompt(self) -> str:
        """Merge custom glossary terms with optional initial_prompt for Whisper conditioning."""
        parts: list[str] = []
        terms = parse_glossary_terms(self.custom_glossary)
        if terms:
            parts.append("، ".join(terms))
        if self.initial_prompt.strip():
            parts.append(self.initial_prompt.strip())
        return " — ".join(parts)


class ConfigStore:
    """Loads and saves AppConfig safely using atomic write."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path or get_config_path()

    def load(self) -> AppConfig:
        cfg = AppConfig()
        if self.path.is_file():
            try:
                raw: dict[str, Any] = json.loads(self.path.read_text(encoding="utf-8"))
                valid_fields = set(AppConfig.__dataclass_fields__.keys())
                filtered = {k: v for k, v in raw.items() if k in valid_fields}
                cfg = AppConfig(**filtered)
            except Exception as exc:
                logger.warning("Failed to load config at %s: %s", self.path, exc)
        cfg.ensure_defaults()
        return cfg

    def save(self, cfg: AppConfig) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(
            json.dumps(asdict(cfg), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        tmp.replace(self.path)
