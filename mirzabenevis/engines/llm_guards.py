# Copyright (C) 2026 MirzaBenevis Contributors
# License: GPL-3.0-or-later

"""Safety guards and diff helpers for Persian LLM ASR proofreading.

Every LLM-corrected segment is verified before acceptance. If any guard fails,
the pipeline can run a targeted retry or fall back to raw ASR text and record the exact reason.
"""

from __future__ import annotations

import difflib
import re
from dataclasses import dataclass

# Refusal / AI boilerplate patterns (English & Persian)
_REFUSAL_PATTERNS: tuple[re.Pattern[str], ...] = tuple(
    re.compile(p, re.IGNORECASE)
    for p in (
        r"\bi cannot\b",
        r"\bi can'?t\b",
        r"\bas an ai\b",
        r"\bi apologize\b",
        r"\bi'?m sorry\b",
        r"\bcontent policy\b",
        r"\binappropriate content\b",
        r"\bhere is the corrected\b",
        r"\bcorrected text\s*:",
        r"به عنوان یک هوش مصنوعی",
        r"به‌عنوان یک هوش مصنوعی",
        r"متاسفم.*نمی‌توانم",
        r"متأسفم.*نمی‌توانم",
        r"متاسفانه.*نمی‌توانم",
        r"نمی‌توانم این متن را",
        r"نمی‌توانم به این درخواست",
        r"متن اصلاح‌شده\s*:",
        r"متن اصلاح شده\s*:",
    )
)

_PERSIAN_CHAR_RE = re.compile(r"[\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF]")
_LETTER_CHAR_RE = re.compile(r"[^\W\d_]", re.UNICODE)
_DIGIT_TRANSLATION = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
_NUMBER_TOKEN_RE = re.compile(r"\d+(?:[.,:/-]\d+)*")
_LATIN_PROPER_TOKEN_RE = re.compile(r"\b[A-Za-z][A-Za-z0-9._+-]{2,}\b")


@dataclass(frozen=True)
class GuardConfig:
    min_length_ratio: float = 0.78
    max_length_ratio: float = 1.28
    max_word_edit_ratio: float = 0.45
    min_persian_script_ratio: float = 0.50
    short_segment_char_slack: int = 12
    allow_cross_language: bool = False


@dataclass(frozen=True)
class GuardVerdict:
    accepted: bool
    reason: str = ""
    cleaned_text: str = ""


def normalize_digits(text: str) -> str:
    return text.translate(_DIGIT_TRANSLATION)


def extract_numbers(text: str) -> list[str]:
    return _NUMBER_TOKEN_RE.findall(normalize_digits(text))


def extract_latin_tokens(text: str) -> list[str]:
    return [tok.lower() for tok in _LATIN_PROPER_TOKEN_RE.findall(text)]


def persian_script_ratio(text: str) -> float:
    letters = _LETTER_CHAR_RE.findall(text)
    if not letters:
        return 1.0
    fa_chars = _PERSIAN_CHAR_RE.findall(text)
    return len(fa_chars) / len(letters)


def _normalize_for_word_distance(text: str) -> list[str]:
    t = text.replace("ي", "ی").replace("ك", "ک").replace("\u200c", " ")
    t = normalize_digits(t)
    t = re.sub(r"[^\w\s]", " ", t, flags=re.UNICODE)
    return [w for w in t.split() if w]


def word_levenshtein_ratio(raw: str, candidate: str) -> float:
    a = _normalize_for_word_distance(raw)
    b = _normalize_for_word_distance(candidate)
    if not a and not b:
        return 0.0
    if not a or not b:
        return 1.0

    m, n = len(a), len(b)
    prev = list(range(n + 1))
    for i in range(1, m + 1):
        curr = [i] + [0] * n
        ai = a[i - 1]
        for j in range(1, n + 1):
            cost = 0 if ai == b[j - 1] else 1
            curr[j] = min(prev[j] + 1, curr[j - 1] + 1, prev[j - 1] + cost)
        prev = curr
    return prev[n] / max(m, n)


def strip_llm_wrappers(text: str) -> str:
    """Remove accidental surrounding quotes or markdown fences without altering content."""
    s = text.strip()
    if s.startswith("```") and s.endswith("```"):
        lines = s.splitlines()
        if len(lines) >= 2:
            s = "\n".join(lines[1:-1]).strip()
    if len(s) >= 2 and ((s[0] == '"' and s[-1] == '"') or (s[0] == "«" and s[-1] == "»")):
        s = s[1:-1].strip()
    s = re.sub(r"\s*\n+\s*", " ", s).strip()
    return s


