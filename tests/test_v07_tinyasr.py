# Copyright (C) 2026 MirzaBenevis Contributors
# License: GPL-3.0-or-later

"""Tests for v0.7.0 TinyASR integration, bundled model auto-detection, and lean defaults."""

from __future__ import annotations

import gzip
import json
import struct
from pathlib import Path

from mirzabenevis.core.config import AppConfig
from mirzabenevis.core.model_manager import InstallState, ModelManager
from mirzabenevis.core.model_registry import ASR_MODELS, ModelKind, get_model_by_id
from mirzabenevis.core.types import TranscriptionOptions
from mirzabenevis.engines.pipeline import TranscriptionPipeline
from mirzabenevis.engines.tinyasr_engine import (
    TinyAsrBackend,
    find_tinyasr_files,
    words_to_paragraphed_text,
    words_to_transcript_segments,
)


def test_tinyasr_is_first_default_asr_model_and_lean_config_defaults():
    assert ASR_MODELS[0].id == "tinyasr-persian-en"
    assert ASR_MODELS[0].kind == ModelKind.ASR_TINYASR
    assert ASR_MODELS[0].recommended is True
    assert ASR_MODELS[0].license_id == "GPL-3.0-or-later"
    assert "models/fa.tzf.gz" in ASR_MODELS[0].allow_patterns
    assert "models/silero_vad.onnx.gz" in ASR_MODELS[0].allow_patterns
    assert "models/tinypar.tpar.gz" in ASR_MODELS[0].allow_patterns

    cfg = AppConfig()
    assert cfg.enable_llm_correction is False
    assert cfg.export_paragraphed_txt is True
    assert cfg.enable_deterministic_zwnj is False
    assert cfg.llm_enable_thinking is False


def test_find_tinyasr_files_supports_gz_and_uncompressed(tmp_path: Path):
    m1 = tmp_path / "gz_pack" / "models"
    m1.mkdir(parents=True)
    (m1 / "en-fa.tzf.gz").write_bytes(gzip.compress(b"fake-tzf"))
    (m1 / "silero_vad.onnx.gz").write_bytes(gzip.compress(b"fake-vad"))
    (m1 / "tinypar.tpar.gz").write_bytes(gzip.compress(b"fake-para"))

    asr, vad, para = find_tinyasr_files(tmp_path / "gz_pack")
    assert asr == m1 / "en-fa.tzf.gz"
    assert vad == m1 / "silero_vad.onnx.gz"
    assert para == m1 / "tinypar.tpar.gz"

    m2 = tmp_path / "raw_pack"
    m2.mkdir()
    (m2 / "en-fa.tzf").write_bytes(b"fake-tzf")
    (m2 / "silero_vad.onnx").write_bytes(b"fake-vad")
    asr2, vad2, para2 = find_tinyasr_files(m2)
    assert asr2 == m2 / "en-fa.tzf"
    assert vad2 == m2 / "silero_vad.onnx"
    assert para2 is None


def test_words_to_paragraphed_text_and_srt_segments():
    words = [
        {"text": "سلام", "start": 0.10, "end": 0.45},
        {"text": "دوستان", "start": 0.50, "end": 0.90},
        {"text": "عزیز،", "start": 0.95, "end": 1.40},
        {"text": "امروز", "start": 1.45, "end": 1.85},
        {"text": "می‌خواهیم", "start": 1.90, "end": 2.40},
        {"text": "صحبت", "start": 2.45, "end": 2.80},
        {"text": "کنیم.", "start": 2.85, "end": 3.20},
        {"text": "\n\n", "join": True},
        {"text": "این", "start": 4.20, "end": 4.50},
        {"text": "پاراگراف", "start": 4.55, "end": 5.10},
        {"text": "دوم", "start": 5.15, "end": 5.45},
        {"text": "است.", "start": 5.50, "end": 5.90},
    ]

    prose = words_to_paragraphed_text(words)
    assert prose == "سلام دوستان عزیز، امروز می‌خواهیم صحبت کنیم.\n\nاین پاراگراف دوم است."

    segs = words_to_transcript_segments(words)
    assert len(segs) == 2
    assert segs[0].index == 1
    assert segs[0].start == 0.10
    assert segs[0].end == 3.20
    assert "می‌خواهیم" in segs[0].text
    assert "\n" not in segs[0].text

    assert segs[1].index == 2
    assert segs[1].start == 4.20
    assert segs[1].end == 5.90
    assert segs[1].text == "این پاراگراف دوم است."


