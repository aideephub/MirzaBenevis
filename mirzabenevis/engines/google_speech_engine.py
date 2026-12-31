# Copyright (C) 2026 MirzaBenevis Contributors
# License: GPL-3.0-or-later

"""Optional online Google Speech backend (OFF by default).

Replaces upstream Autosub's heavy google-api-python-client + audioop dependency
with a lean ffmpeg + requests implementation that respects cancellation and
cleans up all temporary files reliably.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import threading
import wave
from pathlib import Path
from typing import Optional

import requests

from mirzabenevis.core.logging_setup import get_logger
from mirzabenevis.core.paths import get_bundled_binary
from mirzabenevis.core.subtitles import managed_temp_dir
from mirzabenevis.core.types import TranscriptionOptions, TranscriptSegment
from mirzabenevis.engines.base import (
    ProgressFn,
    TranscriptionBackend,
    TranscriptionCancelledError,
)

logger = get_logger("google_speech_engine")

# Legacy Chromium Speech v2 endpoint retained from upstream pyTranscriber/Autosub
_GOOGLE_SPEECH_KEY = "AIzaSyBOti4mM-6x9WDnZIjIeyEU21OpBXqWBgw"
_GOOGLE_SPEECH_URL = (
    "https://www.google.com/speech-api/v2/recognize?client=chromium&lang={lang}&key={key}"
)


def _find_ffmpeg() -> str:
    bundled = get_bundled_binary("ffmpeg")
    if bundled:
        return str(bundled)
    found = shutil.which("ffmpeg")
    if found:
        return found
    raise FileNotFoundError("FFmpeg not found. Please bundle ffmpeg.exe or install FFmpeg.")


def _subprocess_kwargs() -> dict:
    kw: dict = {"stdout": subprocess.PIPE, "stderr": subprocess.PIPE}
    if os.name == "nt":
        kw["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return kw


class GoogleSpeechBackend(TranscriptionBackend):
    """Opt-in online speech recognizer sending short FLAC chunks to Google Speech."""

    def __init__(self, chunk_seconds: float = 25.0) -> None:
        self.chunk_seconds = chunk_seconds

    def transcribe(
        self,
        media_path: Path,
        options: TranscriptionOptions,
        progress_cb: Optional[ProgressFn] = None,
        cancel_event: Optional[threading.Event] = None,
    ) -> list[TranscriptSegment]:
        ffmpeg = _find_ffmpeg()
        lang = (options.language or "fa").strip() or "fa"

        with managed_temp_dir("mirzabenevis_gspeech_") as tmp_dir:
            wav_path = tmp_dir / "audio_16k.wav"
            if progress_cb:
                progress_cb(5, "Extracting audio...")

            cmd = [
                ffmpeg,
                "-y",
                "-i",
                str(media_path),
                "-ac",
                "1",
                "-ar",
                "16000",
                "-vn",
                str(wav_path),
            ]
            proc = subprocess.run(cmd, **_subprocess_kwargs())
            if proc.returncode != 0 or not wav_path.is_file():
                raise RuntimeError("FFmpeg failed to extract audio from the selected file.")

            with wave.open(str(wav_path), "rb") as wf:
                duration = wf.getnframes() / float(wf.getframerate() or 16000)

            chunks: list[tuple[float, float]] = []
            t = 0.0
            while t < duration:
                end = min(duration, t + self.chunk_seconds)
                if end - t >= 0.4:
                    chunks.append((t, end))
                t = end

            results: list[TranscriptSegment] = []
            url = _GOOGLE_SPEECH_URL.format(lang=lang, key=_GOOGLE_SPEECH_KEY)

            for i, (start, end) in enumerate(chunks):
                if cancel_event and cancel_event.is_set():
                    raise TranscriptionCancelledError("Cancelled by user.")

                flac_path = tmp_dir / f"chunk_{i}.flac"
                c_cmd = [
                    ffmpeg,
                    "-y",
                    "-ss",
                    f"{start:.3f}",
                    "-t",
                    f"{(end - start):.3f}",
                    "-i",
                    str(wav_path),
                    "-ac",
                    "1",
                    "-ar",
                    "16000",
                    str(flac_path),
                ]
                subprocess.run(c_cmd, **_subprocess_kwargs())
                if not flac_path.is_file():
                    continue

                data = flac_path.read_bytes()
                text = self._recognize_flac(url, data)
                if text:
                    results.append(
                        TranscriptSegment(
                            index=len(results) + 1,
                            start=start,
                            end=end,
                            text=text,
                        )
                    )

                if progress_cb and chunks:
                    pct = min(98, 10 + int(((i + 1) / len(chunks)) * 88))
                    progress_cb(pct, f"Online recognition ({i + 1}/{len(chunks)})...")

            if progress_cb:
                progress_cb(100, f"Transcription complete ({len(results)} segments)")
            return results

    def _recognize_flac(self, url: str, data: bytes) -> str:
        headers = {
            "Content-Type": "audio/x-flac; rate=16000",
            "User-Agent": "MirzaBenevis/0.1.0",
        }
        for _ in range(3):
            try:
                resp = requests.post(url, data=data, headers=headers, timeout=20)
                if resp.status_code != 200:
                    continue
                for line in resp.text.splitlines():
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        obj = json.loads(line)
                        res = obj.get("result") or []
                        if res and res[0].get("alternative"):
                            transcript = res[0]["alternative"][0].get("transcript", "").strip()
                            if transcript:
                                return transcript
                    except json.JSONDecodeError:
                        continue
                return ""
            except requests.RequestException as exc:
                logger.warning("Google Speech request error: %s", exc)
        return ""
