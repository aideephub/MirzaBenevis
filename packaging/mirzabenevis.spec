# -*- mode: python ; coding: utf-8 -*-
# PyInstaller spec for MirzaBenevis (Windows 10/11 x64)
# Supports MIRZABENEVIS_VARIANT=lean (default), cpu, or cuda.
# - lean: bundles TinyASR (bin/tinyasr.dll + bundled_models) + bin/ffmpeg.exe only.
# - cpu:  adds faster-whisper/ctranslate2 + optional bin/llama-server.exe.
# - cuda: adds NVIDIA cuBLAS/cuDNN DLLs for GPU Whisper & local LLM.

from pathlib import Path
import importlib.util
import os
import sys

from PyInstaller.utils.hooks import collect_submodules

ROOT = Path(SPECPATH).parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

BIN_DIR = ROOT / "bin"
VARIANT = os.environ.get("MIRZABENEVIS_VARIANT", "lean").strip().lower()

# Note: Place assets under "assets/" (never "mirzabenevis/assets/") so PyInstaller 6
# never creates an _internal/mirzabenevis/ folder that shadows the frozen package!
datas = [
    (str(ROOT / "mirzabenevis" / "assets" / "fonts"), "assets/fonts"),
    (str(ROOT / "LICENSE"), "."),
    (str(ROOT / "THIRD_PARTY_LICENSES.md"), "."),
]
for _icon_file in ("icon.png", "icon.ico"):
    _ip = ROOT / "mirzabenevis" / "assets" / _icon_file
    if _ip.is_file():
        datas.append((str(_ip), "assets"))
if (ROOT / "bundled_models").is_dir():
    datas.append((str(ROOT / "bundled_models"), "bundled_models"))

binaries = []
if BIN_DIR.is_dir():
    if VARIANT == "lean":
        # Strictly include only lean runtime binaries so dev llama-server/CUDA DLLs never bloat the package
        for _fname in ("ffmpeg.exe", "tinyasr.dll"):
            _item = BIN_DIR / _fname
            if _item.is_file():
                binaries.append((str(_item), "bin"))
    else:
        for _item in BIN_DIR.iterdir():
            if _item.is_file() and _item.suffix.lower() in (".exe", ".dll"):
                binaries.append((str(_item), "bin"))

if VARIANT == "cuda":
    for _mod in ("nvidia.cublas", "nvidia.cudnn", "nvidia.cuda_nvrtc", "nvidia.cuda_runtime"):
        _sp = importlib.util.find_spec(_mod)
        if _sp and _sp.submodule_search_locations:
            for _loc in _sp.submodule_search_locations:
                _bdir = Path(_loc) / "bin"
                if _bdir.is_dir():
                    for _dll in _bdir.glob("*.dll"):
                        binaries.append((str(_dll), "cuda_dlls"))

_app_submodules = collect_submodules("mirzabenevis")

if VARIANT == "lean":
    hiddenimports = _app_submodules + [
        "huggingface_hub",
        "psutil",
        "requests",
    ]
    excludes = [
        "torch",
        "torchvision",
        "torchaudio",
        "faster_whisper",
        "ctranslate2",
        "onnxruntime",
        "av",
        "numpy",
        "nvidia",
        "pynvml",
        "tokenizers",
        "tkinter",
        "matplotlib",
        "scipy",
    ]
else:
    hiddenimports = _app_submodules + [
        "faster_whisper",
        "mirzabenevis.engines.asr_worker",
        "ctranslate2",
        "huggingface_hub",
        "psutil",
        "pynvml",
        "requests",
    ]
    excludes = [
        "torch",
        "torchvision",
        "torchaudio",
        "tkinter",
        "matplotlib",
        "scipy",
    ]

a = Analysis(
    [str(ROOT / "main.py")],
    pathex=[str(ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
)

if VARIANT == "lean":
    _LEAN_BLOCKED_DLL_PREFIXES = (
        "cublas",
        "cudnn",
        "cudart",
        "nvrtc",
        "cufft",
        "curand",
        "cusolver",
        "cusparse",
        "libscipy_openblas",
        "libopenblas",
    )
    a.binaries = [
        b for b in a.binaries
        if not Path(b[0]).name.lower().startswith(_LEAN_BLOCKED_DLL_PREFIXES)
    ]

pyz = PYZ(a.pure)

_ico = ROOT / "mirzabenevis" / "assets" / "icon.ico"

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="MirzaBenevis",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    icon=str(_ico) if _ico.is_file() else None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="MirzaBenevis",
)
