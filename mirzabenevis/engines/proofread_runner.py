# Copyright (C) 2026 MirzaBenevis Contributors
# License: GPL-3.0-or-later

"""Shared proofreading runner: Prose-First + Carry-Over Paragraphing + Anchor-Projected SRT.

For same-language proofreading (e.g. Persian -> Persian):
- Joins raw segments into unbroken continuous prose (zero SRT cages, zero bleed-over).
- Splits long files at natural acoustic pauses with carry-over last-paragraph stitching so
  chunk boundaries NEVER force artificial paragraph breaks.
- Validates blocks at the prose level (eliminating per-line "fallback-galore" on smart models).
- Projects edited, punctuated words back onto the exact original Whisper SRT timestamps using
  word-level anchor alignment (difflib.SequenceMatcher).
- Supports hidden auto-resume checkpointing and live proofread ticker snippets.

For cross-language translation (``translate_mode=True``):
- Uses sentence-boundary batched proofreading with seam continuity and 1x retry.
"""

from __future__ import annotations

import hashlib
import json
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

from mirzabenevis.core.logging_setup import get_logger
from mirzabenevis.core.types import (
    PostProcessResult,
    PostProcessStats,
    SegmentDecision,
    SegmentStatus,
    TranscriptSegment,
)
from mirzabenevis.engines.base import ProgressFn, TranscriptionCancelledError
from mirzabenevis.engines.llm_guards import GuardConfig, evaluate_segment_candidate
from mirzabenevis.engines.persian_normalizer import normalize_persian_zwnj
from mirzabenevis.engines.prompts import (
    PERSIAN_ASR_SYSTEM_PROMPT,
    PERSIAN_BATCH_SYSTEM_PROMPT,
    PERSIAN_PASS1_SRT_BATCH_PROMPT,
    PERSIAN_PASS1_SRT_LEXICAL_PROMPT,
    PERSIAN_PASS2_PUNCTUATE_AND_PARAGRAPH_PROMPT,
    PERSIAN_PROSE_FIRST_SYSTEM_PROMPT,
    PERSIAN_PROSE_PROOFREAD_AND_PARAGRAPH_PROMPT,
    PERSIAN_UNCERTAIN_WORDS_SYSTEM_PROMPT,
    build_batch_user_prompt,
    build_prose_block_user_prompt,
    build_retry_user_prompt,
    build_segment_user_prompt,
    build_system_prompt,
    deterministic_paragraph_segments,
    group_segments_for_batching,
    parse_batch_response,
)
from mirzabenevis.engines.prose_aligner import (
    compute_carryover_split_index,
    pick_prose_chunk_end,
    project_prose_to_segments,
    split_paragraphs,
    transplant_punctuation_and_paragraphs,
    validate_prose_block,
)

logger = get_logger("proofread_runner")

ChatFn = Callable[[str, str, int], str]  # (system_prompt, user_prompt, max_tokens) -> cleaned text
AliveFn = Callable[[], bool]


@dataclass
class ProofreadOptions:
    guard_config: GuardConfig = GuardConfig()
    context_window: int = 2
    only_uncertain_words: bool = False
    paragraph_plain_text: bool = False
    retry_on_reject: bool = True
    punctuation_pass: bool = False
    deterministic_zwnj: bool = False
    glossary: str = ""
    output_language: str = "fa"
    translate_mode: bool = False
    use_prose_first: bool = True
    use_two_stage: bool = False
    paragraph_only: bool = False
    max_prose_chars: int = 3000
    checkpoint_path: Optional[Path] = None
    label: str = "Proofreading"


def _segments_fingerprint(segments: list[TranscriptSegment]) -> str:
    h = hashlib.sha256()
    for s in segments:
        h.update(f"{s.index}|{s.text.strip()}\n".encode("utf-8"))
    return h.hexdigest()[:24]


def _save_checkpoint(
    path: Optional[Path],
    fingerprint: str,
    corrected: list[TranscriptSegment],
    paragraphs: list[str] | None = None,
) -> None:
    if path is None:
        return
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        payload: dict = {
            "fingerprint": fingerprint,
            "corrected": [
                {"index": s.index, "start": s.start, "end": s.end, "text": s.text}
                for s in corrected
            ],
        }
        if paragraphs is not None:
            payload["paragraphs"] = paragraphs
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        tmp.replace(path)
    except Exception as exc:
        logger.debug("Checkpoint write skipped: %s", exc)


