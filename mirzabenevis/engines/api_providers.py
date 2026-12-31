# Copyright (C) 2026 MirzaBenevis Contributors
# License: GPL-3.0-or-later

"""Live model discovery, connection testing, and presets for OpenAI-compatible API providers."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from urllib.parse import urlparse

import requests

from mirzabenevis.core.logging_setup import get_logger

logger = get_logger("api_providers")


@dataclass(frozen=True)
class ApiProviderPreset:
    key: str
    label_en: str
    label_fa: str
    default_base_url: str
    default_model_placeholder: str
    is_local: bool = False


API_PROVIDER_PRESETS: tuple[ApiProviderPreset, ...] = (
    ApiProviderPreset(
        key="openrouter",
        label_en="OpenRouter (Cloud)",
        label_fa="OpenRouter (ابری / چندمدله)",
        default_base_url="https://openrouter.ai/api/v1",
        default_model_placeholder="deepseek/deepseek-chat-v3-0324:free",
        is_local=False,
    ),
    ApiProviderPreset(
        key="deepseek",
        label_en="DeepSeek API (Cloud)",
        label_fa="DeepSeek API (ابری مستقیم)",
        default_base_url="https://api.deepseek.com/v1",
        default_model_placeholder="deepseek-chat",
        is_local=False,
    ),
    ApiProviderPreset(
        key="ollama",
        label_en="Ollama (Local)",
        label_fa="Ollama (محلی)",
        default_base_url="http://localhost:11434/v1",
        default_model_placeholder="gemma3:4b",
        is_local=True,
    ),
    ApiProviderPreset(
        key="litellm",
        label_en="LiteLLM (Local Proxy)",
        label_fa="LiteLLM (پروکسی محلی)",
        default_base_url="http://localhost:4000/v1",
        default_model_placeholder="gpt-4o-mini",
        is_local=True,
    ),
    ApiProviderPreset(
        key="custom",
        label_en="Custom OpenAI-Compatible",
        label_fa="سرویس‌دهنده دلخواه (OpenAI-Compatible)",
        default_base_url="https://api.openai.com/v1",
        default_model_placeholder="model-id",
        is_local=False,
    ),
)

_PRESET_MAP = {p.key: p for p in API_PROVIDER_PRESETS}


def get_preset(key: str) -> ApiProviderPreset:
    return _PRESET_MAP.get(key, _PRESET_MAP["custom"])


def build_provider_headers(base_url: str, api_key: str = "") -> dict[str, str]:
    """Build standard HTTP headers (including OpenRouter attribution headers when applicable)."""
    headers = {"Content-Type": "application/json"}
    if api_key.strip():
        headers["Authorization"] = f"Bearer {api_key.strip()}"
    if "openrouter.ai" in (base_url or "").lower():
        headers["HTTP-Referer"] = "https://eitaa.com/AIDEEP"
        headers["X-Title"] = "MirzaBenevis"
    return headers


def _normalize_models_url(base_url: str) -> str:
    b = (base_url or "").strip().rstrip("/")
    if b.endswith("/chat/completions"):
        b = b[: -len("/chat/completions")]
    if b.endswith("/models"):
        return b
    return f"{b}/models"


def _ollama_tags_url(base_url: str) -> str:
    parsed = urlparse((base_url or "").strip())
    if parsed.scheme and parsed.netloc:
        return f"{parsed.scheme}://{parsed.netloc}/api/tags"
    return "http://localhost:11434/api/tags"


def _extract_error_message(resp: requests.Response) -> str:
    try:
        data = resp.json()
        if isinstance(data, dict):
            err = data.get("error")
            if isinstance(err, dict):
                return str(err.get("message") or err.get("code") or resp.text[:160])
            if isinstance(err, str) and err:
                return err
            if data.get("detail"):
                return str(data["detail"])
    except Exception:
        pass
    return f"HTTP {resp.status_code}: {resp.text[:140].strip()}"


@dataclass
class FetchModelsResult:
    ok: bool
    models: list[str] = field(default_factory=list)
    latency_ms: int = 0
    error: str = ""


def fetch_provider_models(
    base_url: str,
    api_key: str = "",
    preset: str = "custom",
    timeout: float = 15.0,
) -> FetchModelsResult:
    """Live-fetch available models from any OpenAI-compatible provider (including Ollama & LiteLLM)."""
    base = (base_url or "").strip()
    if not base:
        return FetchModelsResult(ok=False, error="Base URL is empty.")

    headers = build_provider_headers(base, api_key)
    models_url = _normalize_models_url(base)
    t0 = time.monotonic()

    try:
        resp = requests.get(models_url, headers=headers, timeout=timeout)
        elapsed_ms = int((time.monotonic() - t0) * 1000)

        if resp.status_code == 200:
            data = resp.json()
            if isinstance(data, dict) and data.get("error"):
                return FetchModelsResult(ok=False, latency_ms=elapsed_ms, error=_extract_error_message(resp))
            items = data.get("data") if isinstance(data, dict) else (data if isinstance(data, list) else [])
            ids: list[str] = []
            for item in items or []:
                if isinstance(item, dict) and item.get("id"):
                    ids.append(str(item["id"]))
                elif isinstance(item, str) and item.strip():
                    ids.append(item.strip())
            if ids:
                # For OpenRouter, surface :free models first for convenience, then alphabetical
                if preset == "openrouter" or "openrouter.ai" in base.lower():
                    free_ids = sorted(m for m in ids if ":free" in m)
                    paid_ids = sorted(m for m in ids if ":free" not in m)
                    ids = free_ids + paid_ids
                else:
                    ids = sorted(dict.fromkeys(ids))
                return FetchModelsResult(ok=True, models=ids, latency_ms=elapsed_ms)

        # Ollama fallback: /api/tags (works even on older Ollama builds without /v1/models)
        if preset == "ollama" or ":11434" in base:
            tags_url = _ollama_tags_url(base)
            t1 = time.monotonic()
            r2 = requests.get(tags_url, timeout=timeout)
            elapsed_ms = int((time.monotonic() - t1) * 1000)
            if r2.status_code == 200:
                d2 = r2.json()
                m_list = [str(m["name"]) for m in (d2.get("models") or []) if isinstance(m, dict) and m.get("name")]
                return FetchModelsResult(ok=True, models=sorted(dict.fromkeys(m_list)), latency_ms=elapsed_ms)
            return FetchModelsResult(ok=False, latency_ms=elapsed_ms, error=_extract_error_message(r2))

        return FetchModelsResult(ok=False, latency_ms=elapsed_ms, error=_extract_error_message(resp))
    except requests.Timeout:
        return FetchModelsResult(ok=False, latency_ms=int((time.monotonic() - t0) * 1000), error="Connection timed out.")
    except requests.ConnectionError as exc:
        return FetchModelsResult(ok=False, latency_ms=int((time.monotonic() - t0) * 1000), error=f"Cannot connect: {exc}")
    except Exception as exc:
        return FetchModelsResult(ok=False, latency_ms=int((time.monotonic() - t0) * 1000), error=str(exc))


@dataclass
class ConnectionTestResult:
    ok: bool
    latency_ms: int = 0
    tokens_used: int = 0
    detail: str = ""


def test_provider_connection(
    base_url: str,
    api_key: str,
    model_name: str,
    timeout: float = 20.0,
) -> ConnectionTestResult:
    """Send a tiny ping completion to verify API connectivity, auth, model availability, and latency."""
    base = (base_url or "").strip().rstrip("/")
    model = (model_name or "").strip()
    if not base or not model:
        return ConnectionTestResult(ok=False, detail="Base URL and Model Name are required.")

    endpoint = base if base.endswith("/chat/completions") else f"{base}/chat/completions"
    headers = build_provider_headers(base, api_key)
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": "Reply with OK"}],
        "max_tokens": 16,
        "temperature": 0.0,
        "stream": False,
    }
    t0 = time.monotonic()
    try:
        resp = requests.post(endpoint, headers=headers, json=payload, timeout=timeout)
        elapsed_ms = int((time.monotonic() - t0) * 1000)
        if resp.status_code != 200:
            return ConnectionTestResult(ok=False, latency_ms=elapsed_ms, detail=_extract_error_message(resp))
        data = resp.json()
        if isinstance(data, dict) and data.get("error"):
            return ConnectionTestResult(ok=False, latency_ms=elapsed_ms, detail=_extract_error_message(resp))
        usage = data.get("usage") or {}
        toks = int(usage.get("total_tokens") or 0)
        choices = data.get("choices") or []
        if not choices:
            return ConnectionTestResult(ok=False, latency_ms=elapsed_ms, detail="Model returned 0 choices.")
        return ConnectionTestResult(ok=True, latency_ms=elapsed_ms, tokens_used=toks, detail="OK")
    except requests.Timeout:
        return ConnectionTestResult(ok=False, latency_ms=int((time.monotonic() - t0) * 1000), detail="Request timed out.")
    except requests.ConnectionError as exc:
        return ConnectionTestResult(ok=False, latency_ms=int((time.monotonic() - t0) * 1000), detail=f"Connection refused/failed: {exc}")
    except Exception as exc:
        return ConnectionTestResult(ok=False, latency_ms=int((time.monotonic() - t0) * 1000), detail=str(exc))
