# Copyright (C) 2026 MirzaBenevis Contributors
# License: GPL-3.0-or-later

"""Unit tests for MirzaBenevis v0.6.0: Two-Stage Decoupled Pipeline, Punctuation/Paragraph Transplant, Thinking Toggle, and Pass-2 Regeneration."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

from mirzabenevis.core.config import AppConfig
from mirzabenevis.core.types import TranscriptSegment
from mirzabenevis.engines.openai_compat_engine import (
    OpenAICompatConfig,
    OpenAICompatiblePostProcessor,
)
from mirzabenevis.engines.proofread_runner import ProofreadOptions, run_proofread_loop
from mirzabenevis.engines.prose_aligner import (
    split_paragraphs,
    transplant_punctuation_and_paragraphs,
)


def _seg(idx: int, start: float, end: float, text: str) -> TranscriptSegment:
    return TranscriptSegment(index=idx, start=start, end=end, text=text)


def test_transplant_blocks_tone_formalization_and_word_loss_while_keeping_punct_and_paragraphs():
    pass1_buffer = (
        "امروز می‌خوام ببینم این مدل چیکار می‌کنه و آیا می‌شه خروجی خوبی گرفت "
        "بخش دوم درباره آینده برنامه‌نویسی هست که خیلی جذابه"
    )
    # Simulate a 4B model that formalizes colloquial verbs AND drops a word ("خوبی")
    llm_output = (
        "امروز می‌خواهم ببینم این مدل چه کار می‌کند، و آیا می‌شود خروجی گرفت؟\n\n"
        "بخش دوم درباره آینده برنامه‌نویسی است، که خیلی جذاب است."
    )
    result = transplant_punctuation_and_paragraphs(pass1_buffer, llm_output)
    paras = split_paragraphs(result)
    assert len(paras) == 2

    # 100% of Pass-1 colloquial words preserved verbatim!
    assert "می‌خوام" in paras[0]
    assert "می‌کنه" in paras[0]
    assert "می‌شه" in paras[0]
    assert "خوبی" in paras[0]
    assert "می‌خواهم" not in paras[0]
    assert "می‌کند" not in paras[0]
    # Punctuation & paragraph break transplanted cleanly!
    assert paras[0].endswith("؟")
    assert "هست" in paras[1]
    assert "جذابه" in paras[1]
    assert paras[1].endswith(".")


def test_two_stage_pipeline_srt_only_skips_pass2_and_preserves_timestamps():
    segs = [
        _seg(1, 0.0, 2.5, "امروز می خوام درباره لایه های امیق"),
        _seg(2, 2.6, 5.1, "حوش مصنوعی با شما سحبت کنم"),
    ]
    calls: list[tuple[str, str]] = []

    def fake_chat(sys_p: str, usr_p: str, _mt: int) -> str:
        calls.append((sys_p, usr_p))
        return (
            "[1] امروز می‌خوام درباره لایه‌های عمیق\n"
            "[2] هوش مصنوعی با شما صحبت کنم"
        )

    res = run_proofread_loop(
        segs,
        chat_fn=fake_chat,
        opts=ProofreadOptions(use_two_stage=True, paragraph_plain_text=False),
    )
    assert len(calls) == 1  # Pass 1 only — Pass 2 never called!
    assert res.formatted_plain_text == ""
    assert res.corrected_segments[0].text == "امروز می‌خوام درباره لایه‌های عمیق"
    assert res.corrected_segments[1].text == "هوش مصنوعی با شما صحبت کنم"
    assert res.corrected_segments[0].start == 0.0 and res.corrected_segments[0].end == 2.5
    assert res.corrected_segments[1].start == 2.6 and res.corrected_segments[1].end == 5.1


def test_two_stage_pipeline_runs_pass1_then_pass2_with_transplant():
    segs = [
        _seg(1, 0.0, 2.5, "امروز می خوام درباره لایه های امیق"),
        _seg(2, 2.6, 5.1, "حوش مصنوعی با شما سحبت کنم"),
        _seg(3, 5.2, 8.0, "موضوع دوم خیلی جذابه و ادامه داره"),
    ]
    calls: list[str] = []

    def fake_chat(sys_p: str, usr_p: str, _mt: int) -> str:
        calls.append(sys_p)
        if len(calls) == 1:
            # Pass 1: lexical + ZWNJ only
            return (
                "[1] امروز می‌خوام درباره لایه‌های عمیق\n"
                "[2] هوش مصنوعی با شما صحبت کنم\n"
                "[3] موضوع دوم خیلی جذابه و ادامه داره"
            )
        # Pass 2: LLM adds punctuation & paragraph break (and even tries to formalize جذابه -> جذاب است)
        return (
            "امروز می‌خوام درباره لایه‌های عمیق هوش مصنوعی با شما صحبت کنم.\n\n"
            "موضوع دوم خیلی جذاب است و ادامه دارد."
        )

    res = run_proofread_loop(
        segs,
        chat_fn=fake_chat,
        opts=ProofreadOptions(use_two_stage=True, paragraph_plain_text=True),
    )
    assert len(calls) == 2
    assert "مرحله اول" in calls[0]
    assert "مرحله دوم" in calls[1]

    paras = split_paragraphs(res.formatted_plain_text)
    assert len(paras) == 2
    assert paras[0] == "امروز می‌خوام درباره لایه‌های عمیق هوش مصنوعی با شما صحبت کنم."
    # Transplant blocked formalization of جذابه/داره in Pass 2!
    assert "جذابه" in paras[1]
    assert "داره." in paras[1]
    assert "جذاب است" not in paras[1]


def test_paragraph_only_mode_skips_pass1_for_diff_viewer_regeneration():
    edited_segs = [
        _seg(1, 0.0, 3.0, "این متن را کاربر دستی در صفحه مقایسه ویرایش کرده"),
        _seg(2, 3.1, 6.0, "حالا فقط مرحله دوم باید پاراگراف‌بندی را بسازد"),
    ]
    calls: list[str] = []

    def fake_chat(sys_p: str, _usr_p: str, _mt: int) -> str:
        calls.append(sys_p)
        return (
            "این متن را کاربر دستی در صفحه مقایسه ویرایش کرده.\n\n"
            "حالا فقط مرحله دوم باید پاراگراف‌بندی را بسازد."
        )

    res = run_proofread_loop(
        edited_segs,
        chat_fn=fake_chat,
        opts=ProofreadOptions(use_two_stage=True, paragraph_only=True, paragraph_plain_text=True),
    )
    assert len(calls) == 1
    assert "مرحله دوم" in calls[0]
    # SRT segments untouched
    assert res.corrected_segments[0].text == edited_segs[0].text
    assert len(split_paragraphs(res.formatted_plain_text)) == 2


def test_thinking_toggle_defaults_off_and_falls_back_on_http_400():
    assert AppConfig().llm_enable_thinking is False

    # OpenRouter receives reasoning.enabled=False by default; retries without it on HTTP 400
    r_400 = MagicMock()
    r_400.status_code = 400
    r_400.text = "Unknown field: reasoning"

    r_ok = MagicMock()
    r_ok.status_code = 200
    r_ok.raise_for_status.return_value = None
    r_ok.json.return_value = {
        "choices": [{"message": {"content": "سلام دوستان عزیز"}, "finish_reason": "stop"}],
        "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
    }

    pp = OpenAICompatiblePostProcessor(
        OpenAICompatConfig(
            base_url="https://openrouter.ai/api/v1",
            model_name="deepseek/deepseek-chat-v3-0324:free",
            api_key="sk-or-test",
            enable_thinking=False,
        )
    )
    with patch("mirzabenevis.engines.openai_compat_engine.requests.post", side_effect=[r_400, r_ok]) as mpost:
        res = pp.process([_seg(1, 0.0, 2.0, "سلام دوستان عزیز")])

    assert mpost.call_count == 2
    first_payload = mpost.call_args_list[0].kwargs["json"]
    second_payload = mpost.call_args_list[1].kwargs["json"]
    assert first_payload["reasoning"] == {"enabled": False}
    assert "reasoning" not in second_payload
    assert res.stats.total_tokens == 15