def _load_checkpoint(
    path: Optional[Path],
    fingerprint: str,
    segments: list[TranscriptSegment],
) -> tuple[list[TranscriptSegment], list[str]]:
    """Load previously proofread prefix (+ optional paragraphs) if checkpoint matches fingerprint."""
    if path is None or not path.is_file():
        return [], []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or data.get("fingerprint") != fingerprint:
            return [], []
        items = data.get("corrected")
        if not isinstance(items, list) or not items or len(items) > len(segments):
            return [], []
        restored: list[TranscriptSegment] = []
        for idx, item in enumerate(items):
            raw_seg = segments[idx]
            text = str(item.get("text", "")).strip() or raw_seg.text
            restored.append(raw_seg.clone(text))
        paras = [str(p) for p in (data.get("paragraphs") or []) if str(p).strip()]
        return restored, paras
    except Exception as exc:
        logger.debug("Checkpoint load skipped: %s", exc)
        return [], []


def _delete_checkpoint(path: Optional[Path]) -> None:
    if path is None:
        return
    try:
        if path.is_file():
            path.unlink()
    except Exception:
        pass


def _format_live_snippet(raw_text: str, final_text: str) -> str:
    clean_final = final_text.strip().replace("\n", " ")
    if len(clean_final) > 105:
        clean_final = clean_final[:102] + "…"
    if final_text.strip() != raw_text.strip():
        return f"✓ {clean_final}"
    return clean_final


