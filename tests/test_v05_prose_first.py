# Copyright (C) 2026 MirzaBenevis Contributors
# License: GPL-3.0-or-later

"""Unit tests for MirzaBenevis v0.5.0: Prose-First + Carry-Over Paragraphing + Anchor-Projected SRT."""

from __future__ import annotations

import threading
from pathlib import Path

import pytest

from mirzabenevis.core.types import SegmentStatus, TranscriptSegment
from mirzabenevis.engines.base import TranscriptionCancelledError
from mirzabenevis.engines.proofread_runner import ProofreadOptions, run_proofread_loop
from mirzabenevis.engines.prose_aligner import (
    compute_carryover_split_index,
    pick_prose_chunk_end,
    project_prose_to_segments,
    split_paragraphs,
    validate_prose_block,
)


def _seg(idx: int, start: float, end: float, text: str, uncertain: list[str] | None = None) -> TranscriptSegment:
    return TranscriptSegment(index=idx, start=start, end=end, text=text, uncertain_words=uncertain or [])


def test_project_prose_preserves_mid_sentence_srt_boundaries_and_timings() -> None:
    """Words fixed across a mid-sentence SRT break must land in their exact original cues with zero bleed-over."""
    raw = [
        _seg(1, 0.0, 2.5, "امروز می خوام درباره لایه های امیق"),
        _seg(2, 2.6, 5.1, "حوش مصنوعی با شما صحبت کنم"),
        _seg(3, 5.2, 8.0, "موضوع دوم درباره آینده برنامه نویسی هست"),
    ]
    edited_prose = (
        "امروز می‌خوام درباره لایه‌های عمیق هوش مصنوعی با شما صحبت کنم.\n\n"
        "موضوع دوم درباره آینده برنامه‌نویسی هست."
    )

    projected = project_prose_to_segments(raw, edited_prose)
    assert len(projected) == 3

    # Exact original timestamps & indices preserved
    for r, p in zip(raw, projected):
        assert p.index == r.index
        assert p.start == r.start
        assert p.end == r.end

    # Cue 1 gets عمیق (and does NOT steal هوش مصنوعی from cue 2)
    assert "عمیق" in projected[0].text
    assert "هوش" not in projected[0].text
    # Cue 2 gets هوش مصنوعی + period (and does NOT repeat عمیق)
    assert "هوش مصنوعی" in projected[1].text
    assert projected[1].text.endswith(".")
    assert "عمیق" not in projected[1].text
    # Cue 3 stays intact with period
    assert "آینده" in projected[2].text
    assert projected[2].text.endswith(".")


def test_project_prose_never_emits_empty_srt_cue_when_filler_deleted() -> None:
    raw = [
        _seg(1, 0.0, 1.0, "اممم"),
        _seg(2, 1.1, 3.0, "سلام به همه دوستان عزیز"),
    ]
    edited_prose = "سلام به همه دوستان عزیز."
    projected = project_prose_to_segments(raw, edited_prose)
    assert len(projected) == 2
    assert projected[0].text == "اممم"  # Safety net keeps cue non-empty
    assert projected[1].text == "سلام به همه دوستان عزیز."


def test_carryover_stitching_eliminates_fake_chunk_boundary_paragraph_breaks() -> None:
    """When a transcript spans 2 prose chunks, the trailing paragraph of chunk 1 carries over into chunk 2."""
    segs = [
        _seg(1, 0.0, 2.0, "پاراگراف اول جمله اول اینجاست"),
        _seg(2, 2.1, 4.0, "پاراگراف اول جمله دوم ادامه دارد"),
        _seg(3, 5.5, 7.5, "پاراگراف دوم تازه شروع شده و"),  # Starts P2 inside chunk 1
        _seg(4, 7.6, 9.5, "ادامه پاراگراف دوم در بخش بعدی است"),  # Continues P2 in chunk 2
        _seg(5, 11.0, 13.0, "پاراگراف سوم موضوع کاملاً جدید است"),
    ]

    calls: list[str] = []

    def fake_chat(_sys: str, usr: str, _mt: int) -> str:
        calls.append(usr)
        if len(calls) == 1:
            # Chunk 1 covers segs 1..3 -> returns P1 and incomplete P2
            return (
                "پاراگراف اول جمله اول اینجاست. پاراگراف اول جمله دوم ادامه دارد.\n\n"
                "پاراگراف دوم تازه شروع شده و"
            )
        # Chunk 2 receives carried-over seg 3 + segs 4..5 -> returns complete P2 and P3
        return (
            "پاراگراف دوم تازه شروع شده و ادامه پاراگراف دوم در بخش بعدی است.\n\n"
            "پاراگراف سوم موضوع کاملاً جدید است."
        )

    res = run_proofread_loop(
        segs,
        chat_fn=fake_chat,
        opts=ProofreadOptions(max_prose_chars=100, paragraph_plain_text=True),
    )

    assert len(calls) == 2
    assert len(res.corrected_segments) == 5
    paras = split_paragraphs(res.formatted_plain_text)
    assert len(paras) == 3
    # Paragraph 2 must be unified across chunk 1 & chunk 2 with ZERO duplication!
    assert "پاراگراف دوم تازه شروع شده و ادامه پاراگراف دوم در بخش بعدی است." == paras[1]
    assert res.formatted_plain_text.count("پاراگراف دوم تازه شروع شده") == 1