def evaluate_segment_candidate(
    raw_text: str,
    candidate_text: str,
    cfg: GuardConfig | None = None,
) -> GuardVerdict:
    """Validate an LLM-corrected segment against all safety guards."""
    cfg = cfg or GuardConfig()
    raw = raw_text.strip()
    cand = strip_llm_wrappers(candidate_text)

    if not raw:
        return GuardVerdict(accepted=False, reason="empty_raw", cleaned_text=raw)

    # 1. Empty output check
    if not cand:
        return GuardVerdict(accepted=False, reason="empty_output", cleaned_text=raw)

    # 2. Refusal / AI boilerplate check
    for pat in _REFUSAL_PATTERNS:
        if pat.search(cand) and not pat.search(raw):
            return GuardVerdict(accepted=False, reason="refusal_or_boilerplate", cleaned_text=raw)

    # If intentionally translating across languages, only enforce empty/refusal/extreme length bounds
    if cfg.allow_cross_language:
        ratio = len(cand) / max(1, len(raw))
        if ratio < 0.30 or ratio > 3.00:
            return GuardVerdict(
                accepted=False,
                reason=f"length_ratio_out_of_bounds ({ratio:.2f})",
                cleaned_text=raw,
            )
        return GuardVerdict(accepted=True, reason="ok", cleaned_text=cand)

    # 3. Script consistency: if input was mostly Persian, output must remain mostly Persian
    raw_fa = persian_script_ratio(raw)
    cand_fa = persian_script_ratio(cand)
    if raw_fa >= 0.70 and cand_fa < cfg.min_persian_script_ratio:
        return GuardVerdict(
            accepted=False,
            reason=f"non_persian_output ({cand_fa:.2f})",
            cleaned_text=raw,
        )

    # 4. Length-aware bounds check:
    # For short segments (< 60 chars), allow a small fixed character slack (±short_segment_char_slack)
    # so adding punctuation/ZWNJ or fixing a misheard word doesn't trip percentage bounds.
    raw_len = len(raw)
    cand_len = len(cand)
    ratio = cand_len / max(1, raw_len)
    min_r = cfg.min_length_ratio if raw_len > 12 else min(0.60, cfg.min_length_ratio)
    max_r = cfg.max_length_ratio if raw_len > 12 else max(1.50, cfg.max_length_ratio)
    within_ratio = (min_r <= ratio <= max_r)
    within_short_slack = (
        raw_len < 60
        and abs(cand_len - raw_len) <= cfg.short_segment_char_slack
        and ratio >= 0.60
    )
    if not (within_ratio or within_short_slack):
        return GuardVerdict(
            accepted=False,
            reason=f"length_ratio_out_of_bounds ({ratio:.2f})",
            cleaned_text=raw,
        )

    # 5. Digit preservation check
    raw_nums = extract_numbers(raw)
    cand_nums = extract_numbers(cand)
    if raw_nums != cand_nums:
        return GuardVerdict(
            accepted=False,
            reason=f"digits_changed ({raw_nums} -> {cand_nums})",
            cleaned_text=raw,
        )

    # 6. Latin/English named token preservation check
    raw_latin = extract_latin_tokens(raw)
    cand_latin = extract_latin_tokens(cand)
    if raw_latin and set(raw_latin) != set(cand_latin):
        if len(raw_latin) != len(cand_latin):
            return GuardVerdict(
                accepted=False,
                reason=f"named_tokens_changed ({raw_latin} -> {cand_latin})",
                cleaned_text=raw,
            )

    # 7. Word-level edit distance check
    word_count = len(_normalize_for_word_distance(raw))
    max_ed = max(cfg.max_word_edit_ratio, 0.75) if word_count <= 5 else cfg.max_word_edit_ratio
    edit_ratio = word_levenshtein_ratio(raw, cand)
    if edit_ratio > max_ed:
        return GuardVerdict(
            accepted=False,
            reason=f"edit_distance_too_high ({edit_ratio:.2f})",
            cleaned_text=raw,
        )

    return GuardVerdict(accepted=True, reason="ok", cleaned_text=cand)


def compute_word_diff(raw: str, corrected: str) -> list[tuple[str, str]]:
    """Return list of (op, text) where op is 'equal', 'delete', or 'insert' for UI highlighting."""
    a = raw.split()
    b = corrected.split()
    matcher = difflib.SequenceMatcher(a=a, b=b)
    parts: list[tuple[str, str]] = []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            parts.append(("equal", " ".join(a[i1:i2])))
        elif tag == "delete":
            parts.append(("delete", " ".join(a[i1:i2])))
        elif tag == "insert":
            parts.append(("insert", " ".join(b[j1:j2])))
        elif tag == "replace":
            parts.append(("delete", " ".join(a[i1:i2])))
            parts.append(("insert", " ".join(b[j1:j2])))
    return parts