def _run_prose_first_loop(
    segments: list[TranscriptSegment],
    chat_fn: ChatFn,
    opts: ProofreadOptions,
    alive_fn: Optional[AliveFn] = None,
    progress_cb: Optional[ProgressFn] = None,
    cancel_event: Optional[threading.Event] = None,
    initial_warning: str = "",
) -> PostProcessResult:
    """Prose-first proofreading + carry-over paragraphing + word-anchor SRT projection."""
    check_alive = alive_fn or (lambda: True)
    fingerprint = _segments_fingerprint(segments)

    def _maybe_zwnj(text: str) -> str:
        if opts.deterministic_zwnj and not opts.translate_mode:
            return normalize_persian_zwnj(text)
        return text

    sys_prompt = build_system_prompt(
        PERSIAN_PROSE_FIRST_SYSTEM_PROMPT,
        glossary=opts.glossary,
        output_language=opts.output_language,
        translate_mode=False,
        punctuation_pass=opts.punctuation_pass,
    )

    corrected: list[TranscriptSegment] = []
    decisions: list[SegmentDecision] = []
    all_paragraphs: list[str] = []
    stats = PostProcessStats(total=len(segments))
    warning_msg = initial_warning

    # Restore from hidden checkpoint if interrupted previously
    resumed_prefix, resumed_paras = _load_checkpoint(opts.checkpoint_path, fingerprint, segments)
    if resumed_prefix:
        logger.info(
            "Resuming prose-first proofreading from segment %d/%d",
            len(resumed_prefix),
            len(segments),
        )
        all_paragraphs.extend(resumed_paras)
        for idx, restored_seg in enumerate(resumed_prefix):
            raw_seg = segments[idx]
            changed = restored_seg.text.strip() != raw_seg.text.strip()
            if changed:
                stats.changed += 1
                st = SegmentStatus.CHANGED
            else:
                stats.unchanged += 1
                st = SegmentStatus.UNCHANGED
            decisions.append(
                SegmentDecision(
                    index=raw_seg.index,
                    start=raw_seg.start,
                    end=raw_seg.end,
                    raw_text=raw_seg.text,
                    candidate_text=restored_seg.text,
                    final_text=restored_seg.text,
                    status=st,
                    reason="resumed_from_checkpoint",
                )
            )
            corrected.append(restored_seg)
        if progress_cb:
            pct = min(70 if (is_two_stage_pass1 and opts.paragraph_plain_text) else 94, 5 + int((len(corrected) / len(segments)) * (65 if (is_two_stage_pass1 and opts.paragraph_plain_text) else 89)))
            progress_cb(pct, f"Resuming from segment {len(corrected)}/{len(segments)}...")

    cursor = len(corrected)
    n = len(segments)
    crashed = False
    max_toks = 4096 if opts.max_prose_chars >= 5000 else 3072

    while cursor < n:
        if cancel_event and cancel_event.is_set():
            _save_checkpoint(opts.checkpoint_path, fingerprint, corrected, all_paragraphs)
            raise TranscriptionCancelledError("Proofreading cancelled by user.")

        if not check_alive():
            crashed = True
            warning_msg = "LLM proofreader stopped unexpectedly mid-run; remaining segments kept as raw text."
            logger.error(warning_msg)
            rem_segs = segments[cursor:]
            for rem in rem_segs:
                ft = _maybe_zwnj(rem.text)
                corrected.append(rem.clone(ft))
                decisions.append(
                    SegmentDecision(
                        index=rem.index,
                        start=rem.start,
                        end=rem.end,
                        raw_text=rem.text,
                        candidate_text="",
                        final_text=ft,
                        status=SegmentStatus.ERROR_FALLBACK,
                        reason="server_crashed",
                    )
                )
                stats.error_fallback += 1
            all_paragraphs.extend(split_paragraphs(deterministic_paragraph_segments(rem_segs)))
            break

        end = pick_prose_chunk_end(segments, cursor, max_chars=opts.max_prose_chars)
        is_last = end >= n
        chunk_segs = segments[cursor:end]
        raw_prose = " ".join(s.text.strip() for s in chunk_segs if s.text.strip())

        # Collect low-confidence word hints if available (as a non-isolating hint list!)
        uncertain_hints: list[str] = []
        if opts.only_uncertain_words:
            for s in chunk_segs:
                uncertain_hints.extend(s.uncertain_words)

        user_prompt = build_prose_block_user_prompt(raw_prose, uncertain_hints or None)

        if progress_cb:
            pct = min(92, 5 + int((cursor / max(1, n)) * 85))
            progress_cb(pct, f"{opts.label} ({cursor + 1}–{end}/{n})...")

        cand = ""
        verdict = validate_prose_block(raw_prose, "")
        try:
            cand = chat_fn(sys_prompt, user_prompt, max_toks)
            verdict = validate_prose_block(raw_prose, cand)
            if (
                not verdict.accepted
                and opts.retry_on_reject
                and check_alive()
                and not (cancel_event and cancel_event.is_set())
            ):
                logger.info("Prose block %d-%d rejected (%s); retrying once.", cursor + 1, end, verdict.reason)
                retry_note = (
                    f"[تذکر مهم]: تلاش قبلی رد شد ({verdict.reason}). "
                    "هیچ جمله‌ای را حذف یا خلاصه نکن و کل متن زیر را کامل، با اصلاح غلط‌های شنیداری، "
                    "علائم سجاوندی و پاراگراف‌بندی طبیعی برگردان.\n\n"
                )
                cand2 = chat_fn(sys_prompt, retry_note + user_prompt, max_toks)
                verdict2 = validate_prose_block(raw_prose, cand2)
                if verdict2.accepted:
                    cand = cand2
                    verdict = verdict2
        except Exception as exc:
            if cancel_event and cancel_event.is_set():
                _save_checkpoint(opts.checkpoint_path, fingerprint, corrected, all_paragraphs)
                raise TranscriptionCancelledError("Proofreading cancelled by user.") from exc
            logger.warning("Prose block %d-%d error: %s", cursor + 1, end, exc)
            verdict = validate_prose_block(raw_prose, "")
            cand = ""

        if verdict.accepted:
            paras = split_paragraphs(cand)
            if not paras:
                paras = [cand.strip()]

            if not is_last and len(paras) > 1:
                split_count = compute_carryover_split_index(chunk_segs, paras)
                if split_count < len(chunk_segs):
                    final_paras = paras[:-1]
                    final_segs_raw = chunk_segs[:split_count]
                else:
                    final_paras = paras
                    final_segs_raw = chunk_segs
            else:
                final_paras = paras
                final_segs_raw = chunk_segs

            if opts.deterministic_zwnj:
                final_paras = [normalize_persian_zwnj(p) for p in final_paras]

            all_paragraphs.extend(final_paras)
            final_prose = " ".join(final_paras)
            projected = project_prose_to_segments(final_segs_raw, final_prose)

            for raw_seg, proj_seg in zip(final_segs_raw, projected):
                ft = _maybe_zwnj(proj_seg.text)
                changed = ft.strip() != raw_seg.text.strip()
                if changed:
                    stats.changed += 1
                    st = SegmentStatus.CHANGED
                else:
                    stats.unchanged += 1
                    st = SegmentStatus.UNCHANGED
                decisions.append(
                    SegmentDecision(
                        index=raw_seg.index,
                        start=raw_seg.start,
                        end=raw_seg.end,
                        raw_text=raw_seg.text,
                        candidate_text=ft,
                        final_text=ft,
                        status=st,
                        reason="ok",
                    )
                )
                corrected.append(raw_seg.clone(ft))

            cursor += len(final_segs_raw)
        else:
            # Block fallback: keep raw segments for this chunk without crashing the run
            fb_paras = split_paragraphs(deterministic_paragraph_segments(chunk_segs))
            all_paragraphs.extend(fb_paras)
            for raw_seg in chunk_segs:
                ft = _maybe_zwnj(raw_seg.text)
                stats.rejected_fallback += 1
                decisions.append(
                    SegmentDecision(
                        index=raw_seg.index,
                        start=raw_seg.start,
                        end=raw_seg.end,
                        raw_text=raw_seg.text,
                        candidate_text=cand[:200] if cand else "",
                        final_text=ft,
                        status=SegmentStatus.REJECTED_FALLBACK,
                        reason=verdict.reason,
                    )
                )
                corrected.append(raw_seg.clone(ft))
            cursor = end

        _save_checkpoint(opts.checkpoint_path, fingerprint, corrected, all_paragraphs)

        if progress_cb and corrected:
            pct = min(98, 5 + int((len(corrected) / max(1, n)) * 93))
            last_raw = segments[len(corrected) - 1].text
            snip = _format_live_snippet(last_raw, corrected[-1].text)
            progress_cb(pct, f"{opts.label} ({len(corrected)}/{n})... | {snip}")

    formatted_plain = "\n\n".join(p for p in all_paragraphs if p.strip()) + ("\n" if all_paragraphs else "")

    if not crashed:
        _delete_checkpoint(opts.checkpoint_path)

    if progress_cb:
        progress_cb(100, "Proofreading complete.")

    return PostProcessResult(
        raw_segments=segments,
        corrected_segments=corrected,
        decisions=decisions,
        stats=stats,
        used_llm=True,
        warning_message=warning_msg,
        formatted_plain_text=formatted_plain,
    )