class _FakeTinyAsrLib:
    """In-memory mock of the tinyasr C API for deterministic cross-platform tests."""

    def __init__(self, pieces: list[list[dict]]) -> None:
        self.pieces = pieces
        self.loaded_asr = b""
        self.loaded_vad = b""
        self.loaded_para = b""
        self.threads_set = 0
        self.last_langs = None
        self.last_beam = 0
        self.freed_file = False
        self.freed_models = False
        self._cursor = 0

    def tinyasr_load(self, asr, asr_len, vad, vad_len, err_buf, err_len):
        self.loaded_asr = bytes(asr[:asr_len])
        self.loaded_vad = bytes(vad[:vad_len])
        return 101  # non-null handle

    def tinyasr_set_para(self, m, para, para_len, err_buf, err_len):
        self.loaded_para = bytes(para[:para_len])
        return 1

    def tinyasr_set_threads(self, m, n):
        self.threads_set = int(n)

    def tinyasr_file_new(self, m, pcm, n_samples, langs, beam):
        self.last_langs = langs
        self.last_beam = int(beam)
        self._cursor = 0
        return 202  # non-null handle

    def tinyasr_file_next(self, f):
        if self._cursor >= len(self.pieces):
            return None
        payload = json.dumps(self.pieces[self._cursor], ensure_ascii=False).encode("utf-8")
        self._cursor += 1
        return payload

    def tinyasr_file_progress(self, f):
        return self._cursor / float(max(1, len(self.pieces)))

    def tinyasr_file_free(self, f):
        self.freed_file = True

    def tinyasr_free(self, m):
        self.freed_models = True


def test_tinyasr_backend_and_pipeline_emit_native_paragraphs_and_srt(tmp_path: Path):
    model_dir = tmp_path / "tinyasr_model" / "models"
    model_dir.mkdir(parents=True)
    (model_dir / "en-fa.tzf.gz").write_bytes(gzip.compress(b"TZF7-BODY"))
    (model_dir / "silero_vad.onnx.gz").write_bytes(gzip.compress(b"VAD-BODY"))
    (model_dir / "tinypar.tpar.gz").write_bytes(gzip.compress(b"TPAR4-BODY"))

    fake_lib = _FakeTinyAsrLib(
        pieces=[
            [
                {"text": "سلام", "start": 0.0, "end": 0.5},
                {"text": "دنیا.", "start": 0.6, "end": 1.1},
                {"text": "\n\n", "join": True},
            ],
            [
                {"text": "بخش", "start": 2.0, "end": 2.4},
                {"text": "دوم.", "start": 2.5, "end": 3.0},
            ],
        ]
    )

    # 1 second of silent float32 PCM (16000 samples)
    fake_pcm = struct.pack("<16000f", *([0.0] * 16000))
    dummy_audio = tmp_path / "sample.mp3"
    dummy_audio.write_bytes(b"ID3-fake-audio")

    backend = TinyAsrBackend(
        model_dir=tmp_path / "tinyasr_model",
        beam_size=4,
        threads=4,
        _lib_override=fake_lib,
        _audio_decoder=lambda path, cancel: fake_pcm,
    )

    progress_updates = []
    pipeline = TranscriptionPipeline(asr_backend=backend)
    out_dir = tmp_path / "out"
    artifacts = pipeline.run_file(
        source_file=dummy_audio,
        output_dir=out_dir,
        options=TranscriptionOptions(language="fa"),
        include_timestamps=True,
        export_paragraphed_txt=True,
        progress_cb=lambda stage, pct, msg: progress_updates.append((stage, pct, msg)),
    )

    assert fake_lib.loaded_asr == b"TZF7-BODY"
    assert fake_lib.loaded_vad == b"VAD-BODY"
    assert fake_lib.loaded_para == b"TPAR4-BODY"
    assert fake_lib.threads_set == 4
    assert fake_lib.last_langs == b"fa"
    assert fake_lib.last_beam == 4
    assert fake_lib.freed_file is True
    assert fake_lib.freed_models is True

    assert artifacts.raw_srt is not None and artifacts.raw_srt.is_file()
    assert artifacts.raw_txt is not None and artifacts.raw_txt.is_file()

    txt_content = artifacts.raw_txt.read_text(encoding="utf-8-sig").strip()
    assert txt_content == "سلام دنیا.\n\nبخش دوم."

    srt_content = artifacts.raw_srt.read_text(encoding="utf-8-sig")
    assert "00:00:00,000 --> 00:00:01,100" in srt_content
    assert "سلام دنیا." in srt_content
    assert "00:00:02,000 --> 00:00:03,000" in srt_content
    assert "بخش دوم." in srt_content
    assert any(stage == "asr" and pct == 100 for stage, pct, _ in progress_updates)


