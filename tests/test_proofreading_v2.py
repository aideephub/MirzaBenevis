# Copyright (C) 2026 MirzaBenevis Contributors
# License: GPL-3.0-or-later

from pathlib import Path
from unittest.mock import MagicMock, patch

from mirzabenevis.core.model_manager import InstallState, ModelManager
from mirzabenevis.core.model_registry import LLM_MODELS, get_model_by_id
from mirzabenevis.core.types import SegmentStatus, TranscriptSegment
from mirzabenevis.engines.openai_compat_engine import (
    OpenAICompatConfig,
    OpenAICompatiblePostProcessor,
)
from mirzabenevis.engines.prompts import (
    PERSIAN_ASR_SYSTEM_PROMPT,
    build_segment_user_prompt,
    clean_llm_output,
    deterministic_paragraph_segments,
)


def test_llm_catalog_removed_qwen_and_has_verified_gemma_models():
    ids = {m.id for m in LLM_MODELS}
    assert "qwen3.5-4b-q4km" not in ids
    assert "qwen3.5-2b-q4km" not in ids
    assert "gemma-3-4b-q4km" in ids
    assert "gemma-3-4b-abliterated-v2-q4km" in ids
    assert "gemma-4-e4b-q4km" in ids
    assert "gemma-4-e4b-abliterated-q4km" in ids
    assert "gemma-4-12b-q4km" in ids


def test_manual_model_auto_detection_and_gguf_validation(tmp_path: Path):
    mgr = ModelManager(tmp_path / "models")

    # 1. Manually placed CT2 ASR model without model_meta.json
    asr_spec = get_model_by_id("givia-persian-v3-turbo-ct2")
    assert asr_spec is not None
    asr_dir = mgr.get_model_dir(asr_spec)
    asr_dir.mkdir(parents=True, exist_ok=True)
    (asr_dir / "model.bin").write_bytes(b"ct2weights")
    (asr_dir / "config.json").write_text("{}", encoding="utf-8")

    asr_info = mgr.get_install_state(asr_spec)
    assert asr_info.state == InstallState.INSTALLED
    assert asr_info.manual_install is True

    # 2. Manually placed GGUF LLM without model_meta.json
    llm_spec = get_model_by_id("gemma-3-4b-abliterated-v2-q4km")
    assert llm_spec is not None
    llm_dir = mgr.get_model_dir(llm_spec)
    llm_dir.mkdir(parents=True, exist_ok=True)
    gguf_file = llm_dir / llm_spec.gguf_filename
    gguf_file.write_bytes(b"GGUF" + b"\x00" * 64)

    llm_info = mgr.get_install_state(llm_spec)
    assert llm_info.state == InstallState.INSTALLED
    assert llm_info.manual_install is True

    # 3. Custom GGUF validator checks header magic
    ok, _ = mgr.validate_custom_gguf_file(gguf_file)
    assert ok is True

    bad_gguf = tmp_path / "fake.gguf"
    bad_gguf.write_bytes(b"NOT_GGUF_DATA_1234567890")
    ok_bad, msg_bad = mgr.validate_custom_gguf_file(bad_gguf)
    assert ok_bad is False
    assert "GGUF" in msg_bad


def test_tone_prompt_gemma4_thought_cleaning_and_uncertain_prompt():
    assert "نمی‌خوام" in PERSIAN_ASR_SYSTEM_PROMPT
    assert "محاوره‌ای" in PERSIAN_ASR_SYSTEM_PROMPT

    raw_gemma4 = "<|channel>thought\nLet me check this sentence.\n<channel|>لایه‌های عمیق هوش مصنوعی"
    assert clean_llm_output(raw_gemma4) == "لایه‌های عمیق هوش مصنوعی"

    segs = [
        TranscriptSegment(1, 0.0, 2.0, "سلام دوستان"),
        TranscriptSegment(2, 2.0, 5.0, "امروز درباره امیق حوش مصنوعی حرف می‌زنیم", uncertain_words=["امیق", "حوش"]),
        TranscriptSegment(3, 5.0, 7.0, "امیدوارم براتون مفید باشه"),
    ]
    prompt = build_segment_user_prompt(segs, 1, context_window=1, only_uncertain_words=True)
    assert "[کلمات مشکوک]: امیق، حوش" in prompt
    assert "[بافت اصلاح‌شده قبلی" in prompt
    assert "[بافت بعدی" in prompt


def test_deterministic_paragraph_segments():
    segs = [
        TranscriptSegment(1, 0.0, 2.0, "سلام به همه دوستان."),
        TranscriptSegment(2, 2.3, 4.5, "امروز می‌خوایم یه موضوع مهم رو بررسی کنیم."),
        TranscriptSegment(3, 8.0, 10.0, "موضوع دوم درباره مدل‌های آفلاینه."),
    ]
    txt = deterministic_paragraph_segments(segs, pause_gap_sec=2.0)
    assert "\n\n" in txt
    assert "موضوع دوم" in txt


def test_openai_compat_post_processor_uncertain_skip_and_paragraphing():
    segs = [
        TranscriptSegment(1, 0.0, 2.0, "سلام دوستان خوبم", uncertain_words=[]),
        TranscriptSegment(2, 2.1, 4.5, "اینجا درباره حوش مصنوعی صحبت می‌کنیم", uncertain_words=["حوش"]),
    ]

    mock_resp_fix = MagicMock()
    mock_resp_fix.raise_for_status.return_value = None
    mock_resp_fix.json.return_value = {
        "choices": [{"message": {"content": "اینجا درباره هوش مصنوعی صحبت می‌کنیم"}}]
    }

    mock_resp_para = MagicMock()
    mock_resp_para.raise_for_status.return_value = None
    mock_resp_para.json.return_value = {
        "choices": [{"message": {"content": "سلام دوستان خوبم. اینجا درباره هوش مصنوعی صحبت می‌کنیم."}}]
    }

    with patch("mirzabenevis.engines.openai_compat_engine.requests.post", side_effect=[mock_resp_fix, mock_resp_para]) as mock_post:
        pp = OpenAICompatiblePostProcessor(
            OpenAICompatConfig(
                base_url="http://localhost:11434/v1",
                model_name="gemma3:4b",
                only_uncertain_words=True,
                paragraph_plain_text=True,
                use_prose_first=False,
            )
        )
        res = pp.process(segs)

    # First segment had no uncertain words -> skipped! Only 1 segment call + 1 paragraphing call
    assert mock_post.call_count == 2
    assert res.used_llm is True
    assert res.decisions[0].reason == "confident_skip"
    assert res.decisions[1].status == SegmentStatus.CHANGED
    assert res.corrected_segments[1].text == "اینجا درباره هوش مصنوعی صحبت می‌کنیم"
    assert "هوش مصنوعی" in res.formatted_plain_text