def _format_continuous_prose(
    segments: list[TranscriptSegment],
    chat_fn: ChatFn,
    opts: ProofreadOptions,
    progress_cb: Optional[ProgressFn],
    cancel_event: Optional[threading.Event],
) -> str:
    """Continuous-prose paragraphing used for cross-language translation or legacy batch mode."""
    chunks: list[list[TranscriptSegment]] = []
    cur: list[TranscriptSegment] = []
    chars = 0
    for seg in segments:
        t = seg.text.strip()
        if not t:
            continue
        if cur and (chars + len(t) > 1500 or len(cur) >= 24):
            chunks.append(cur)
            cur = []
            chars = 0
        cur.append(seg)
        chars += len(t) + 1
    if cur:
        chunks.append(cur)

    sys_p = build_system_prompt(
        PERSIAN_PROSE_PROOFREAD_AND_PARAGRAPH_PROMPT,
        glossary=opts.glossary,
        output_language=opts.output_language,
        translate_mode=opts.translate_mode,
        punctuation_pass=opts.punctuation_pass,
    )

    out_blocks: list[str] = []
    for idx, ch in enumerate(chunks, start=1):
        if cancel_event and cancel_event.is_set():
            raise TranscriptionCancelledError("Proofreading cancelled by user.")
        if progress_cb:
            progress_cb(
                min(98, 94 + int((idx / max(1, len(chunks))) * 5)),
                f"Formatting paragraphs ({idx}/{len(chunks)})...",
            )
        raw_joined = " ".join(s.text.strip() for s in ch)
        user_p = f"[متن برای پاراگراف‌بندی و ویرایش روان]:\n{raw_joined}"
        try:
            cand = chat_fn(sys_p, user_p, 2048)
            ratio = len(cand) / max(1, len(raw_joined))
            min_r, max_r = (0.30, 3.00) if opts.translate_mode else (0.75, 1.30)
            if cand and min_r <= ratio <= max_r:
                block = cand.strip()
                if opts.deterministic_zwnj and not opts.translate_mode:
                    block = "\n\n".join(
                        normalize_persian_zwnj(p) for p in block.split("\n\n") if p.strip()
                    )
                out_blocks.append(block)
            else:
                out_blocks.append(deterministic_paragraph_segments(ch).strip())
        except Exception as exc:
            logger.warning("Prose paragraph chunk %d failed (%s); using fallback.", idx, exc)
            out_blocks.append(deterministic_paragraph_segments(ch).strip())

    return "\n\n".join(b for b in out_blocks if b) + "\n"


