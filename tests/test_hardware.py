# Copyright (C) 2026 MirzaBenevis Contributors
# License: GPL-3.0-or-later

from mirzabenevis.core.hardware import (
    HardwareProfile,
    build_compatibility_report,
    check_model_fit_warning,
    recommend_asr_model_id,
    recommend_llm_model_id,
)


def test_recommendations_for_strong_gpu_pc():
    hw_12gb = HardwareProfile(
        has_nvidia_gpu=True,
        gpu_name="RTX 3060",
        vram_gb=12.0,
        cuda_available=True,
        ram_gb=16.0,
        free_disk_gb=100.0,
        cpu_cores=12,
    )
    assert recommend_asr_model_id(hw_12gb) == "tinyasr-persian-en"
    assert recommend_llm_model_id(hw_12gb) == "gemma-4-12b-q4km"
    assert check_model_fit_warning(hw_12gb, 2.5, 4.0, 0.8, lang="en") is None
    rep = build_compatibility_report(hw_12gb, lang="en")
    assert rep.tier == "fast"

    hw_8gb = HardwareProfile(
        has_nvidia_gpu=True,
        gpu_name="RTX 3060 Ti",
        vram_gb=8.0,
        cuda_available=True,
        ram_gb=32.0,
        free_disk_gb=120.0,
        cpu_cores=20,
    )
    assert recommend_llm_model_id(hw_8gb) == "gemma-4-e4b-q4km"
    rep_fa = build_compatibility_report(hw_8gb, lang="fa")
    assert rep_fa.tier == "fast"
    assert "RTX 3060 Ti" in rep_fa.headline


def test_recommendations_for_midrange_cpu_only_pc():
    hw = HardwareProfile(
        has_nvidia_gpu=False,
        ram_gb=8.0,
        free_disk_gb=50.0,
        cpu_cores=8,
    )
    assert recommend_asr_model_id(hw) == "tinyasr-persian-en"
    assert recommend_llm_model_id(hw) == "gemma-3-4b-q4km"
    rep = build_compatibility_report(hw, lang="en")
    assert rep.tier == "good"


def test_recommendations_for_weak_pc_and_warnings():
    hw = HardwareProfile(
        has_nvidia_gpu=False,
        ram_gb=3.0,
        free_disk_gb=1.0,
        cpu_cores=2,
    )
    assert recommend_asr_model_id(hw) == "tinyasr-persian-en"
    assert recommend_llm_model_id(hw) == "gemma-3-4b-q4km"
    warn_fa = check_model_fit_warning(hw, 4.0, 8.0, 2.6, lang="fa")
    assert warn_fa is not None
    assert "دیسک" in warn_fa
    rep = build_compatibility_report(hw, lang="fa")
    assert rep.tier == "limited"
    assert len(rep.notes) >= 1


def test_all_hardware_tiers_are_tinyasr_first_including_lean_gpu_without_cuda():
    profiles = [
        HardwareProfile(has_nvidia_gpu=True, gpu_name="RTX 3060 Ti", vram_gb=8.0, cuda_available=True, ram_gb=32.0, free_disk_gb=100.0, cpu_cores=16),
        HardwareProfile(has_nvidia_gpu=True, gpu_name="GTX 1650", vram_gb=4.0, cuda_available=True, ram_gb=16.0, free_disk_gb=100.0, cpu_cores=8),
        HardwareProfile(has_nvidia_gpu=True, gpu_name="RTX 3060", vram_gb=12.0, cuda_available=False, ram_gb=16.0, free_disk_gb=100.0, cpu_cores=12),
        HardwareProfile(has_nvidia_gpu=False, ram_gb=16.0, free_disk_gb=100.0, cpu_cores=8),
        HardwareProfile(has_nvidia_gpu=False, ram_gb=4.0, free_disk_gb=20.0, cpu_cores=4),
    ]
    for hw in profiles:
        for lang in ("fa", "en"):
            rep = build_compatibility_report(hw, lang=lang)
            assert "TinyASR" in rep.asr_expectation, f"Missing TinyASR in {lang} report for {hw}"
            assert "۵ تا ۱۵ دقیقه" not in rep.asr_expectation
            assert "5–15 min" not in rep.asr_expectation


def test_powershell_scripts_are_pure_ascii_for_ps51():
    from pathlib import Path

    for rel in ("packaging/build_windows.ps1", "scripts/setup_tinyasr.ps1"):
        raw = Path(rel).read_bytes()
        raw.decode("ascii")
