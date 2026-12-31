# Copyright (C) 2026 MirzaBenevis Contributors
# License: GPL-3.0-or-later

"""Tests for v0.7.2 external AI proofreading copy prompts, Result Bar helpers, and bundled app icon."""

from __future__ import annotations

from pathlib import Path

from PIL import Image

from mirzabenevis import APP_VERSION
from mirzabenevis.core.paths import get_app_icon_path
from mirzabenevis.core.types import OutputArtifacts
from mirzabenevis.engines.prompts import (
    EXTERNAL_AI_LONG_TEXT_CHAR_THRESHOLD,
    build_external_ai_srt_prompt,
    build_external_ai_txt_prompt,
)
from mirzabenevis.i18n.strings import STRINGS, Translator


def test_version_is_072() -> None:
    assert APP_VERSION == "0.7.6"


def test_external_ai_txt_prompt_structure_and_glossary() -> None:
    sample = "سلام به همه دوستان، امروز درباره حوش مصنوعی صحبت می‌کنیم."
    out = build_external_ai_txt_prompt(sample, glossary="میرزا بنویس، هوش مصنوعی")

    assert sample in out
    assert "ویراستار حرفه‌ای" in out
    assert "وفاداری" in out
    assert "میرزا بنویس" in out
    assert "هوش مصنوعی" in out
    assert "--- متن برای ویرایش ---" in out


def test_external_ai_txt_prompt_without_glossary() -> None:
    sample = "یک جمله کوتاه فارسی."
    out = build_external_ai_txt_prompt(sample)
    assert sample in out
    assert "واژه‌نامه اختصاصی" not in out


def test_external_ai_srt_prompt_protects_timestamps_and_lengths() -> None:
    sample_srt = (
        "1\n"
        "00:00:00,000 --> 00:00:03,200\n"
        "سلام به لایه‌های امیق حوش مصنوعی.\n\n"
        "2\n"
        "00:00:03,200 --> 00:00:06,500\n"
        "امروز می‌خوام در مورد این موظوع صحبت کنم.\n"
    )
    out = build_external_ai_srt_prompt(sample_srt, glossary="لایه‌های عمیق هوش مصنوعی")

    assert sample_srt.strip() in out
    assert "00:00:00,000 --> 00:00:00,000" in out
    assert "تعداد کل بلوک‌ها" in out
    assert "طول متن هر بلوک" in out
    assert "لایه‌های عمیق هوش مصنوعی" in out
    assert "--- زیرنویس SRT برای ویرایش ---" in out


def test_long_text_threshold_sane() -> None:
    assert EXTERNAL_AI_LONG_TEXT_CHAR_THRESHOLD == 12_000


def test_copy_for_ai_i18n_keys_complete() -> None:
    required = (
        "bismillah_header",
        "copy_for_ai_btn",
        "copy_for_ai_tooltip",
        "copy_for_ai_txt_action",
        "copy_for_ai_srt_action",
        "copied_ai_txt_ok",
        "copied_ai_srt_ok",
        "copied_ai_long_tip",
    )
    for key in required:
        assert key in STRINGS, f"Missing i18n key: {key}"
        assert STRINGS[key].get("fa"), f"Missing FA string for {key}"
        assert STRINGS[key].get("en"), f"Missing EN string for {key}"

    tr_fa = Translator("fa")
    tr_en = Translator("en")
    assert "15,000" in tr_fa.t("copied_ai_long_tip", chars=15000)
    assert "15,000" in tr_en.t("copied_ai_long_tip", chars=15000)


def test_app_icon_assets_exist_and_have_transparent_corners() -> None:
    png = get_app_icon_path(prefer_ico=False)
    ico = get_app_icon_path(prefer_ico=True)
    assert png is not None and png.is_file() and png.suffix == ".png"
    assert ico is not None and ico.is_file() and ico.suffix == ".ico"

    with Image.open(png) as im:
        assert im.mode == "RGBA"
        assert im.size == (512, 512)
        # Corners must be transparent (no black corner triangles)
        assert im.getpixel((0, 0))[3] == 0
        assert im.getpixel((511, 0))[3] == 0
        assert im.getpixel((0, 511))[3] == 0
        assert im.getpixel((511, 511))[3] == 0
        # Center must be opaque
        assert im.getpixel((256, 256))[3] == 255


def test_artifact_file_resolution_prefers_corrected_and_respects_missing(tmp_path: Path) -> None:
    raw_srt = tmp_path / "sample.raw.srt"
    corr_srt = tmp_path / "sample.corrected.srt"
    raw_txt = tmp_path / "sample.raw.txt"
    raw_srt.write_text("1\n00:00:00,000 --> 00:00:01,000\nسلام\n", encoding="utf-8")
    corr_srt.write_text("1\n00:00:00,000 --> 00:00:01,000\nسلام!\n", encoding="utf-8")

    from mirzabenevis.engines.prompts import resolve_artifact_file

    art_srt_only = OutputArtifacts(
        source_file=tmp_path / "sample.mp3",
        raw_srt=raw_srt,
        corrected_srt=corr_srt,
        raw_txt=None,
    )
    assert resolve_artifact_file(art_srt_only, "srt") == corr_srt
    assert resolve_artifact_file(art_srt_only, "txt") is None

    raw_txt.write_text("سلام\n", encoding="utf-8")
    art_both = OutputArtifacts(
        source_file=tmp_path / "sample.mp3",
        raw_srt=raw_srt,
        raw_txt=raw_txt,
    )
    assert resolve_artifact_file(art_both, "srt") == raw_srt
    assert resolve_artifact_file(art_both, "txt") == raw_txt
