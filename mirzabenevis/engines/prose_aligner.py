# Copyright (C) 2026 MirzaBenevis Contributors
# License: GPL-3.0-or-later

"""Prose-first chunking, carry-over paragraph stitching, and word-anchor SRT timestamp projection.

Allows LLMs to proofread, punctuate, and paragraph unbroken continuous speech prose (zero SRT
line cages, zero cross-cue bleed-over, zero forced chunk-boundary paragraph breaks), then
projects the edited words back onto the exact original Whisper SRT timestamps using
word-level sequence alignment.
"""

from __future__ import annotations

import difflib
import re
from dataclasses import dataclass

from mirzabenevis.core.types import TranscriptSegment
from mirzabenevis.engines.llm_guards import (
    _REFUSAL_PATTERNS,
    normalize_digits,
    persian_script_ratio,
)

_PUNCT_STRIP_RE = re.compile(r"[^\w\u0600-\u06FF]", re.UNICODE)
_SENTENCE_END_CHARS = (".", "؟", "!", "…", "?")


def _norm_token(tok: str) -> str:
    """Normalize a token for word-anchor alignment (ignores punctuation, ZWNJ, Arabic yeh/kaf)."""
    t = tok.replace("ي", "ی").replace("ك", "ک").replace("ة", "ه").replace("\u200c", "")
    t = normalize_digits(t)
    t = _PUNCT_STRIP_RE.sub("", t).lower().strip()
    return t


def pick_prose_chunk_end(
    segments: list[TranscriptSegment],
    start_idx: int,
    max_chars: int = 3000,
    min_ratio: float = 0.65,
) -> int:
    """Choose the best exclusive end index for a prose chunk starting at ``start_idx``.

    If all remaining segments fit within ``max_chars``, returns ``len(segments)``.
    Otherwise, searches between ``min_ratio * max_chars`` and ``max_chars`` for the
    largest acoustic silence gap (or sentence-ending punctuation) so chunks split at
    natural speech pauses.
    """
    n = len(segments)
    if start_idx >= n:
        return n

    chars = 0
    hard_end = start_idx
    min_chars = int(max_chars * min_ratio)
    candidates: list[tuple[float, int]] = []  # (score, end_idx_exclusive)

    for i in range(start_idx, n):
        txt = (segments[i].text or "").strip()
        chars += len(txt) + 1
        hard_end = i + 1

        if chars >= min_chars and i + 1 < n:
            gap = max(0.0, segments[i + 1].start - segments[i].end)
            ends_sent = 0.6 if (txt and txt[-1] in _SENTENCE_END_CHARS) else 0.0
            candidates.append((gap + ends_sent, i + 1))

        if chars >= max_chars:
            break

    if hard_end >= n:
        return n

    if candidates:
        # Prefer the largest silence/sentence score; tie-break by later index
        best_end = max(candidates, key=lambda pair: (pair[0], pair[1]))[1]
        return max(start_idx + 1, best_end)

    return max(start_idx + 1, hard_end)


def split_paragraphs(prose: str) -> list[str]:
    """Split LLM prose into clean non-empty paragraphs."""
    normalized = (prose or "").replace("\r\n", "\n").strip()
    if not normalized:
        return []
    blocks = re.split(r"\n\s*\n+", normalized)
    return [" ".join(b.split()).strip() for b in blocks if b.strip()]