def test_model_manager_detects_bundled_tinyasr_model(tmp_path: Path, monkeypatch):
    bundled_root = tmp_path / "bundled_models"
    tiny_dir = bundled_root / "asr" / "tinyasr-persian-en" / "models"
    tiny_dir.mkdir(parents=True)
    (tiny_dir / "en-fa.tzf.gz").write_bytes(gzip.compress(b"en-fa"))
    (tiny_dir / "silero_vad.onnx.gz").write_bytes(gzip.compress(b"vad"))
    (tiny_dir / "tinypar.tpar.gz").write_bytes(gzip.compress(b"para"))

    monkeypatch.setattr("mirzabenevis.core.model_manager.get_bundled_models_dir", lambda: bundled_root)

    user_models_dir = tmp_path / "user_models"
    manager = ModelManager(user_models_dir)
    spec = get_model_by_id("tinyasr-persian-en")
    assert spec is not None

    info = manager.get_install_state(spec)
    assert info.state == InstallState.INSTALLED
    assert info.bundled is True
    assert info.path == bundled_root / "asr" / "tinyasr-persian-en"


class _FakeTinyAsrLibV10:
    """In-memory mock of TinyASR C API v10 streaming push file decoder."""

    def __init__(self, pieces: list[list[dict]]) -> None:
        self.pieces = pieces
        self.pushed_samples = 0
        self.finished = False
        self.last_lang = None
        self.last_beam = 0
        self.freed_file = False
        self.freed_models = False
        self._queue: list[list[dict]] = []

    def tinyasr_load(self, asr, asr_len, vad, vad_len, err_buf, err_len):
        return 101

    def tinyasr_set_para(self, m, para, para_len, err_buf, err_len):
        return 1

    def tinyasr_set_threads(self, m, n):
        pass

    def tinyasr_file_new(self, m, lang, beam, err_buf, err_len):
        self.last_lang = lang
        self.last_beam = int(beam)
        return 303

    def tinyasr_file_push(self, f, pcm, n_samples):
        self.pushed_samples += int(n_samples)

    def tinyasr_file_finish(self, f):
        self.finished = True
        self._queue.extend(self.pieces)

    def tinyasr_file_next(self, f):
        if not self._queue:
            return None
        return json.dumps(self._queue.pop(0), ensure_ascii=False).encode("utf-8")

    def tinyasr_file_free(self, f):
        self.freed_file = True

    def tinyasr_free(self, m):
        self.freed_models = True


def test_tinyasr_v10_streaming_push_api_end_to_end(tmp_path: Path):
    model_dir = tmp_path / "tinyasr_v10" / "models"
    model_dir.mkdir(parents=True)
    (model_dir / "fa.tzf.gz").write_bytes(gzip.compress(b"TZF7-FA"))
    (model_dir / "silero_vad.onnx.gz").write_bytes(gzip.compress(b"VAD"))
    (model_dir / "tinypar.tpar.gz").write_bytes(gzip.compress(b"TPAR4"))

    fake_v10 = _FakeTinyAsrLibV10(
        pieces=[
            [
                {"text": "آزمایش", "start": 0.2, "end": 0.7},
                {"text": "موفق.", "start": 0.8, "end": 1.3},
                {"text": "\n\n", "join": True},
            ],
            [
                {"text": "پاراگراف", "start": 2.1, "end": 2.6},
                {"text": "بعدی.", "start": 2.7, "end": 3.1},
            ],
        ]
    )
    fake_pcm = struct.pack("<16000f", *([0.0] * 16000))
    dummy_audio = tmp_path / "clip.mp3"
    dummy_audio.write_bytes(b"ID3-fake")

    backend = TinyAsrBackend(
        model_dir=tmp_path / "tinyasr_v10",
        beam_size=4,
        threads=4,
        _lib_override=fake_v10,
        _audio_decoder=lambda path, cancel: fake_pcm,
    )
    segs = backend.transcribe(dummy_audio, TranscriptionOptions(language="auto"))
    assert fake_v10.last_lang == b"fa"
    assert fake_v10.pushed_samples == 16000
    assert fake_v10.finished is True
    assert fake_v10.freed_file is True
    assert fake_v10.freed_models is True
    assert len(segs) == 2
    assert backend.last_formatted_plain_text == "آزمایش موفق.\n\nپاراگراف بعدی."
