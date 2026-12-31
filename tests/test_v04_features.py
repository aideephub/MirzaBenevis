# Copyright (C) 2026 MirzaBenevis Contributors
# License: GPL-3.0-or-later

"""Unit tests for MirzaBenevis v0.4.0: hidden checkpoint auto-resume, ZWNJ safety, glossary import, punctuation pass, live ticker, and distinct Light themes."""

from __future__ import annotations

import threading
from pathlib import Path

from mirzabenevis.core.config import AppConfig, parse_glossary_terms
from mirzabenevis.core.types import TranscriptionOptions, TranscriptSegment
from mirzabenevis.engines.base import TranscriptionCancelledError, TranscriptPostProcessor
from mirzabenevis.engines.persian_normalizer import normalize_persian_zwnj
from mirzabenevis.engines.pipeline import TranscriptionPipeline
from mirzabenevis.engines.prompts import PERSIAN_ASR_SYSTEM_PROMPT, build_system_prompt
from mirzabenevis.engines.proofread_runner import ProofreadOptions, run_proofread_loop
from mirzabenevis.ui.theme import THEME_SWATCHES, build_qss


def _seg(idx: int, start: float, end: float, text: str) -> TranscriptSegment:
    return TranscriptSegment(index=idx, start=start, end=end, text=text)


def test_hidden_checkpoint_auto_resumes_and_cleans_up_on_finish(tmp_path: Path):
    ckpt = tmp_path / "hidden.checkpoint.json"
    segs = [
        _seg(1, 0.0, 2.0, "امروز درباره حوش مصنوعی حرف می‌زنیم."),
        _seg(2, 2.1, 4.0, "این فناوری خیلی امیق شده."),
        _seg(3, 4.1, 6.0, "مدل‌های جدید خیلی سریع‌ترند."),
        _seg(4, 6.1, 8.0, "حالا بریم سراغ بخش بعدی."),
        _seg(5, 8.1, 10.0, "اینجا هم درباره حوش مصنوعی می‌گیم."),
        _seg(6, 10.2, 12.0, "در پایان هم یک جمع‌بندی امیق داریم."),
    ]

    # Run 1: cancel right after Batch 1 completes
    cancel = threading.Event()
    run1_calls = 0

    def chat_run1(_sys: str, usr: str, _mt: int) -> str:
        nonlocal run1_calls
        run1_calls += 1
        lines = []
        for ln in usr.splitlines():
            if ln.startswith("[") and "] " in ln and ln[1].isdigit():
                lines.append(ln.replace("حوش مصنوعی", "هوش مصنوعی").replace("امیق", "عمیق"))
        cancel.set()  # Trigger cancel before Batch 2 starts
        return "\n".join(lines)

    try:
        run_proofread_loop(
            segs,
            chat_fn=chat_run1,
            opts=ProofreadOptions(checkpoint_path=ckpt, use_prose_first=False),
            cancel_event=cancel,
        )
        assert False, "Expected TranscriptionCancelledError"
    except TranscriptionCancelledError:
        pass

    assert run1_calls == 1
    assert ckpt.is_file()

    # Run 2: resume from hidden checkpoint -> should ONLY call LLM for Batch 2 (segment 6)
    run2_calls = 0
    progress_msgs: list[str] = []

    def chat_run2(_sys: str, usr: str, _mt: int) -> str:
        nonlocal run2_calls
        run2_calls += 1
        target = usr.split("[متن برای اصلاح]:\n", 1)[-1].strip()
        return target.replace("امیق", "عمیق")

    res = run_proofread_loop(
        segs,
        chat_fn=chat_run2,
        opts=ProofreadOptions(checkpoint_path=ckpt, use_prose_first=False),
        progress_cb=lambda _pct, msg: progress_msgs.append(msg),
    )

    assert run2_calls == 1
    assert res.corrected_segments[0].text == "امروز درباره هوش مصنوعی حرف می‌زنیم."
    assert res.corrected_segments[5].text == "در پایان هم یک جمع‌بندی عمیق داریم."
    assert any("Resuming from segment" in m for m in progress_msgs)
    assert any(" | " in m for m in progress_msgs)  # Live proofread ticker emitted
    assert not ckpt.exists()  # Cleaned up automatically on completion!


def test_conservative_zwnj_never_splits_tanha_and_defaults_off():
    cfg = AppConfig()
    assert cfg.enable_deterministic_zwnj is False

    sample = "من تنها به انتها رسیدم و می خوام کتاب ها را در خانه ای زیبا بگذارم."
    out = normalize_persian_zwnj(sample)
    assert "تنها" in out
    assert "انتها" in out
    assert "می\u200cخوام" in out
    assert "کتاب\u200cها" in out
    assert "خانه\u200cای" in out


def test_glossary_parser_handles_english_and_persian_commas_and_newlines():
    raw = "میرزا بنویس، گیویا, PyQt5\nدیپ‌سیک، گیویا\n\nOllama"
    terms = parse_glossary_terms(raw)
    assert terms == ["میرزا بنویس", "گیویا", "PyQt5", "دیپ‌سیک", "Ollama"]


def test_punctuation_pass_adds_editorial_instruction():
    p_off = build_system_prompt(PERSIAN_ASR_SYSTEM_PROMPT, punctuation_pass=False)
    p_on = build_system_prompt(PERSIAN_ASR_SYSTEM_PROMPT, punctuation_pass=True)
    assert "سجاوندی" not in p_off
    assert "سجاوندی" in p_on


def test_default_srt_plus_companion_paragraphed_txt(tmp_path: Path):
    srt_in = tmp_path / "talk.raw.srt"
    srt_in.write_text(
        "1\n00:00:00,000 --> 00:00:03,000\nسلام دوستان درباره حوش مصنوعی حرف می‌زنیم.\n\n",
        encoding="utf-8",
    )
    out_dir = tmp_path / "out"

    class DummyPost(TranscriptPostProcessor):
        def process(self, segments, progress_cb=None, cancel_event=None):
            return run_proofread_loop(
                segments,
                chat_fn=lambda _s, _u, _m: "سلام دوستان درباره هوش مصنوعی حرف می‌زنیم.",
                opts=ProofreadOptions(paragraph_plain_text=True),
            )

    pipeline = TranscriptionPipeline(asr_backend=None, post_processor=DummyPost())
    artifacts = pipeline.run_file(
        source_file=srt_in,
        output_dir=out_dir,
        options=TranscriptionOptions(),
        include_timestamps=True,
        export_paragraphed_txt=True,
    )
    assert artifacts.corrected_srt is not None and artifacts.corrected_srt.is_file()
    assert artifacts.corrected_txt is not None and artifacts.corrected_txt.is_file()
    assert "هوش مصنوعی" in artifacts.corrected_srt.read_text(encoding="utf-8-sig")
    assert "هوش مصنوعی" in artifacts.corrected_txt.read_text(encoding="utf-8-sig")


def test_four_light_themes_have_distinct_backgrounds():
    bgs = set()
    for theme_id, _hex, _en, _fa in THEME_SWATCHES:
        qss = build_qss("Vazirmatn", theme_color=theme_id, theme_mode="light")
        for line in qss.splitlines():
            if "background-color: #" in line:
                bgs.add(line.strip())
                break
    assert len(bgs) == 4