def _run_pass2_punctuate_and_paragraph(
    segments: list[TranscriptSegment],
    chat_fn: ChatFn,
    opts: ProofreadOptions,
    alive_fn: Optional[AliveFn] = None,
    progress_cb: Optional[ProgressFn] = None,
    cancel_event: Optional[threading.Event] = None,
    pct_start: int = 70,
    pct_end: int = 99,
) -> str:
    """Pass 2 (v0.6.0): Continuous-prose punctuation & paragraphing with carry-over stitching and verbatim word transplant."""
    if not segments:
        return ""

    check_alive = alive_fn or (lambda: True)
    sys_prompt = build_system_prompt(
        PERSIAN_PASS2_PUNCTUATE_AND_PARAGRAPH_PROMPT,
        glossary=opts.glossary,
        output_language=opts.output_language,
        translate_mode=False,
        punctuation_pass=opts.punctuation_pass,
    )

    all_paragraphs: list[str] = []
    cursor = 0
    n = len(segments)
    chunk_chars = max(3500, opts.max_prose_chars)
    max_toks = 4096 if chunk_chars >= 4500 else 3072

    while cursor < n:
        if cancel_event and cancel_event.is_set():
            raise TranscriptionCancelledError("Proofreading cancelled by user.")

        if not check_alive():
            rem_segs = segments[cursor:]
            all_paragraphs.extend(split_paragraphs(deterministic_paragraph_segments(rem_segs)))
            break

        end = pick_prose_chunk_end(segments, cursor, max_chars=chunk_chars)
        is_last = end >= n
        chunk_segs = segments[cursor:end]
        raw_buffer = " ".join(s.text.strip() for s in chunk_segs if s.text.strip())
        if not raw_buffer:
            cursor = end
            continue

        if progress_cb:
            span = max(1, pct_end - pct_start)
            pct = min(pct_end, pct_start + int((cursor / max(1, n)) * span))
            progress_cb(pct, f"Pass 2 — Punctuating & paragraphing ({cursor + 1}–{end}/{n})...")

        user_prompt = f"[متن پیوسته برای نشانه‌گذاری و پاراگراف‌بندی]:\n{raw_buffer}"
        cand = ""
        verdict = validate_prose_block(raw_buffer, "")
        try:
            cand = chat_fn(sys_prompt, user_prompt, max_toks)
            verdict = validate_prose_block(raw_buffer, cand)
            if (
                not verdict.accepted
                and opts.retry_on_reject
                and check_alive()
                and not (cancel_event and cancel_event.is_set())
            ):
                logger.info("Pass 2 chunk %d-%d rejected (%s); retrying once.", cursor + 1, end, verdict.reason)
                retry_note = (
                    f"[تذکر مهم]: تلاش قبلی رد شد ({verdict.reason}). "
                    "هیچ کلمه‌ای را حذف، خلاصه یا تغییر نده؛ فقط نقطه، ویرگول و خط خالی بین پاراگراف‌ها اضافه کن.\n\n"
                )
                cand2 = chat_fn(sys_prompt, retry_note + user_prompt, max_toks)
                verdict2 = validate_prose_block(raw_buffer, cand2)
                if verdict2.accepted:
                    cand = cand2
                    verdict = verdict2
        except Exception as exc:
            if cancel_event and cancel_event.is_set():
                raise TranscriptionCancelledError("Proofreading cancelled by user.") from exc
            logger.warning("Pass 2 chunk %d-%d error: %s", cursor + 1, end, exc)
            verdict = validate_prose_block(raw_buffer, "")
            cand = ""

        if verdict.accepted:
            # Transplant ONLY punctuation & paragraph breaks onto exact Pass-1 words (zero tone drift!)
            transplanted = transplant_punctuation_and_paragraphs(raw_buffer, cand)
            paras = split_paragraphs(transplanted)
            if not paras:
                paras = [raw_buffer]

            if not is_last and len(paras) > 1:
                split_count = compute_carryover_split_index(chunk_segs, paras)
                if split_count < len(chunk_segs):
                    final_paras = paras[:-1]
                    advance = split_count
                else:
                    final_paras = paras
                    advance = len(chunk_segs)
            else:
                final_paras = paras
                advance = len(chunk_segs)

            all_paragraphs.extend(final_paras)
            cursor += advance
        else:
            all_paragraphs.extend(split_paragraphs(deterministic_paragraph_segments(chunk_segs)))
            cursor = end

    return "\n\n".join(p for p in all_paragraphs if p.strip()) + ("\n" if all_paragraphs else "")