def test_prose_first_auto_resumes_from_hidden_checkpoint(tmp_path: Path) -> None:
    segs = [
        _seg(1, 0.0, 2.0, "بخش اول درباره امیق بودن است"),
        _seg(2, 2.1, 4.0, "بخش اول ادامه دارد"),
        _seg(3, 5.5, 7.5, "بخش دوم درباره حوش مصنوعی است"),
        _seg(4, 7.6, 9.5, "بخش دوم پایان می‌یابد"),
    ]
    ckpt = tmp_path / "prose.checkpoint.json"
    cancel = threading.Event()
    calls_run1 = 0

    def chat_run1(_sys: str, _usr: str, _mt: int) -> str:
        nonlocal calls_run1
        calls_run1 += 1
        if calls_run1 == 1:
            cancel.set()
            return "بخش اول درباره عمیق بودن است. بخش اول ادامه دارد."
        return ""

    with pytest.raises(TranscriptionCancelledError):
        run_proofread_loop(
            segs,
            chat_fn=chat_run1,
            opts=ProofreadOptions(max_prose_chars=60, checkpoint_path=ckpt),
            cancel_event=cancel,
        )
    assert ckpt.is_file()

    # Run 2 resumes without re-running finalized chunk 1 and deletes checkpoint on finish
    calls_run2 = 0

    def chat_run2(_sys: str, _usr: str, _mt: int) -> str:
        nonlocal calls_run2
        calls_run2 += 1
        return "بخش دوم درباره هوش مصنوعی است. بخش دوم پایان می‌یابد."

    res = run_proofread_loop(
        segs,
        chat_fn=chat_run2,
        opts=ProofreadOptions(max_prose_chars=60, checkpoint_path=ckpt),
    )
    assert calls_run2 == 1
    assert not ckpt.exists()
    assert len(res.corrected_segments) == 4
    assert "عمیق" in res.corrected_segments[0].text
    assert "هوش مصنوعی" in res.corrected_segments[2].text


def test_prose_block_validator_rejects_refusal_and_truncation_but_allows_punctuation() -> None:
    raw = "امروز می‌خوام درباره هوش مصنوعی و مدل‌های زبانی صحبت کنم که خیلی کاربردی هستند"
    good = "امروز می‌خوام درباره هوش مصنوعی و مدل‌های زبانی صحبت کنم، که خیلی کاربردی هستند."
    assert validate_prose_block(raw, good).accepted

    assert not validate_prose_block(raw, "I apologize, I cannot process this text.").accepted
    assert not validate_prose_block(raw, "امروز درباره هوش مصنوعی.").accepted


def test_pick_prose_chunk_end_prefers_acoustic_silence_gap() -> None:
    segs = [
        _seg(1, 0.0, 2.0, "الف " * 15),
        _seg(2, 2.1, 4.0, "ب " * 15),
        _seg(3, 6.8, 8.8, "ج " * 15),  # Big 2.8s gap before seg 3!
        _seg(4, 8.9, 10.9, "د " * 15),
    ]
    end = pick_prose_chunk_end(segs, start_idx=0, max_chars=120, min_ratio=0.5)
    assert end == 2  # Splits cleanly right at the 2.8s silence gap between seg 2 and seg 3
