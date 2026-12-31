# Copyright (C) 2026 MirzaBenevis Contributors
# License: GPL-3.0-or-later

"""Hardware detection (OS, GPU/VRAM, RAM, disk space, CUDA readiness), speed expectations, and recommendations."""

from __future__ import annotations

import ctypes
import os
import platform
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from mirzabenevis.core.logging_setup import get_logger

logger = get_logger("hardware")


@dataclass
class HardwareProfile:
    has_nvidia_gpu: bool = False
    gpu_name: str = ""
    vram_gb: float = 0.0
    cuda_available: bool = False
    ram_gb: float = 0.0
    free_disk_gb: float = 0.0
    cpu_cores: int = 1
    os_label: str = ""

    def summary_en(self) -> str:
        gpu_part = (
            f"{self.gpu_name} ({self.vram_gb:.1f} GB VRAM)"
            if self.has_nvidia_gpu
            else "CPU only (no NVIDIA GPU detected)"
        )
        os_part = f"{self.os_label} | " if self.os_label else ""
        return (
            f"{os_part}GPU: {gpu_part} | RAM: {self.ram_gb:.1f} GB | "
            f"CPU: {self.cpu_cores} cores | Free disk: {self.free_disk_gb:.1f} GB"
        )

    def summary_fa(self) -> str:
        gpu_part = (
            f"{self.gpu_name} ({self.vram_gb:.1f} گیگابایت VRAM)"
            if self.has_nvidia_gpu
            else "فقط پردازنده مرکزی (کارت گرافیک NVIDIA شناسایی نشد)"
        )
        os_part = f"{self.os_label} | " if self.os_label else ""
        return (
            f"{os_part}گرافیک: {gpu_part} | رم: {self.ram_gb:.1f} گیگابایت | "
            f"پردازنده: {self.cpu_cores} هسته | فضای خالی: {self.free_disk_gb:.1f} گیگابایت"
        )


@dataclass(frozen=True)
class CompatibilityReport:
    """Honest, upfront compatibility and expected-speed assessment for the user's PC."""

    tier: str  # "fast" | "good" | "moderate" | "limited"
    badge_text: str
    headline: str
    asr_expectation: str
    llm_expectation: str
    notes: list[str] = field(default_factory=list)


def _detect_os_label() -> str:
    sys_name = platform.system()
    if sys_name == "Windows":
        ver = platform.version()
        rel = platform.release()
        # Windows 11 reports build >= 22000 while platform.release() may still say "10"
        try:
            build = int(ver.split(".")[-1])
            if rel == "10" and build >= 22000:
                rel = "11"
        except Exception:
            pass
        return f"Windows {rel} ({ver})" if ver else f"Windows {rel}"
    return f"{sys_name} {platform.release()}".strip()


def _detect_ram_gb() -> float:
    try:
        import psutil  # type: ignore

        return psutil.virtual_memory().total / (1024**3)
    except Exception:
        pass

    if os.name == "nt":
        try:
            class MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            stat = MEMORYSTATUSEX()
            stat.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):  # type: ignore[attr-defined]
                return stat.ullTotalPhys / (1024**3)
        except Exception:
            pass
    else:
        meminfo = Path("/proc/meminfo")
        if meminfo.is_file():
            try:
                for line in meminfo.read_text(encoding="utf-8").splitlines():
                    if line.startswith("MemTotal:"):
                        kb = int(line.split()[1])
                        return kb / (1024**2)
            except Exception:
                pass
    return 8.0


def _detect_gpu_pynvml() -> tuple[bool, str, float]:
    try:
        import pynvml  # type: ignore

        pynvml.nvmlInit()
        try:
            count = pynvml.nvmlDeviceGetCount()
            if count > 0:
                handle = pynvml.nvmlDeviceGetHandleByIndex(0)
                name = pynvml.nvmlDeviceGetName(handle)
                if isinstance(name, bytes):
                    name = name.decode("utf-8", errors="replace")
                mem = pynvml.nvmlDeviceGetMemoryInfo(handle)
                return True, str(name), mem.total / (1024**3)
        finally:
            pynvml.nvmlShutdown()
    except Exception:
        pass
    return False, "", 0.0