def run_proofread_loop(
    segments: list[TranscriptSegment],
    chat_fn: ChatFn,
    opts: ProofreadOptions,
    alive_fn: Optional[AliveFn] = None,
    progress_cb: Optional[ProgressFn] = None,
    cancel_event: Optional[threading.Event] = None,
    initial_warning: str = "",
) -> PostProcessResult:
    """Execute proofreading: Prose-First by default for same-language, batched for cross-language translation."""
    if not segments:
        return PostProcessResult(raw_segments=[], corrected_segments=[], used_llm=True)

    # Pass-2-only regeneration (e.g., after user edits diffs in Diff Viewer)
    if opts.paragraph_only:
        corrected = [s.clone() for s in segments]
        decisions = [
            SegmentDecision(
                index=s.index,
                start=s.start,
                end=s.end,
                raw_text=s.text,
                candidate_text=s.text,
                final_text=s.text,
                status=SegmentStatus.UNCHANGED,
                reason="pass2_only",
            )
            for s in segments
        ]
        stats = PostProcessStats(total=len(segments), unchanged=len(segments))
        formatted_plain = _run_pass2_punctuate_and_paragraph(
            corrected,
            chat_fn=chat_fn,
            opts=opts,
            alive_fn=alive_fn,
            progress_cb=progress_cb,
            cancel_event=cancel_event,
            pct_start=5,
            pct_end=98,
        )
        if progress_cb:
            progress_cb(100, "Punctuation & paragraphing complete.")
        return PostProcessResult(
            raw_segments=segments,
            corrected_segments=corrected,
            decisions=decisions,
            stats=stats,
            used_llm=True,
            warning_message=initial_warning,
            formatted_plain_text=formatted_plain,
        )

    # Legacy v0.5 Prose-First single-pass path (when use_two_stage=False and use_prose_first=True)
    if opts.use_prose_first and not opts.use_two_stage and not opts.translate_mode:
        return _run_prose_first_loop(
            segments=segments,
            chat_fn=chat_fn,
            opts=opts,
            alive_fn=alive_fn,
            progress_cb=progress_cb,
            cancel_event=cancel_event,
            initial_warning=initial_warning,
        )

    # v0.6.0 Two-Stage Decoupled Pass 1 (SRT-Safe Lexical + ZWNJ) OR Cross-Language Batched Path
    check_alive = alive_fn or (lambda: True)
    guard_cfg = opts.guard_config
    has_word_confidences = any(bool(s.uncertain_words) for s in segments)
    effective_only_uncertain = opts.only_uncertain_words and has_word_confidences and not opts.translate_mode
    is_two_stage_pass1 = opts.use_two_stage and not opts.translate_mode

    batch_sys_prompt = build_system_prompt(
        PERSIAN_PASS1_SRT_BATCH_PROMPT if is_two_stage_pass1 else PERSIAN_BATCH_SYSTEM_PROMPT,
        glossary=opts.glossary,
        output_language=opts.output_language,
        translate_mode=opts.translate_mode,
        punctuation_pass=False if is_two_stage_pass1 else opts.punctuation_pass,
    )
    single_sys_prompt = build_system_prompt(
        PERSIAN_PASS1_SRT_LEXICAL_PROMPT if is_two_stage_pass1 else PERSIAN_ASR_SYSTEM_PROMPT,
        glossary=opts.glossary,
        output_language=opts.output_language,
        translate_mode=opts.translate_mode,
        punctuation_pass=False if is_two_stage_pass1 else opts.punctuation_pass,
    )
    uncertain_sys_prompt = build_system_prompt(
        PERSIAN_UNCERTAIN_WORDS_SYSTEM_PROMPT,
        glossary=opts.glossary,
        output_language=opts.output_language,
        translate_mode=opts.translate_mode,
        punctuation_pass=opts.punctuation_pass,
    )

    fingerprint = _segments_fingerprint(segments)
    corrected: list[TranscriptSegment] = []
    decisions: list[SegmentDecision] = []
    stats = PostProcessStats(total=len(segments))
    warning_msg = initial_warning

    resumed_prefix, _ = _load_checkpoint(opts.checkpoint_path, fingerprint, segments)
    resume_count = len(resumed_prefix)
    if resume_count > 0:
        logger.info("Resuming proofreading from checkpoint at segment %d/%d", resume_count, len(segments))
        for idx, restored_seg in enumerate(resumed_prefix):
            raw_seg = segments[idx]
            changed = restored_seg.text.strip() != raw_seg.text.strip()
            if changed:
                stats.changed += 1
                st = SegmentStatus.CHANGED
            else:
                stats.unchanged += 1
                st = SegmentStatus.UNCHANGED
            decisions.append(
                SegmentDecision(
                    index=raw_seg.index,
                    start=raw_seg.start,
                    end=raw_seg.end,
                    raw_text=raw_seg.text,
                    candidate_text=restored_seg.text,
                    final_text=restored_seg.text,
                    status=st,
                    reason="resumed_from_checkpoint",
                )
            )
            corrected.append(restored_seg)
        if progress_cb:
            pct = min(94, 5 + int((resume_count / len(segments)) * 89))
            progress_cb(pct, f"Resuming from segment {resume_count}/{len(segments)}...")

    batches = group_segments_for_batching(segments)

    def _maybe_zwnj(text: str) -> str:
        if opts.deterministic_zwnj and not opts.translate_mode:
            return normalize_persian_zwnj(text)
        return text

    def _accept_or_retry_single(seg_idx: int, initial_candidate: str) -> None:
        seg = segments[seg_idx]
        verdict = evaluate_segment_candidate(seg.text, initial_candidate, guard_cfg)

        if (
            not verdict.accepted
            and opts.retry_on_reject
            and check_alive()
            and not (cancel_event and cancel_event.is_set())
            and verdict.reason.startswith(("length_ratio", "edit_distance", "digits_changed"))
        ):
            prev_ctx = " ".join(
                s.text.strip() for s in corrected[max(0, seg_idx - opts.context_window) : seg_idx]
            )
            next_ctx = " ".join(
                s.text.strip() for s in segments[seg_idx + 1 : seg_idx + 1 + opts.context_window]
            )
            retry_prompt = build_retry_user_prompt(
                raw_text=seg.text,
                previous_candidate=initial_candidate,
                rejection_reason=verdict.reason,
                prev_context=prev_ctx,
                next_context=next_ctx,
            )
            try:
                retry_cand = chat_fn(single_sys_prompt, retry_prompt, 1024)
                retry_verdict = evaluate_segment_candidate(seg.text, retry_cand, guard_cfg)
                if retry_verdict.accepted:
                    verdict = retry_verdict
                    initial_candidate = retry_cand
            except Exception as exc:
                logger.warning("Retry failed for seg #%d: %s", seg.index, exc)

        if verdict.accepted:
            final_text = _maybe_zwnj(verdict.cleaned_text)
            if final_text.strip() != seg.text.strip():
                status = SegmentStatus.CHANGED
                stats.changed += 1
            else:
                status = SegmentStatus.UNCHANGED
                stats.unchanged += 1
            decisions.append(
                SegmentDecision(
                    index=seg.index,
                    start=seg.start,
                    end=seg.end,
                    raw_text=seg.text,
                    candidate_text=initial_candidate,
                    final_text=final_text,
                    status=status,
                    reason="ok",
                )
            )
            corrected.append(seg.clone(final_text))
        else:
            fallback_text = _maybe_zwnj(seg.text)
            stats.rejected_fallback += 1
            decisions.append(
                SegmentDecision(
                    index=seg.index,
                    start=seg.start,
                    end=seg.end,
                    raw_text=seg.text,
                    candidate_text=initial_candidate,
                    final_text=fallback_text,
                    status=SegmentStatus.REJECTED_FALLBACK,
                    reason=verdict.reason,
                )
            )
            corrected.append(seg.clone(fallback_text))

    def _run_single_segment(seg_idx: int) -> None:
        seg = segments[seg_idx]
        if effective_only_uncertain and not seg.uncertain_words:
            final_text = _maybe_zwnj(seg.text)
            if final_text.strip() != seg.text.strip():
                stats.changed += 1
                st = SegmentStatus.CHANGED
            else:
                stats.unchanged += 1
                st = SegmentStatus.UNCHANGED
            decisions.append(
                SegmentDecision(
                    index=seg.index,
                    start=seg.start,
                    end=seg.end,
                    raw_text=seg.text,
                    candidate_text=final_text,
                    final_text=final_text,
                    status=st,
                    reason="confident_skip",
                )
            )
            corrected.append(seg.clone(final_text))
            return

        sys_p = (
            uncertain_sys_prompt
            if (effective_only_uncertain and seg.uncertain_words)
            else single_sys_prompt
        )
        usr_p = build_segment_user_prompt(
            segments,
            seg_idx,
            corrected_so_far=corrected,
            context_window=opts.context_window,
            only_uncertain_words=effective_only_uncertain,
        )
        try:
            cand = chat_fn(sys_p, usr_p, 1024)
            _accept_or_retry_single(seg_idx, cand)
        except Exception as exc:
            if cancel_event and cancel_event.is_set():
                raise TranscriptionCancelledError("Proofreading cancelled by user.") from exc
            logger.warning("LLM segment %d error: %s", seg.index, exc)
            stats.error_fallback += 1
            decisions.append(
                SegmentDecision(
                    index=seg.index,
                    start=seg.start,
                    end=seg.end,
                    raw_text=seg.text,
                    candidate_text="",
                    final_text=seg.text,
                    status=SegmentStatus.ERROR_FALLBACK,
                    reason=f"llm_error: {type(exc).__name__}",
                )
            )
            corrected.append(seg.clone())

    crashed = False
    for batch in batches:
        if cancel_event and cancel_event.is_set():
            _save_checkpoint(opts.checkpoint_path, fingerprint, corrected)
            raise TranscriptionCancelledError("Proofreading cancelled by user.")

        pending_batch = [idx for idx in batch if idx >= len(corrected)]
        if not pending_batch:
            continue

        if not check_alive():
            crashed = True
            warning_msg = "LLM proofreader stopped unexpectedly mid-run; remaining segments kept as raw text."
            logger.error(warning_msg)
            for rem_idx in range(len(corrected), len(segments)):
                rem = segments[rem_idx]
                corrected.append(rem.clone())
                decisions.append(
                    SegmentDecision(
                        index=rem.index,
                        start=rem.start,
                        end=rem.end,
                        raw_text=rem.text,
                        candidate_text="",
                        final_text=rem.text,
                        status=SegmentStatus.ERROR_FALLBACK,
                        reason="server_crashed",
                    )
                )
                stats.error_fallback += 1
            break

        if effective_only_uncertain:
            if not any(segments[idx].uncertain_words for idx in pending_batch):
                for idx in pending_batch:
                    _run_single_segment(idx)
                if progress_cb and corrected:
                    pct = min(70 if (is_two_stage_pass1 and opts.paragraph_plain_text) else 94, 5 + int((len(corrected) / len(segments)) * (65 if (is_two_stage_pass1 and opts.paragraph_plain_text) else 89)))
                    snip = _format_live_snippet(segments[pending_batch[-1]].text, corrected[-1].text)
                    progress_cb(pct, f"{opts.label} ({len(corrected)}/{len(segments)})... | {snip}")
                continue

        if len(pending_batch) == 1 or effective_only_uncertain:
            for seg_idx in pending_batch:
                if cancel_event and cancel_event.is_set():
                    _save_checkpoint(opts.checkpoint_path, fingerprint, corrected)
                    raise TranscriptionCancelledError("Proofreading cancelled by user.")
                _run_single_segment(seg_idx)
        else:
            batch_prompt = build_batch_user_prompt(
                segments,
                pending_batch,
                corrected_so_far=corrected,
                context_window=opts.context_window,
                only_uncertain_words=effective_only_uncertain,
            )
            parsed: dict[int, str] | None = None
            try:
                raw_resp = chat_fn(batch_sys_prompt, batch_prompt, 2048)
                parsed = parse_batch_response(raw_resp, len(pending_batch))
            except Exception as exc:
                if cancel_event and cancel_event.is_set():
                    _save_checkpoint(opts.checkpoint_path, fingerprint, corrected)
                    raise TranscriptionCancelledError("Proofreading cancelled by user.") from exc
                logger.warning("Batch LLM call failed (%s); falling back to single-segment mode.", exc)

            if parsed is not None:
                for pos, seg_idx in enumerate(pending_batch, start=1):
                    _accept_or_retry_single(seg_idx, parsed[pos])
            else:
                for seg_idx in pending_batch:
                    if cancel_event and cancel_event.is_set():
                        _save_checkpoint(opts.checkpoint_path, fingerprint, corrected)
                        raise TranscriptionCancelledError("Proofreading cancelled by user.")
                    _run_single_segment(seg_idx)

        if len(corrected) % 20 < len(pending_batch):
            _save_checkpoint(opts.checkpoint_path, fingerprint, corrected)

        if progress_cb and corrected:
            pct = min(70 if (is_two_stage_pass1 and opts.paragraph_plain_text) else 94, 5 + int((len(corrected) / len(segments)) * (65 if (is_two_stage_pass1 and opts.paragraph_plain_text) else 89)))
            last_idx = pending_batch[-1]
            snip = _format_live_snippet(segments[last_idx].text, corrected[-1].text)
            progress_cb(pct, f"{opts.label} ({len(corrected)}/{len(segments)})... | {snip}")

    formatted_plain = ""
    if opts.paragraph_plain_text and not crashed:
        if is_two_stage_pass1:
            formatted_plain = _run_pass2_punctuate_and_paragraph(
                corrected,
                chat_fn=chat_fn,
                opts=opts,
                alive_fn=alive_fn,
                progress_cb=progress_cb,
                cancel_event=cancel_event,
                pct_start=72,
                pct_end=98,
            )
        else:
            formatted_plain = _format_continuous_prose(
                corrected, chat_fn, opts, progress_cb, cancel_event
            )
    elif opts.paragraph_plain_text:
        formatted_plain = deterministic_paragraph_segments(corrected)

    if not crashed:
        _delete_checkpoint(opts.checkpoint_path)

    if progress_cb:
        progress_cb(100, "Proofreading complete.")

    return PostProcessResult(
        raw_segments=segments,
        corrected_segments=corrected,
        decisions=decisions,
        stats=stats,
        used_llm=True,
        warning_message=warning_msg,
        formatted_plain_text=formatted_plain,
    )
