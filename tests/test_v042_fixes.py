# Copyright (C) 2026 MirzaBenevis Contributors
# License: GPL-3.0-or-later

"""Regression tests for MirzaBenevis v0.4.2 (v0.4.0 LLM logic + non-LLM fixes)."""

from __future__ import annotations

import ast
from pathlib import Path

from mirzabenevis.core.types import TranscriptSegment
from mirzabenevis.engines.prompts import deterministic_paragraph_segments
from mirzabenevis.engines.proofread_runner import ProofreadOptions, run_proofread_loop


def test_package_metadata_exports_match_all_ui_imports() -> None:
    import mirzabenevis

    for py_file in Path("mirzabenevis").rglob("*.py"):
        tree = ast.parse(py_file.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module == "mirzabenevis":
                for alias in node.names:
                    assert hasattr(mirzabenevis, alias.name), (
                        f"{py_file} imports missing symbol {alias.name!r} from mirzabenevis"
                    )


def test_only_uncertain_auto_bypasses_when_srt_has_no_word_confidences() -> None:
    segs = [
        TranscriptSegment(index=1, start=0.0, end=2.0, text="این یک تست امیق است"),
        TranscriptSegment(index=2, start=2.1, end=4.0, text="درباره حوش مصنوعی"),
    ]

    def fake_chat(sys_p: str, usr_p: str, max_tok: int) -> str:
        return "[1] این یک تست عمیق است\n[2] درباره هوش مصنوعی"

    res = run_proofread_loop(
        segs,
        chat_fn=fake_chat,
        opts=ProofreadOptions(only_uncertain_words=True, use_prose_first=False),
    )
    assert res.stats.changed == 2
    assert res.corrected_segments[0].text == "این یک تست عمیق است"


def test_deterministic_paragraphing_breaks_long_unpunctuated_persian_text() -> None:
    segs = [
        TranscriptSegment(
            index=i,
            start=float(i * 3),
            end=float(i * 3 + 2.8),
            text="امروز می‌خوام درباره یه موضوع خیلی مهم باهاتون صحبت کنم که تو کار روزمره به درد می‌خوره",
        )
        for i in range(1, 20)
    ]
    out = deterministic_paragraph_segments(segs)
    paragraphs = [p for p in out.strip().split("\n\n") if p.strip()]
    assert len(paragraphs) >= 3