def project_prose_to_segments(
    raw_segments: list[TranscriptSegment],
    edited_prose: str,
) -> list[TranscriptSegment]:
    """Project edited prose words back onto ``raw_segments`` preserving exact original timings.

    Uses word-level SequenceMatcher on normalized anchor words so:
    - Unchanged words (~90% of Givia output) pin directly to their exact original SRT cue
      (bringing their newly added punctuation with them).
    - Fixed misheard words slot into the exact cue of the raw word(s) they replaced.
    - No cue is ever left blank or dropped; all original start/end timestamps stay intact.
    """
    if not raw_segments:
        return []

    raw_tokens: list[tuple[int, str, str]] = []  # (seg_local_idx, raw_word, norm_word)
    for seg_i, seg in enumerate(raw_segments):
        for w in (seg.text or "").split():
            raw_tokens.append((seg_i, w, _norm_token(w)))

    edit_words = [w for w in (edited_prose or "").split() if w.strip()]
    if not raw_tokens or not edit_words:
        return [s.clone() for s in raw_segments]

    edit_norms = [_norm_token(w) for w in edit_words]
    raw_norms = [t[2] for t in raw_tokens]

    buckets: list[list[str]] = [[] for _ in raw_segments]
    matcher = difflib.SequenceMatcher(None, raw_norms, edit_norms, autojunk=False)

    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            for k in range(i2 - i1):
                seg_i = raw_tokens[i1 + k][0]
                buckets[seg_i].append(edit_words[j1 + k])
        elif tag == "replace":
            r_slice = raw_tokens[i1:i2]
            e_slice = edit_words[j1:j2]
            unique_segs = {t[0] for t in r_slice}
            if len(unique_segs) == 1:
                only_seg = r_slice[0][0]
                buckets[only_seg].extend(e_slice)
            else:
                # Character-level alignment across the replace span so ZWNJ merges & phonetic fixes
                # map each edited word to the exact raw segment whose characters it overlaps most.
                raw_chars: list[str] = []
                raw_char_seg: list[int] = []
                for idx_r, (seg_i, _rw, nw) in enumerate(r_slice):
                    if idx_r > 0:
                        raw_chars.append(" ")
                        raw_char_seg.append(seg_i)
                    tok_s = nw or _rw
                    for ch in tok_s:
                        raw_chars.append(ch)
                        raw_char_seg.append(seg_i)
                raw_str = "".join(raw_chars)

                edit_chars: list[str] = []
                edit_word_spans: list[tuple[int, int]] = []
                for idx_e, ew in enumerate(e_slice):
                    if idx_e > 0:
                        edit_chars.append(" ")
                    s_pos = len(edit_chars)
                    tok_e = _norm_token(ew) or ew
                    for ch in tok_e:
                        edit_chars.append(ch)
                    edit_word_spans.append((s_pos, len(edit_chars)))
                edit_str = "".join(edit_chars)

                # Map each edit character position to a raw character position via char SequenceMatcher
                cm = difflib.SequenceMatcher(None, raw_str, edit_str, autojunk=False)
                edit_char_to_seg: list[int | None] = [None] * len(edit_str)
                for ctag, ci1, ci2, cj1, cj2 in cm.get_opcodes():
                    if ctag == "equal":
                        for ck in range(ci2 - ci1):
                            edit_char_to_seg[cj1 + ck] = raw_char_seg[ci1 + ck]
                    elif ctag == "replace" and ci2 > ci1:
                        for ck in range(cj2 - cj1):
                            r_cpos = ci1 + min(ci2 - ci1 - 1, int((ck * (ci2 - ci1)) / max(1, cj2 - cj1)))
                            edit_char_to_seg[cj1 + ck] = raw_char_seg[r_cpos]
                    elif ctag == "insert":
                        fallback_seg = raw_char_seg[min(len(raw_char_seg) - 1, max(0, ci1 - 1))]
                        for ck in range(cj1, cj2):
                            edit_char_to_seg[ck] = fallback_seg

                for idx_e, (s_pos, e_pos) in enumerate(edit_word_spans):
                    votes: dict[int, int] = {}
                    for cpos in range(s_pos, e_pos):
                        sg = edit_char_to_seg[cpos]
                        if sg is not None:
                            votes[sg] = votes.get(sg, 0) + 1
                    if votes:
                        best_seg = max(votes.items(), key=lambda kv: (kv[1], -kv[0]))[0]
                    else:
                        r_pos = min(len(r_slice) - 1, int((idx_e * len(r_slice)) / max(1, len(e_slice))))
                        best_seg = r_slice[r_pos][0]
                    buckets[best_seg].append(e_slice[idx_e])
        elif tag == "insert":
            # Attach inserted words to the preceding anchor's segment (or first segment at start)
            target_seg = raw_tokens[i1 - 1][0] if i1 > 0 else raw_tokens[0][0]
            for k in range(j1, j2):
                buckets[target_seg].append(edit_words[k])
        # "delete": omitted intentionally (stutter/filler removed by editor)

    projected: list[TranscriptSegment] = []
    for seg_i, seg in enumerate(raw_segments):
        text = " ".join(buckets[seg_i]).strip()
        if not text:
            # Safety net: never emit an empty SRT cue
            text = seg.text
        projected.append(seg.clone(text))

    return projected