def _detect_gpu_torch() -> tuple[bool, str, float, bool]:
    try:
        import torch  # type: ignore

        if torch.cuda.is_available() and torch.cuda.device_count() > 0:
            props = torch.cuda.get_device_properties(0)
            return True, props.name, props.total_memory / (1024**3), True
    except Exception:
        pass
    return False, "", 0.0, False


def _detect_gpu_nvidia_smi() -> tuple[bool, str, float]:
    smi = shutil.which("nvidia-smi")
    if not smi:
        return False, "", 0.0
    try:
        kwargs = {"capture_output": True, "text": True, "timeout": 5}
        if os.name == "nt":
            kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        out = subprocess.run(
            [smi, "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
            **kwargs,
        )
        if out.returncode == 0 and out.stdout.strip():
            line = out.stdout.strip().splitlines()[0]
            parts = [p.strip() for p in line.split(",")]
            if len(parts) >= 2:
                return True, parts[0], float(parts[1]) / 1024.0
    except Exception:
        pass
    return False, "", 0.0


_DLL_DIR_HANDLES: list[object] = []
_CUDA_DLLS_REGISTERED = False


def register_windows_cuda_dll_dirs() -> list[Path]:
    """Register pip-installed NVIDIA (cuBLAS/cuDNN) and local cuda_dlls/ folders on Windows.

    Pip wheels `nvidia-cublas-cu12` and `nvidia-cudnn-cu12` place DLLs inside
    site-packages/nvidia/*/bin, which Windows does not search automatically.
    Registering them via os.add_dll_directory() + PATH prevents native CTranslate2 crashes.
    """
    global _CUDA_DLLS_REGISTERED
    if os.name != "nt" or _CUDA_DLLS_REGISTERED:
        return []

    import importlib.util
    import sys

    candidate_dirs: list[Path] = []
    # 1. Pip-installed nvidia.* wheel bin directories (for CTranslate2 / faster-whisper)
    for mod_name in ("nvidia.cublas", "nvidia.cudnn", "nvidia.cuda_nvrtc", "nvidia.cuda_runtime"):
        try:
            spec = importlib.util.find_spec(mod_name)
            if spec and spec.submodule_search_locations:
                for loc in spec.submodule_search_locations:
                    bdir = Path(loc) / "bin"
                    if bdir.is_dir():
                        candidate_dirs.append(bdir)
        except Exception:
            pass

    # 2. Frozen PyInstaller cuda_dlls/ folder (intentionally separate from bin/ so
    #    llama-server.exe's CUDA 12.4 DLLs never collide with CTranslate2's CUDA DLLs)
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        candidate_dirs.append(Path(sys._MEIPASS) / "cuda_dlls")  # type: ignore[attr-defined]
        candidate_dirs.append(Path(sys.executable).resolve().parent / "cuda_dlls")

    added: list[Path] = []
    seen: set[str] = set()
    current_path = os.environ.get("PATH", "")
    path_parts = current_path.split(os.pathsep) if current_path else []

    for d in candidate_dirs:
        if not d.is_dir():
            continue
        key = str(d.resolve()).lower()
        if key in seen:
            continue
        seen.add(key)
        try:
            if hasattr(os, "add_dll_directory"):
                _DLL_DIR_HANDLES.append(os.add_dll_directory(str(d)))
            if str(d) not in path_parts:
                path_parts.insert(0, str(d))
            added.append(d)
        except Exception as exc:
            logger.warning("Could not register DLL directory %s: %s", d, exc)

    if added:
        os.environ["PATH"] = os.pathsep.join(path_parts)
        logger.info("Registered Windows CUDA DLL directories: %s", [str(x) for x in added])

    _CUDA_DLLS_REGISTERED = True
    return added


def _windows_cuda_dlls_loadable() -> bool:
    """Verify cuBLAS 12 and cuDNN (8 or 9) DLLs can actually load before CTranslate2 touches CUDA."""
    if os.name != "nt":
        return True
    try:
        ctypes.WinDLL("cublas64_12.dll")
    except OSError as exc:
        logger.warning("cublas64_12.dll could not be loaded: %s", exc)
        return False

    for cudnn_name in ("cudnn_ops64_9.dll", "cudnn64_9.dll", "cudnn_ops_infer64_8.dll"):
        try:
            ctypes.WinDLL(cudnn_name)
            return True
        except OSError:
            continue

    logger.warning("No compatible cuDNN DLL (cuDNN 9 or 8) could be loaded on Windows.")
    return False


def check_ct2_cuda_ready() -> bool:
    """Return True if CTranslate2 can actually see a CUDA device and load required DLLs."""
    register_windows_cuda_dll_dirs()
    try:
        import ctranslate2  # type: ignore

        if ctranslate2.get_cuda_device_count() <= 0:
            return False
        if not _windows_cuda_dlls_loadable():
            logger.warning("CUDA GPU found, but cuBLAS/cuDNN DLLs are missing; using CPU fallback.")
            return False
        return True
    except Exception:
        return False


def detect_hardware(models_dir: Path | str | None = None) -> HardwareProfile:
    """Detect OS, NVIDIA GPU/VRAM, system RAM, free disk space, and CUDA readiness."""
    target_path = Path(models_dir) if models_dir else Path.home()
    if not target_path.exists():
        target_path = target_path.parent if target_path.parent.exists() else Path.home()

    try:
        free_disk_gb = shutil.disk_usage(str(target_path)).free / (1024**3)
    except Exception:
        free_disk_gb = 0.0

    ram_gb = _detect_ram_gb()
    cpu_cores = os.cpu_count() or 1
    os_label = _detect_os_label()

    has_gpu, gpu_name, vram_gb, cuda_ok = _detect_gpu_torch()
    if not has_gpu:
        has_gpu, gpu_name, vram_gb = _detect_gpu_pynvml()
    if not has_gpu:
        has_gpu, gpu_name, vram_gb = _detect_gpu_nvidia_smi()

    if has_gpu and not cuda_ok:
        cuda_ok = check_ct2_cuda_ready()

    profile = HardwareProfile(
        has_nvidia_gpu=has_gpu,
        gpu_name=gpu_name,
        vram_gb=round(vram_gb, 2),
        cuda_available=cuda_ok,
        ram_gb=round(ram_gb, 2),
        free_disk_gb=round(free_disk_gb, 2),
        cpu_cores=cpu_cores,
        os_label=os_label,
    )
    logger.info("Detected hardware: %s", profile)
    return profile


def recommend_asr_model_id(hw: HardwareProfile) -> str:
    """Choose the best default Persian ASR model ID for the detected hardware.

    TinyASR (~38 MB, ~46 MB RAM, pure CPU SIMD) runs fast on every PC with or without a GPU.
    """
    return "tinyasr-persian-en"


def recommend_llm_model_id(hw: HardwareProfile) -> str:
    """Recommend the best local Gemma 3/4 proofreader for the detected VRAM/RAM."""
    if hw.has_nvidia_gpu and hw.cuda_available:
        if hw.vram_gb >= 10.0:
            return "gemma-4-12b-q4km"
        if hw.vram_gb >= 7.5:
            return "gemma-4-e4b-q4km"
    return "gemma-3-4b-q4km"


def build_compatibility_report(hw: HardwareProfile, lang: str = "fa") -> CompatibilityReport:
    """Build an honest, TinyASR-first hardware compatibility and expected-speed report."""
    notes: list[str] = []

    if hw.has_nvidia_gpu and hw.cuda_available and hw.vram_gb >= 6.0:
        tier = "fast"
        if lang == "fa":
            badge = "سریع · TinyASR + شتاب‌دهی CUDA"
            headline = f"سیستم شما برای اجرای آفلاین بسیار مناسب است ({hw.gpu_name} با {hw.vram_gb:.1f} گیگابایت VRAM)."
            asr_exp = (
                "تبدیل گفتار: TinyASR فارسی (پیش‌فرض) بسیار سریع روی CPU (~۳۸ مگابایت، چند ثانیه برای هر ۱۰ دقیقه صدا)؛ "
                "مدل اختیاری Givia / Whisper Turbo با CUDA حدود ۱۰ تا ۲۰ برابر سرعت واقعی."
            )
            if hw.vram_gb >= 10.0:
                llm_exp = (
                    "ویرایش متن (اختیاری): مدل‌های محلی Gemma 3 4B، Gemma 4 E4B و Gemma 4 12B به‌خوبی روی گرافیک اجرا می‌شوند؛ "
                    "همچنین دکمه «کپی برای AI» و API همیشه در دسترس است."
                )
            elif hw.vram_gb >= 7.5:
                llm_exp = (
                    "ویرایش متن (اختیاری): مدل‌های محلی Gemma 3 4B و Gemma 4 E4B کاملاً در VRAM جا می‌شوند (~۳۰ تا ۶۰ توکن/ثانیه)؛ "
                    "یا از «کپی برای AI» / API استفاده کنید."
                )
            else:
                llm_exp = (
                    "ویرایش متن (اختیاری): Gemma 3 4B سریع اجرا می‌شود؛ مدل‌های بزرگ‌تر (E4B / 12B) ممکن است بخشی را روی رم ببرند. "
                    "«کپی برای AI» و API نیز در دسترس است."
                )
        else:
            badge = "Fast · TinyASR + CUDA Ready"
            headline = f"Your PC is well-suited for fast offline processing ({hw.gpu_name}, {hw.vram_gb:.1f} GB VRAM)."
            asr_exp = (
                "Transcription: Built-in TinyASR Persian runs very fast on CPU (~38 MB, seconds per 10 min audio); "
                "optional Givia / Whisper Turbo runs ~10–20× real-time on CUDA."
            )
            if hw.vram_gb >= 10.0:
                llm_exp = (
                    "Proofreading (Optional): Local Gemma 3 4B, Gemma 4 E4B, and Gemma 4 12B all fit comfortably in VRAM; "
                    "«Copy for AI» and API proofreaders are also ready."
                )
            elif hw.vram_gb >= 7.5:
                llm_exp = (
                    "Proofreading (Optional): Local Gemma 3 4B and Gemma 4 E4B fit fully in VRAM (~30–60 tok/s); "
                    "or use «Copy for AI» / API."
                )
            else:
                llm_exp = (
                    "Proofreading (Optional): Local Gemma 3 4B runs fast; larger models (E4B / 12B) may spill to RAM. "
                    "«Copy for AI» and API are also available."
                )
    elif hw.has_nvidia_gpu and hw.cuda_available:
        tier = "good"
        if lang == "fa":
            badge = "خوب · TinyASR + گرافیک NVIDIA"
            headline = f"کارت گرافیک {hw.gpu_name} ({hw.vram_gb:.1f} گیگابایت VRAM) شناسایی شد و CUDA فعال است."
            asr_exp = (
                "تبدیل گفتار: TinyASR فارسی (پیش‌فرض) بسیار سریع روی CPU (~۳۸ مگابایت)؛ "
                "مدل اختیاری Givia / Whisper Turbo روی GPU حدود ۵ تا ۱۲ برابر سرعت واقعی."
            )
            llm_exp = (
                "ویرایش متن (اختیاری): مدل محلی Gemma 3 4B ممکن است بخشی را روی رم ببرد؛ "
                "برای فایل‌های طولانی از «کپی برای AI» یا API در تنظیمات استفاده کنید."
            )
        else:
            badge = "Good · TinyASR + NVIDIA GPU"
            headline = f"Detected {hw.gpu_name} ({hw.vram_gb:.1f} GB VRAM) with CUDA ready."
            asr_exp = (
                "Transcription: Built-in TinyASR Persian runs very fast on CPU (~38 MB); "
                "optional Givia / Whisper Turbo runs ~5–12× real-time on GPU."
            )
            llm_exp = (
                "Proofreading (Optional): Local Gemma 3 4B may partially offload to RAM; "
                "for long files use «Copy for AI» or an API proofreader in Settings."
            )
    elif hw.has_nvidia_gpu and not hw.cuda_available:
        tier = "good"
        if lang == "fa":
            badge = "آماده · TinyASR سریع روی CPU"
            headline = (
                f"مدل پیش‌فرض TinyASR به‌طور ذاتی روی CPU با حداکثر سرعت اجرا می‌شود (نیازی به GPU ندارد)؛ "
                f"کارت گرافیک {hw.gpu_name} نیز برای مدل‌های اختیاری شناسایی شد."
            )
            asr_exp = (
                "تبدیل گفتار: TinyASR فارسی (پیش‌فرض) کاملاً مبتنی بر CPU طراحی شده است (~۳۸ مگابایت، بسیار سریع بدون نیاز به CUDA). "
                "کارت گرافیک NVIDIA فقط برای مدل‌های اختیاری Givia / Whisper یا ویراستار محلی Gemma کاربرد دارد."
            )
            llm_exp = (
                "ویرایش متن (اختیاری): خروجی TinyASR معمولاً آماده مصرف است؛ برای ویرایش تکمیلی از «کپی برای AI» "
                "یا API در تنظیمات استفاده کنید (ویراستار محلی روی CPU کندتر است: ~۳ تا ۸ توکن/ثانیه)."
            )
            notes.append(
                "نکته اختیاری: برای شتاب‌دهی GPU روی مدل‌های اختیاری Whisper یا LLM محلی، درایور NVIDIA را به‌روز نگه دارید و نسخه CUDA را نصب کنید."
            )
        else:
            badge = "Ready · Fast CPU (TinyASR)"
            headline = (
                f"Default TinyASR is CPU-native and already runs at full speed (no GPU needed); "
                f"{hw.gpu_name} was also detected for optional models."
            )
            asr_exp = (
                "Transcription: Built-in TinyASR Persian is designed purely for fast CPU execution (~38 MB, does not use CUDA). "
                "An NVIDIA GPU only accelerates optional Givia / Whisper or local Gemma LLM models."
            )
            llm_exp = (
                "Proofreading (Optional): TinyASR output is usually clean out of the box; use «Copy for AI» "
                "or an API proofreader in Settings (local LLM on CPU is slower: ~3–8 tok/s)."
            )
            notes.append(
                "Optional: To unlock GPU acceleration for optional Whisper or local LLM models, update your NVIDIA driver and install the CUDA build."
            )
    elif hw.ram_gb >= 8.0 and hw.cpu_cores >= 6:
        tier = "good"
        if lang == "fa":
            badge = "آماده · پردازنده مرکزی (CPU)"
            headline = (
                f"سیستم شما با {hw.cpu_cores} هسته پردازنده و {hw.ram_gb:.1f} گیگابایت رم برای TinyASR کاملاً آماده است."
            )
            asr_exp = (
                "تبدیل گفتار: TinyASR فارسی (پیش‌فرض) بسیار سریع روی CPU (~۳۸ مگابایت، بدون نیاز به گرافیک). "
                "مدل اختیاری Givia روی CPU کندتر است."
            )
            llm_exp = (
                "ویرایش متن (اختیاری): خروجی TinyASR معمولاً آماده مصرف است؛ برای ویرایش بیشتر از «کپی برای AI» "
                "یا API در تنظیمات استفاده کنید (ویراستار محلی روی CPU کندتر است: ~۳ تا ۸ توکن/ثانیه)."
            )
        else:
            badge = "Ready · CPU Only"
            headline = (
                f"Your PC ({hw.cpu_cores} CPU cores, {hw.ram_gb:.1f} GB RAM) is ready for fast TinyASR transcription."
            )
            asr_exp = (
                "Transcription: Built-in TinyASR Persian runs very fast on CPU (~38 MB, no GPU needed). "
                "Optional Givia / Whisper runs slower on CPU."
            )
            llm_exp = (
                "Proofreading (Optional): TinyASR output is usually clean out of the box; use «Copy for AI» "
                "or an API proofreader in Settings (local LLM on CPU is slower: ~3–8 tok/s)."
            )
    else:
        tier = "limited"
        if lang == "fa":
            badge = "سبک · فقط CPU (مناسب TinyASR)"
            headline = f"سیستم دارای {hw.ram_gb:.1f} گیگابایت رم و {hw.cpu_cores} هسته بدون کارت گرافیک NVIDIA است."
            asr_exp = "تبدیل گفتار: TinyASR فارسی (پیش‌فرض) کاملاً مناسب این سیستم است (~۴۶ مگابایت رم، بدون نیاز به گرافیک)."
            llm_exp = (
                "ویراستار هوشمند محلی برای این سیستم پیشنهاد نمی‌شود (بسیار کند یا کمبود رم). "
                "در صورت نیاز از «کپی برای AI» یا گزینه API در تنظیمات استفاده کنید."
            )
        else:
            badge = "Light · CPU Only (TinyASR Ready)"
            headline = f"Detected {hw.ram_gb:.1f} GB RAM and {hw.cpu_cores} CPU cores without an NVIDIA GPU."
            asr_exp = "Transcription: Built-in TinyASR Persian runs smoothly on this PC (~46 MB RAM, no GPU required)."
            llm_exp = (
                "Local LLM proofreading is not recommended on this PC (very slow / low RAM). "
                "Use «Copy for AI» or an API proofreader in Settings if needed."
            )

    if hw.free_disk_gb > 0 and hw.free_disk_gb < 10.0:
        if lang == "fa":
            notes.append(f"فضای خالی دیسک کم است ({hw.free_disk_gb:.1f} گیگابایت). برای TinyASR کافی است، اما پیش از دانلود مدل‌های بزرگ Whisper/LLM فضای بیشتری آزاد کنید.")
        else:
            notes.append(f"Low free disk space ({hw.free_disk_gb:.1f} GB). Plenty for TinyASR, but free up space before downloading large Whisper/LLM models.")

    return CompatibilityReport(
        tier=tier,
        badge_text=badge,
        headline=headline,
        asr_expectation=asr_exp,
        llm_expectation=llm_exp,
        notes=notes,
    )

def check_model_fit_warning(
    hw: HardwareProfile,
    min_vram_gb: float,
    min_ram_gb: float,
    disk_gb: float,
    lang: str = "fa",
) -> Optional[str]:
    """Return a non-blocking plain-language warning if hardware may struggle with a model."""
    warnings: list[str] = []

    if hw.free_disk_gb > 0 and hw.free_disk_gb < disk_gb + 0.5:
        if lang == "fa":
            warnings.append(
                f"فضای خالی دیسک ({hw.free_disk_gb:.1f} گیگابایت) ممکن است برای این مدل ({disk_gb:.1f} گیگابایت) کافی نباشد."
            )
        else:
            warnings.append(
                f"Free disk space ({hw.free_disk_gb:.1f} GB) may not be enough for this model ({disk_gb:.1f} GB)."
            )

    if hw.has_nvidia_gpu and hw.vram_gb < min_vram_gb:
        if hw.ram_gb < min_ram_gb:
            if lang == "fa":
                warnings.append(
                    f"حافظه گرافیکی ({hw.vram_gb:.1f} گیگابایت) و رم ({hw.ram_gb:.1f} گیگابایت) کمتر از مقدار پیشنهادی است و اجرا ممکن است بسیار کند باشد."
                )
            else:
                warnings.append(
                    f"VRAM ({hw.vram_gb:.1f} GB) and RAM ({hw.ram_gb:.1f} GB) are below recommended levels; processing may be very slow."
                )
        else:
            if lang == "fa":
                warnings.append(
                    f"حافظه گرافیکی ({hw.vram_gb:.1f} گیگابایت) کمتر از مقدار پیشنهادی ({min_vram_gb:.1f} گیگابایت) است؛ بخشی یا کل مدل روی CPU اجرا خواهد شد."
                )
            else:
                warnings.append(
                    f"VRAM ({hw.vram_gb:.1f} GB) is below recommended ({min_vram_gb:.1f} GB); it may partially or fully run on CPU."
                )
    elif not hw.has_nvidia_gpu and hw.ram_gb < min_ram_gb:
        if lang == "fa":
            warnings.append(
                f"رم سیستم ({hw.ram_gb:.1f} گیگابایت) کمتر از مقدار پیشنهادی ({min_ram_gb:.1f} گیگابایت) است و اجرا ممکن است کند یا ناپایدار باشد."
            )
        else:
            warnings.append(
                f"System RAM ({hw.ram_gb:.1f} GB) is below recommended ({min_ram_gb:.1f} GB); execution may be slow."
            )

    return " ".join(warnings) if warnings else None
