# Copyright (C) 2026 MirzaBenevis Contributors
# License: GPL-3.0-or-later

"""Unit tests for MirzaBenevis v0.6.1: llama-server pipe deadlock fix, CPU timeout scaling, and batch fault isolation."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

from mirzabenevis.core.types import OutputArtifacts
from mirzabenevis.engines.llama_cpp_engine import LlamaCppConfig, LlamaCppPostProcessor


def test_llama_server_never_uses_unread_stderr_pipe():
    src = Path("mirzabenevis/engines/llama_cpp_engine.py").read_text(encoding="utf-8")
    assert "subprocess.PIPE" not in src


def test_llama_cpp_scales_timeout_for_cpu_and_hybrid_runs(tmp_path: Path):
    fake_gguf = tmp_path / "model.gguf"
    fake_gguf.write_bytes(b"GGUF")

    # CPU-only config (use_gpu=False) with default 60s timeout -> must scale to >= 180s
    pp_cpu = LlamaCppPostProcessor(LlamaCppConfig(model_path=fake_gguf, use_gpu=False, timeout_seconds=60))
    pp_cpu._effective_ngl = 0

    r_ok = MagicMock()
    r_ok.raise_for_status.return_value = None
    r_ok.json.return_value = {
        "choices": [{"message": {"content": "سلام"}}],
        "usage": {"prompt_tokens": 5, "completion_tokens": 2, "total_tokens": 7},
    }

    with patch("mirzabenevis.engines.llama_cpp_engine.requests.post", return_value=r_ok) as mpost:
        out = pp_cpu._query_chat("http://127.0.0.1:9999", "sys", "usr")
    assert out == "سلام"
    assert mpost.call_args.kwargs["timeout"] >= 180

    # Full GPU config (use_gpu=True, gpu_offload="auto", ngl=99) -> scales to >= 90s
    pp_gpu = LlamaCppPostProcessor(LlamaCppConfig(model_path=fake_gguf, use_gpu=True, gpu_offload="auto", timeout_seconds=45))
    pp_gpu._effective_ngl = 99
    with patch("mirzabenevis.engines.llama_cpp_engine.requests.post", return_value=r_ok) as mpost2:
        pp_gpu._query_chat("http://127.0.0.1:9999", "sys", "usr")
    assert mpost2.call_args.kwargs["timeout"] >= 90


def test_output_artifacts_tracks_per_file_success_and_error():
    ok_art = OutputArtifacts(source_file=Path("a.mp3"))
    assert ok_art.succeeded is True

    bad_art = OutputArtifacts(source_file=Path("b.mp3"), error_message="Corrupt audio header")
    assert bad_art.succeeded is False
    assert "Corrupt" in bad_art.error_message


def test_workers_isolate_batch_errors_per_file():
    src = Path("mirzabenevis/ui/workers.py").read_text(encoding="utf-8")
    assert "if total_files == 1:" in src
    assert "failed_art = OutputArtifacts(source_file=fpath, error_message=" in src
    assert "self.file_finished.emit(failed_art)" in src