def compute_carryover_split_index(
    chunk_segments: list[TranscriptSegment],
    paragraphs: list[str],
) -> int:
    """Given a multi-paragraph edited chunk, return how many leading segments belong to finalized paragraphs.

    All paragraphs except the last (``paragraphs[:-1]``) are finalized; the raw segments
    corresponding to ``paragraphs[-1]`` are carried over into the next chunk so chunk
    boundaries NEVER force a fake paragraph break.

    Returns ``len(chunk_segments)`` if there is only 1 paragraph or if carryover would
    prevent forward progress.
    """
    n = len(chunk_segments)
    if len(paragraphs) <= 1 or n <= 2:
        return n

    finalized_prose = " ".join(paragraphs[:-1])
    finalized_word_count = len(finalized_prose.split())
    full_prose = " ".join(paragraphs)
    full_word_count = max(1, len(full_prose.split()))

    # Align full prose to find the exact raw segment where the last paragraph begins
    raw_tokens: list[tuple[int, str]] = []
    for seg_i, seg in enumerate(chunk_segments):
        for w in (seg.text or "").split():
            raw_tokens.append((seg_i, _norm_token(w)))

    edit_words = full_prose.split()
    edit_norms = [_norm_token(w) for w in edit_words]
    raw_norms = [t[1] for t in raw_tokens]

    if not raw_tokens or not edit_norms:
        return n

    matcher = difflib.SequenceMatcher(None, raw_norms, edit_norms, autojunk=False)
    split_seg: int | None = None
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if j1 <= finalized_word_count < j2:
            if tag == "equal":
                r_pos = i1 + (finalized_word_count - j1)
            elif tag == "replace":
                r_len = max(1, i2 - i1)
                e_len = max(1, j2 - j1)
                r_pos = i1 + min(r_len - 1, int(((finalized_word_count - j1) * r_len) / e_len))
            else:
                r_pos = min(len(raw_tokens) - 1, max(0, i1))
            split_seg = raw_tokens[min(len(raw_tokens) - 1, max(0, r_pos))][0]
            break

    if split_seg is None:
        # Proportional fallback
        split_seg = int((finalized_word_count / full_word_count) * n)

    # Guarantee strict forward progress (at least 1 segment finalized, at least 1 carried over)
    if split_seg <= 0 or split_seg >= n:
        return n
    return split_seg


@dataclass(frozen=True)
class ProseBlockVerdict:
    accepted: bool
    reason: str = "ok"


def validate_prose_block(raw_prose: str, edited_prose: str) -> ProseBlockVerdict:
    """Block-level sanity check for a proofread prose chunk (no per-6-word-line false rejections)."""
    raw = (raw_prose or "").strip()
    cand = (edited_prose or "").strip()

    if not cand:
        return ProseBlockVerdict(accepted=False, reason="empty_output")

    for pat in _REFUSAL_PATTERNS:
        if pat.search(cand) and not pat.search(raw):
            return ProseBlockVerdict(accepted=False, reason="refusal_or_boilerplate")

    raw_fa = persian_script_ratio(raw)
    cand_fa = persian_script_ratio(cand)
    if raw_fa >= 0.65 and cand_fa < 0.50:
        return ProseBlockVerdict(accepted=False, reason=f"script_mismatch ({cand_fa:.2f})")

    ratio = len(cand) / max(1, len(raw))
    if ratio < 0.72 or ratio > 1.35:
        return ProseBlockVerdict(accepted=False, reason=f"block_length_ratio ({ratio:.2f})")

    return ProseBlockVerdict(accepted=True, reason="ok")
_LEAD_PUNCT_RE = re.compile(r'^([«"\'(\[\{]+)')
_TRAIL_PUNCT_RE = re.compile(r'([\.،؛:!؟\?…»"\'\)\]\},]+)$')


