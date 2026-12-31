# Copyright (C) 2026 MirzaBenevis Contributors
# License: GPL-3.0-or-later

"""Isolated subprocess worker for Faster-Whisper (CTranslate2) with live segment preview and auto-language."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from mirzabenevis.core.hardware import register_windows_cuda_dll_dirs
from mirzabenevis.core.model_manager import enforce_offline_env


def _emit(event: dict) -> None:
    sys.stdout.write(json.dumps(event, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def run_worker(request_path: Path) -> int:
    enforce_offline_env(offline=True)
    register_windows_cuda_dll_dirs()

    req = json.loads(request_path.read_text(encoding="utf-8"))
    model_dir = req["model_dir"]
    media_path = req["media_path"]
    device = req["device"]
    compute_type = req["compute_type"]
    raw_lang = (req.get("language") or "auto").strip().lower()
    language = None if raw_lang in ("", "auto") else raw_lang
    task = (req.get("task") or "transcribe").strip().lower()
    if task not in ("transcribe", "translate"):
        task = "transcribe"
    beam_size = int(req.get("beam_size", 5))
    vad_filter = bool(req.get("vad_filter", True))
    initial_prompt = (req.get("initial_prompt") or "").strip()
    word_timestamps = bool(req.get("word_timestamps", False))
    uncertain_threshold = float(req.get("uncertain_word_threshold", 0.70))
    output_json = Path(req["output_json"])

    _emit({"type": "progress", "pct": 2, "msg": f"Loading model ({device.upper()})..."})

    # Compatibility shim: faster-whisper 1.2.1 passes metadata_errors="ignore"
    # which PyAV 19+ removed from av.open().
    try:
        import inspect
        import av  # type: ignore

        if "metadata_errors" not in inspect.signature(av.open).parameters:
            _orig_av_open = av.open

            def _compat_av_open(*args, **kwargs):
                kwargs.pop("metadata_errors", None)
                return _orig_av_open(*args, **kwargs)

            av.open = _compat_av_open
    except Exception:
        pass

    from faster_whisper import WhisperModel  # type: ignore

    model = WhisperModel(
        str(model_dir),
        device=device,
        compute_type=compute_type,
        local_files_only=True,
    )

    _emit({"type": "progress", "pct": 5, "msg": "Transcribing audio..."})

    kwargs: dict = {
        "language": language,
        "task": task,
        "beam_size": beam_size,
        "vad_filter": vad_filter,
        "condition_on_previous_text": True,
        "word_timestamps": word_timestamps,
    }
    if vad_filter:
        kwargs["vad_parameters"] = {"min_silence_duration_ms": 500}
    if initial_prompt:
        kwargs["initial_prompt"] = initial_prompt

    segments_iter, info = model.transcribe(str(media_path), **kwargs)
    duration = float(getattr(info, "duration", 0.0) or 0.0)
    detected_lang = getattr(info, "language", "") or ""
    if detected_lang:
        _emit({"type": "progress", "pct": 6, "msg": f"Detected language: {detected_lang} — transcribing..."})

    results: list[dict] = []
    for seg in segments_iter:
        text = (seg.text or "").strip()
        if not text:
            continue
        uncertain: list[str] = []
        if word_timestamps and getattr(seg, "words", None):
            for w in seg.words:
                wtxt = (getattr(w, "word", "") or "").strip()
                prob = float(getattr(w, "probability", 1.0) or 1.0)
                if wtxt and prob < uncertain_threshold:
                    uncertain.append(wtxt)
        results.append(
            {
                "index": len(results) + 1,
                "start": float(seg.start),
                "end": float(seg.end),
                "text": text,
                "uncertain_words": uncertain,
            }
        )
        pct = 50
        if duration > 0:
            pct = min(98, max(6, int((float(seg.end) / duration) * 95) + 3))
        _emit({
            "type": "progress",
            "pct": pct,
            "msg": f"Transcribing ({len(results)} segments) | {text[:90]}",
        })

    output_json.write_text(json.dumps(results, ensure_ascii=False), encoding="utf-8")
    _emit({"type": "progress", "pct": 100, "msg": f"Transcription complete ({len(results)} segments)"})
    return 0


def main(argv: list[str] | None = None) -> int:
    args = argv if argv is not None else sys.argv[1:]
    if not args:
        sys.stderr.write("Usage: asr_worker <request.json>\n")
        return 2
    try:
        return run_worker(Path(args[0]))
    except Exception as exc:
        _emit({"type": "error", "msg": str(exc)})
        sys.stderr.write(f"ASR worker error: {exc}\n")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
