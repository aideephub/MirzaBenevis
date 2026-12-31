#!/usr/bin/env python3
# Copyright (C) 2026 MirzaBenevis Contributors
# License: GPL-3.0-or-later

"""Benchmark WER and CER for raw ASR vs. LLM-corrected Persian transcripts.

Usage:
    # Compare existing transcript files against a reference:
    python scripts/benchmark_wer_cer.py --ref ref.txt --raw out.raw.txt --corrected out.corrected.txt

    # Or run live Faster-Whisper (+ optional llama.cpp LLM) on an audio file:
    python scripts/benchmark_wer_cer.py --audio sample.mp3 --ref ref.txt \
        --asr-model-dir path/to/ct2_model --llm-model path/to/Qwen3.5-4B-Q4_K_M.gguf
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from mirzabenevis.core.subtitles import parse_srt, segments_to_txt
from mirzabenevis.core.types import TranscriptionOptions
from mirzabenevis.engines.faster_whisper_engine import FasterWhisperBackend
from mirzabenevis.engines.llama_cpp_engine import LlamaCppConfig, LlamaCppPostProcessor


def normalize_persian(text: str, strip_zwnj: bool = False) -> str:
    t = text.lstrip("\ufeff")
    t = t.replace("ي", "ی").replace("ك", "ک").replace("ة", "ه").replace("أ", "ا").replace("إ", "ا")
    t = t.translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789"))
    if strip_zwnj:
        t = t.replace("\u200c", " ")
    t = re.sub(r"[^\w\s\u200c]", " ", t, flags=re.UNICODE)
    t = re.sub(r"\s+", " ", t).strip()
    return t


def _levenshtein(seq_a: list[str], seq_b: list[str]) -> int:
    m, n = len(seq_a), len(seq_b)
    prev = list(range(n + 1))
    for i in range(1, m + 1):
        curr = [i] + [0] * n
        ai = seq_a[i - 1]
        for j in range(1, n + 1):
            cost = 0 if ai == seq_b[j - 1] else 1
            curr[j] = min(prev[j] + 1, curr[j - 1] + 1, prev[j - 1] + cost)
        prev = curr
    return prev[n]


def compute_wer(reference: str, hypothesis: str) -> float:
    ref_w = normalize_persian(reference).split()
    hyp_w = normalize_persian(hypothesis).split()
    if not ref_w:
        return 0.0 if not hyp_w else 1.0
    return _levenshtein(ref_w, hyp_w) / len(ref_w)


def compute_cer(reference: str, hypothesis: str) -> float:
    ref_c = list(normalize_persian(reference).replace(" ", ""))
    hyp_c = list(normalize_persian(hypothesis).replace(" ", ""))
    if not ref_c:
        return 0.0 if not hyp_c else 1.0
    return _levenshtein(ref_c, hyp_c) / len(ref_c)


def _read_text_or_srt(path: Path) -> str:
    raw = path.read_text(encoding="utf-8-sig")
    if path.suffix.lower() == ".srt":
        return segments_to_txt(parse_srt(raw))
    return raw


def main() -> int:
    parser = argparse.ArgumentParser(description="Compute Persian WER/CER for raw vs LLM-corrected transcripts.")
    parser.add_argument("--ref", required=True, type=Path, help="Reference ground-truth transcript (.txt or .srt)")
    parser.add_argument("--raw", type=Path, help="Existing raw ASR output (.txt or .srt)")
    parser.add_argument("--corrected", type=Path, help="Existing LLM-corrected output (.txt or .srt)")
    parser.add_argument("--audio", type=Path, help="Audio/video file to transcribe live")
    parser.add_argument("--asr-model-dir", type=Path, help="Local CTranslate2 Whisper directory")
    parser.add_argument("--llm-model", type=Path, help="Optional local GGUF model path")
    args = parser.parse_args()

    ref_text = _read_text_or_srt(args.ref)
    raw_text = ""
    corr_text = ""

    if args.audio and args.asr_model_dir:
        asr = FasterWhisperBackend(args.asr_model_dir)
        raw_segs = asr.transcribe(args.audio, TranscriptionOptions(language="fa"))
        raw_text = segments_to_txt(raw_segs)
        if args.llm_model:
            pp = LlamaCppPostProcessor(LlamaCppConfig(model_path=args.llm_model))
            res = pp.process(raw_segs)
            corr_text = segments_to_txt(res.corrected_segments)
            print(
                f"LLM Stats: changed={res.stats.changed}, unchanged={res.stats.unchanged}, "
                f"rejected_fallback={res.stats.rejected_fallback}, error_fallback={res.stats.error_fallback}"
            )
    elif args.raw:
        raw_text = _read_text_or_srt(args.raw)
        if args.corrected:
            corr_text = _read_text_or_srt(args.corrected)
    else:
        parser.error("Provide either (--raw [--corrected]) or (--audio --asr-model-dir [--llm-model]).")

    raw_wer = compute_wer(ref_text, raw_text) * 100
    raw_cer = compute_cer(ref_text, raw_text) * 100
    print(f"Raw ASR        -> WER: {raw_wer:.2f}% | CER: {raw_cer:.2f}%")

    if corr_text:
        corr_wer = compute_wer(ref_text, corr_text) * 100
        corr_cer = compute_cer(ref_text, corr_text) * 100
        delta_wer = corr_wer - raw_wer
        delta_cer = corr_cer - raw_cer
        print(f"LLM-Corrected  -> WER: {corr_wer:.2f}% ({delta_wer:+.2f}%) | CER: {corr_cer:.2f}% ({delta_cer:+.2f}%)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