def _split_word_punct(word: str) -> tuple[str, str, str]:
    """Return (leading_punct, core_word, trailing_punct)."""
    lead = ""
    trail = ""
    core = word
    m_lead = _LEAD_PUNCT_RE.match(core)
    if m_lead:
        lead = m_lead.group(1)
        core = core[len(lead):]
    m_trail = _TRAIL_PUNCT_RE.search(core)
    if m_trail:
        trail = m_trail.group(1)
        core = core[: len(core) - len(trail)]
    return lead, core, trail


def transplant_punctuation_and_paragraphs(
    source_prose: str,
    llm_punctuated_prose: str,
) -> str:
    """Keep 100% of Pass-1 words verbatim while transplanting ONLY punctuation & paragraph breaks from Pass 2.

    Guarantees zero tone drift, zero verb formalization, and zero dropped words even on small 4B LLMs.
    """
    src_words = [w for w in (source_prose or "").split() if w.strip()]
    if not src_words:
        return ""
    llm_paras = split_paragraphs(llm_punctuated_prose)
    if not llm_paras:
        return " ".join(src_words)

    # Flatten LLM words while remembering leading/trailing punctuation and paragraph-end flags
    llm_tokens: list[tuple[str, str, str, bool]] = []  # (norm, lead_p, trail_p, para_end)
    for p_idx, para in enumerate(llm_paras):
        p_words = [w for w in para.split() if w.strip()]
        is_last_para = p_idx == len(llm_paras) - 1
        for w_idx, w in enumerate(p_words):
            lead, _core, trail = _split_word_punct(w)
            para_end = (not is_last_para) and (w_idx == len(p_words) - 1)
            llm_tokens.append((_norm_token(w), lead, trail, para_end))

    if not llm_tokens:
        return " ".join(src_words)

    src_norms = [_norm_token(w) for w in src_words]
    llm_norms = [t[0] for t in llm_tokens]

    # Pre-split source words so we don't duplicate existing punctuation
    out_words = list(src_words)
    para_break_after: list[bool] = [False] * len(src_words)

    def _apply_lead(idx: int, lead: str) -> None:
        if not lead:
            return
        cur_lead, cur_core, cur_trail = _split_word_punct(out_words[idx])
        if not cur_lead:
            out_words[idx] = f"{lead}{cur_core}{cur_trail}"

    def _apply_trail(idx: int, trail: str) -> None:
        if not trail:
            return
        cur_lead, cur_core, cur_trail = _split_word_punct(out_words[idx])
        # Prefer LLM punctuation at word end (replaces weak/missing ASR punctuation cleanly)
        out_words[idx] = f"{cur_lead}{cur_core}{trail}"

    matcher = difflib.SequenceMatcher(None, src_norms, llm_norms, autojunk=False)
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            for k in range(i2 - i1):
                _norm, lead, trail, p_end = llm_tokens[j1 + k]
                _apply_lead(i1 + k, lead)
                _apply_trail(i1 + k, trail)
                if p_end:
                    para_break_after[i1 + k] = True
        elif tag == "replace":
            # Keep ALL exact Pass-1 words; only transplant outer punctuation and any paragraph break
            if j2 > j1 and i2 > i1:
                _apply_lead(i1, llm_tokens[j1][1])
                _apply_trail(i2 - 1, llm_tokens[j2 - 1][2])
                if any(llm_tokens[j][3] for j in range(j1, j2)):
                    para_break_after[i2 - 1] = True
        elif tag == "insert":
            # Ignore hallucinated words, but preserve paragraph break if LLM placed one here
            if i1 > 0 and any(llm_tokens[j][3] for j in range(j1, j2)):
                para_break_after[i1 - 1] = True
        # "delete": keep Pass-1 words untouched!

    # Reassemble paragraphs
    paragraphs: list[str] = []
    cur_para: list[str] = []
    for idx, w in enumerate(out_words):
        cur_para.append(w)
        if para_break_after[idx]:
            paragraphs.append(" ".join(cur_para).strip())
            cur_para = []
    if cur_para:
        paragraphs.append(" ".join(cur_para).strip())

    return "\n\n".join(p for p in paragraphs if p)
