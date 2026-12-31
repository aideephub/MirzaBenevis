# Copyright (C) 2026 MirzaBenevis Contributors
# License: GPL-3.0-or-later

"""Unit tests for MirzaBenevis v0.3.0 proofreading, seam continuity, retry, standalone SRT/TXT, glossary, and themes."""

from __future__ import annotations

from pathlib import Path

from mirzabenevis.core.config import AppConfig
from mirzabenevis.core.types import TranscriptionOptions, TranscriptSegment
from mirzabenevis.engines.base import TranscriptPostProcessor
from mirzabenevis.engines.llm_guards import GuardConfig, evaluate_segment_candidate
from mirzabenevis.engines.pipeline import TranscriptionPipeline, load_segments_from_transcript_file
from mirzabenevis.engines.prompts import (
    PERSIAN_ASR_SYSTEM_PROMPT,
    build_system_prompt,
    group_segments_for_batching,
    parse_batch_response,
)
from mirzabenevis.engines.proofread_runner import ProofreadOptions, run_proofread_loop
from mirzabenevis.ui.theme import THEME_SWATCHES, build_qss


def _seg(idx: int, start: float, end: float, text: str) -> TranscriptSegment:
    return TranscriptSegment(index=idx, start=start, end=end, text=text)


def test_sentence_boundary_batching_keeps_incomplete_sentence_together():
    segs = [
        _seg(1, 0.0, 2.0, "امروز می‌خوایم درباره حوش"),
        _seg(2, 2.1, 4.0, "مصنوعی و کاربردهاش صحبت کنیم."),
        _seg(3, 4.2, 6.0, "بخش دوم خیلی مهمه"),
        _seg(4, 7.5, 9.0, "اینجا بعد از مکث شروع می‌شه."),
    ]
    batches = group_segments_for_batching(segs, target_segments=1, hard_max_segments=6, max_chars=600)
    # Seg 1 has no period and no pause -> stays with seg 2 (period). Seg 3 has 1.5s pause -> closes batch. Seg 4 -> own batch.
    assert batches == [[0, 1], [2], [3]]


def test_seam_continuity_passes_already_corrected_prev_text_to_next_batch():
    # 5 segments so dynamic batching splits into at least 2 batches
    segs = [
        _seg(1, 0.0, 2.0, "امروز درباره حوش مصنوعی حرف می‌زنیم."),
        _seg(2, 2.1, 4.0, "این فناوری خیلی امیق شده."),
        _seg(3, 4.1, 6.0, "مدل‌های جدید خیلی سریع‌ترند."),
        _seg(4, 6.1, 8.0, "حالا بریم سراغ بخش بعدی."),
        _seg(5, 8.1, 10.0, "اینجا هم درباره حوش مصنوعی می‌گیم."),
        _seg(6, 10.2, 12.0, "در پایان هم یک جمع‌بندی امیق داریم."),
    ]
    seen_user_prompts: list[str] = []

    def fake_chat(_sys: str, usr: str, _mt: int) -> str:
        seen_user_prompts.append(usr)
        if "[1]" in usr:
            # Multi-segment batch response
            lines = []
            for ln in usr.splitlines():
                if ln.startswith("[") and "] " in ln and ln[1].isdigit():
                    lines.append(ln.replace("حوش مصنوعی", "هوش مصنوعی").replace("امیق", "عمیق"))
            return "\n".join(lines)
        # Single-segment response
        target = usr.split("[متن برای اصلاح]:\n", 1)[-1].strip()
        return target.replace("حوش مصنوعی", "هوش مصنوعی").replace("امیق", "عمیق")

    opts = ProofreadOptions(guard_config=GuardConfig(), retry_on_reject=False, use_prose_first=False)
    res = run_proofread_loop(segs, chat_fn=fake_chat, opts=opts)

    assert res.stats.changed == 4
    assert res.corrected_segments[0].text == "امروز درباره هوش مصنوعی حرف می‌زنیم."
    assert res.corrected_segments[1].text == "این فناوری خیلی عمیق شده."
    assert res.corrected_segments[4].text == "اینجا هم درباره هوش مصنوعی می‌گیم."
    assert len(seen_user_prompts) >= 2
    # Next batch sees ALREADY-CORRECTED prior text in [بافت اصلاح‌شده قبلی]
    assert "[بافت اصلاح‌شده قبلی" in seen_user_prompts[1]
    assert "[بافت بعدی" in seen_user_prompts[0]


def test_short_segment_length_slack_prevents_false_rejection():
    raw = "سلام حوش مصنوعی"  # 15 chars
    cand = "سلام هوش مصنوعی عزیز"  # 20 chars (+33%, would fail 1.28 ratio without short-segment slack)
    cfg = GuardConfig(min_length_ratio=0.78, max_length_ratio=1.28, short_segment_char_slack=12)
    verdict = evaluate_segment_candidate(raw, cand, cfg)
    assert verdict.accepted is True
    assert verdict.reason == "ok"


