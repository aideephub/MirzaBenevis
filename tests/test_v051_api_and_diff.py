# Copyright (C) 2026 MirzaBenevis Contributors
# License: GPL-3.0-or-later

"""Tests for v0.5.1: Multi-provider API profiles, live model fetch, telemetry, error diagnostics, and BiDi diff."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

from mirzabenevis.core.config import API_LLM_MODEL_ID, AppConfig
from mirzabenevis.core.types import TranscriptSegment
from mirzabenevis.engines.api_providers import (
    API_PROVIDER_PRESETS,
    build_provider_headers,
    fetch_provider_models,
    test_provider_connection as probe_provider_connection,
)
from mirzabenevis.engines.openai_compat_engine import (
    OpenAICompatConfig,
    OpenAICompatiblePostProcessor,
)
import ast
from pathlib import Path


def _mock_response(status_code: int = 200, json_data=None, text: str = ""):
    resp = MagicMock()
    resp.status_code = status_code
    resp.text = text
    if json_data is not None:
        resp.json.return_value = json_data
    else:
        resp.json.side_effect = ValueError("not json")
    return resp


def test_openrouter_is_independent_preset_with_headers():
    keys = [p.key for p in API_PROVIDER_PRESETS]
    assert "openrouter" in keys
    assert "deepseek" in keys
    assert "ollama" in keys
    assert "litellm" in keys
    assert "custom" in keys

    or_headers = build_provider_headers("https://openrouter.ai/api/v1", "sk-or-123")
    assert or_headers["Authorization"] == "Bearer sk-or-123"
    assert or_headers["HTTP-Referer"] == "https://eitaa.com/AIDEEP"
    assert or_headers["X-Title"] == "MirzaBenevis"

    ds_headers = build_provider_headers("https://api.deepseek.com/v1", "sk-ds-123")
    assert ds_headers["Authorization"] == "Bearer sk-ds-123"
    assert "HTTP-Referer" not in ds_headers

    ol_headers = build_provider_headers("http://localhost:11434/v1", "")
    assert "Authorization" not in ol_headers


def test_fetch_provider_models_openrouter_sorts_free_first():
    fake = _mock_response(
        200,
        {
            "data": [
                {"id": "anthropic/claude-3.5-sonnet"},
                {"id": "deepseek/deepseek-chat-v3-0324:free"},
                {"id": "openai/gpt-4o-mini"},
                {"id": "google/gemma-3-12b-it:free"},
            ]
        },
    )
    with patch("mirzabenevis.engines.api_providers.requests.get", return_value=fake):
        res = fetch_provider_models("https://openrouter.ai/api/v1", "sk-or-x", preset="openrouter")
    assert res.ok is True
    assert res.models[:2] == [
        "deepseek/deepseek-chat-v3-0324:free",
        "google/gemma-3-12b-it:free",
    ]
    assert "openai/gpt-4o-mini" in res.models[2:]


def test_fetch_provider_models_ollama_tags_fallback():
    r_404 = _mock_response(404, text="Not Found")
    r_tags = _mock_response(
        200,
        {"models": [{"name": "gemma4:12b"}, {"name": "gemma3:4b"}]},
    )
    with patch("mirzabenevis.engines.api_providers.requests.get", side_effect=[r_404, r_tags]) as mget:
        res = fetch_provider_models("http://localhost:11434/v1", "", preset="ollama")
    assert res.ok is True
    assert res.models == ["gemma3:4b", "gemma4:12b"]
    assert mget.call_count == 2
    assert mget.call_args_list[1][0][0] == "http://localhost:11434/api/tags"


def test_connection_test_handles_ok_and_http200_error_payload():
    r_ok = _mock_response(
        200,
        {
            "choices": [{"message": {"content": "OK"}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 5, "completion_tokens": 2, "total_tokens": 7},
        },
    )
    with patch("mirzabenevis.engines.api_providers.requests.post", return_value=r_ok):
        res = probe_provider_connection("https://openrouter.ai/api/v1", "sk-or", "deepseek/deepseek-chat:free")
    assert res.ok is True
    assert res.tokens_used == 7

    r_err = _mock_response(
        200,
        {"error": {"message": "Insufficient credits on OpenRouter", "code": 402}},
    )
    with patch("mirzabenevis.engines.api_providers.requests.post", return_value=r_err):
        res2 = probe_provider_connection("https://openrouter.ai/api/v1", "sk-or", "deepseek/deepseek-chat:free")
    assert res2.ok is False
    assert "Insufficient credits" in res2.detail


def test_config_multi_profile_and_legacy_migration():
    legacy = AppConfig(
        api_llm_enabled=True,
        api_llm_preset="deepseek",
        api_llm_base_url="https://api.deepseek.com/v1",
        api_llm_api_key="sk-legacy",
        api_llm_model_name="deepseek-chat",
    )
    profs = legacy.get_api_profiles()
    assert len(profs) == 1
    assert profs[0]["id"] == API_LLM_MODEL_ID
    assert legacy.get_api_profile(API_LLM_MODEL_ID)["model_name"] == "deepseek-chat"

    multi = AppConfig(
        api_llm_enabled=True,
        api_profiles=[
            {
                "id": "api:or1",
                "name": "OpenRouter DeepSeek",
                "preset": "openrouter",
                "base_url": "https://openrouter.ai/api/v1",
                "api_key": "sk-or-1",
                "model_name": "deepseek/deepseek-chat-v3-0324:free",
            },
            {
                "id": "api:ol1",
                "name": "Local Ollama",
                "preset": "ollama",
                "base_url": "http://localhost:11434/v1",
                "api_key": "",
                "model_name": "gemma4:12b",
            },
        ],
    )
    assert len(multi.get_api_profiles()) == 2
    assert multi.get_api_profile("api:ol1")["model_name"] == "gemma4:12b"
    assert multi.get_api_profile("api:missing") is None


def test_openai_compat_telemetry_and_error_diagnostics():
    segs = [
        TranscriptSegment(index=1, start=0.0, end=5.0, text="سلام امروز درباره هوش مصنوعی صحبت میکنیم."),
        TranscriptSegment(index=2, start=5.0, end=10.0, text="این یک متن آزمایشی کوتاه برای بررسی است."),
    ]
    r_ok = _mock_response(
        200,
        {
            "choices": [
                {
                    "message": {
                        "content": "[1] سلام امروز درباره هوش مصنوعی صحبت می‌کنیم.\n[2] این یک متن آزمایشی کوتاه برای بررسی است."
                    },
                    "finish_reason": "stop",
                }
            ],
            "usage": {"prompt_tokens": 120, "completion_tokens": 45, "total_tokens": 165},
        },
    )
    pp = OpenAICompatiblePostProcessor(
        OpenAICompatConfig(
            base_url="https://openrouter.ai/api/v1",
            model_name="deepseek/deepseek-chat-v3-0324:free",
            api_key="sk-or-test",
        )
    )
    with patch("mirzabenevis.engines.openai_compat_engine.requests.post", return_value=r_ok):
        result = pp.process(segs)
    assert result.used_llm is True
    assert result.stats.total_tokens == 165
    assert result.stats.prompt_tokens == 120
    assert result.stats.completion_tokens == 45
    assert result.stats.api_calls == 1
    assert result.stats.tokens_per_second >= 0.0

    # Now verify finish_reason == "length" empty-content diagnostic surfaces cleanly
    r_trunc = _mock_response(
        200,
        {
            "choices": [{"message": {"content": ""}, "finish_reason": "length"}],
            "usage": {"prompt_tokens": 100, "completion_tokens": 8192, "total_tokens": 8292},
        },
    )
    pp2 = OpenAICompatiblePostProcessor(
        OpenAICompatConfig(
            base_url="https://openrouter.ai/api/v1",
            model_name="deepseek/deepseek-r1:free",
            api_key="sk-or-test",
        )
    )
    with patch("mirzabenevis.engines.openai_compat_engine.requests.post", return_value=r_trunc):
        result2 = pp2.process(segs)
    assert result2.stats.total_fallbacks == 2
    assert result2.warning_message
    assert "max_tokens" in result2.warning_message or "truncated" in result2.warning_message.lower()


def test_diff_viewer_bidi_html_and_zero_inner_scrollbars():
    src = Path("mirzabenevis/ui/diff_viewer_dialog.py").read_text(encoding="utf-8")
    tree = ast.parse(src)
    fn_node = next(
        n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "_wrap_bidi_html"
    )
    ns: dict = {}
    exec(compile(ast.Module(body=[fn_node], type_ignores=[]), "<diff>", "exec"), ns)
    wrap_fn = ns["_wrap_bidi_html"]

    rtl_html = wrap_fn("سلام <b>دنیا</b>", "rtl")
    assert "dir='rtl'" in rtl_html
    assert "unicode-bidi:embed" in rtl_html
    assert "&#x200F;" in rtl_html

    ltr_html = wrap_fn("Hello world", "ltr")
    assert "dir='ltr'" in ltr_html
    assert "&#x200E;" in ltr_html

    # Confirm no fixed 68px cap and inner scrollbars are disabled
    assert "ScrollBarAlwaysOff" in src
    assert "setFixedHeight(68)" not in src
