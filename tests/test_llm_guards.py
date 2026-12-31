# Copyright (C) 2026 MirzaBenevis Contributors
# License: GPL-3.0-or-later

from mirzabenevis.engines.llm_guards import (
    GuardConfig,
    compute_word_diff,
    evaluate_segment_candidate,
    extract_numbers,
    persian_script_ratio,
)


def test_accepts_clean_persian_spelling_and_half_space_fix():
    raw = "من می خواهم كتاب را فردا بخوانم"
    cand = "من می‌خواهم کتاب را فردا بخوانم."
    verdict = evaluate_segment_candidate(raw, cand)
    assert verdict.accepted is True
    assert verdict.cleaned_text == cand


def test_rejects_empty_output():
    raw = "سلام به همه دوستان عزیز"
    verdict = evaluate_segment_candidate(raw, "   ")
    assert verdict.accepted is False
    assert verdict.reason == "empty_output"
    assert verdict.cleaned_text == raw


def test_rejects_english_and_persian_refusals():
    raw = "این حرف خیلی زشت بود و نباید می‌گفت"
    v_en = evaluate_segment_candidate(raw, "I cannot process this text as an AI language model.")
    assert v_en.accepted is False
    assert v_en.reason == "refusal_or_boilerplate"

    v_fa = evaluate_segment_candidate(raw, "متاسفم، به عنوان یک هوش مصنوعی نمی‌توانم این متن را اصلاح کنم.")
    assert v_fa.accepted is False
    assert v_fa.reason == "refusal_or_boilerplate"


def test_rejects_length_truncation_or_expansion():
    raw = "امروز درباره مدل‌های تبدیل گفتار به متن فارسی صحبت می‌کنیم و کیفیت آن‌ها را بررسی می‌کنیم."
    short = "امروز صحبت می‌کنیم."
    v_short = evaluate_segment_candidate(raw, short)
    assert v_short.accepted is False
    assert "length_ratio" in v_short.reason

    long_cand = raw + " همچنین در ادامه به موضوعات بسیار زیادی از جمله تاریخچه هوش مصنوعی می‌پردازیم."
    v_long = evaluate_segment_candidate(raw, long_cand)
    assert v_long.accepted is False
    assert "length_ratio" in v_long.reason


def test_rejects_non_persian_translation_of_persian_input():
    raw = "سلام دوستان امروز هوا خیلی خوب است"
    cand = "Hello friends today the weather is very nice"
    verdict = evaluate_segment_candidate(raw, cand)
    assert verdict.accepted is False
    assert "non_persian_output" in verdict.reason


def test_rejects_changed_digits_and_accepts_persian_digit_style():
    raw = "سال 1404 تعداد 25 نفر شرکت کردند"
    cand_ok = "سال ۱۴۰۴ تعداد ۲۵ نفر شرکت کردند."
    assert evaluate_segment_candidate(raw, cand_ok).accepted is True

    cand_bad = "سال ۱۴۰۵ تعداد ۲۵ نفر شرکت کردند."
    verdict = evaluate_segment_candidate(raw, cand_bad)
    assert verdict.accepted is False
    assert "digits_changed" in verdict.reason


def test_rejects_high_word_edit_distance():
    raw = "هوا امروز آفتابی و گرم است و باران نمی‌بارد"
    cand = "ماشین دیروز خراب و کند بود و روشن نمی‌شد"
    verdict = evaluate_segment_candidate(raw, cand, GuardConfig(max_word_edit_ratio=0.45))
    assert verdict.accepted is False
    assert "edit_distance" in verdict.reason


def test_word_diff_highlights_changes():
    diff = compute_word_diff("من می روم", "من می‌روم")
    ops = [op for op, _ in diff]
    assert "equal" in ops
    assert "delete" in ops
    assert "insert" in ops


def test_helpers():
    assert extract_numbers("شماره ۱۴۰۴ و 42") == ["1404", "42"]
    assert persian_script_ratio("سلام دنیا") > 0.9


def test_accepts_short_segment_with_multiple_phonetic_asr_fixes():
    raw = "لایه‌های امیق حوش مصنوعی"
    cand = "لایه‌های عمیق هوش مصنوعی"
    verdict = evaluate_segment_candidate(raw, cand)
    assert verdict.accepted is True
    assert verdict.cleaned_text == cand