def test_targeted_single_retry_recovers_rejected_segment():
    segs = [_seg(1, 0.0, 3.0, "این یک تست امیق برای بررسی سیستم است.")]
    calls = {"n": 0}

    def flaky_chat(_sys: str, usr: str, _mt: int) -> str:
        calls["n"] += 1
        if calls["n"] == 1:
            return "این یک توضیح بسیار طولانی و اضافه است که اصلاً در گفتار اصلی نبوده و توسط مدل ساخته شده است."
        assert "تلاش قبلی" in usr or "رد شد" in usr
        return "این یک تست عمیق برای بررسی سیستم است."

    res = run_proofread_loop(
        segs,
        chat_fn=flaky_chat,
        opts=ProofreadOptions(retry_on_reject=True),
    )
    assert calls["n"] == 2
    assert res.corrected_segments[0].text == "این یک تست عمیق برای بررسی سیستم است."
    assert res.stats.changed == 1
    assert res.stats.total_fallbacks == 0


def test_plain_text_prose_paragraphing_mode():
    segs = [
        _seg(1, 0.0, 3.0, "سلام به همه دوستان عزیز."),
        _seg(2, 3.1, 6.0, "امروز درباره حوش مصنوعی صحبت می‌کنیم."),
    ]

    def prose_chat(_sys: str, usr: str, _mt: int) -> str:
        if "[1]" in usr:
            return "[1] سلام به همه دوستان عزیز.\n[2] امروز درباره هوش مصنوعی صحبت می‌کنیم."
        return "سلام به همه دوستان عزیز.\n\nامروز درباره هوش مصنوعی صحبت می‌کنیم."

    res = run_proofread_loop(
        segs,
        chat_fn=prose_chat,
        opts=ProofreadOptions(paragraph_plain_text=True),
    )
    assert "\n\n" in res.formatted_plain_text
    assert "هوش مصنوعی" in res.formatted_plain_text


def test_standalone_srt_proofreading_without_asr_backend(tmp_path: Path):
    srt_file = tmp_path / "sample.raw.srt"
    srt_file.write_text(
        "1\n00:00:00,000 --> 00:00:03,000\nامروز درباره حوش مصنوعی حرف می‌زنیم.\n\n",
        encoding="utf-8",
    )
    out_dir = tmp_path / "out"

    class DummyPost(TranscriptPostProcessor):
        def process(self, segments, progress_cb=None, cancel_event=None):
            return run_proofread_loop(
                segments,
                chat_fn=lambda _s, _u, _m: "امروز درباره هوش مصنوعی حرف می‌زنیم.",
                opts=ProofreadOptions(),
            )

    pipeline = TranscriptionPipeline(asr_backend=None, post_processor=DummyPost())
    artifacts = pipeline.run_file(
        source_file=srt_file,
        output_dir=out_dir,
        options=TranscriptionOptions(),
        include_timestamps=True,
    )
    assert artifacts.corrected_srt is not None
    assert artifacts.corrected_srt.name == "sample.corrected.srt"
    content = artifacts.corrected_srt.read_text(encoding="utf-8-sig")
    assert "هوش مصنوعی" in content
    assert "00:00:00,000 --> 00:00:03,000" in content


def test_load_segments_from_txt_file(tmp_path: Path):
    txt_file = tmp_path / "notes.txt"
    txt_file.write_text("خط اول متن.\n\nخط دوم متن.", encoding="utf-8")
    segs, is_srt = load_segments_from_transcript_file(txt_file)
    assert is_srt is False
    assert len(segs) == 2
    assert segs[1].text == "خط دوم متن."


def test_glossary_injection_for_whisper_and_llm():
    cfg = AppConfig(custom_glossary="میرزا بنویس، گیویا, PyQt5", initial_prompt="پادکست فناوری")
    whisper_prompt = cfg.combined_whisper_prompt()
    assert "میرزا بنویس" in whisper_prompt
    assert "PyQt5" in whisper_prompt
    assert "پادکست فناوری" in whisper_prompt

    sys_prompt = build_system_prompt(
        PERSIAN_ASR_SYSTEM_PROMPT,
        glossary=cfg.custom_glossary,
        output_language="fa",
    )
    assert "واژه‌نامه" in sys_prompt
    assert "گیویا" in sys_prompt


def test_parse_batch_response_handles_numbered_lines():
    raw_reply = "[1] خط اول اصلاح‌شده.\n[2] خط دوم اصلاح‌شده."
    parsed = parse_batch_response(raw_reply, expected_count=2)
    assert parsed == {1: "خط اول اصلاح‌شده.", 2: "خط دوم اصلاح‌شده."}


def test_all_eight_theme_palettes_render_clean_qss():
    for theme_id, _hex, _en, _fa in THEME_SWATCHES:
        for mode in ("light", "dark"):
            qss = build_qss("Vazirmatn", theme_color=theme_id, theme_mode=mode)
            assert "QMainWindow" in qss
            assert "{primary}" not in qss
            assert "{bg}" not in qss
