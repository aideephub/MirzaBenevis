# Copyright (C) 2026 MirzaBenevis Contributors
# License: GPL-3.0-or-later

"""Cross-platform path helpers with Windows %LOCALAPPDATA% defaults.

Never writes into Program Files or the installation directory.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from mirzabenevis import APP_NAME


def get_app_data_dir() -> Path:
    """Return writable user application data directory.

    On Windows: %LOCALAPPDATA%\\MirzaBenevis
    On Linux/macOS: ~/.local/share/MirzaBenevis (or XDG_DATA_HOME)
    """
    if os.name == "nt":
        local_app_data = os.environ.get("LOCALAPPDATA")
        if local_app_data:
            base = Path(local_app_data) / APP_NAME
        else:
            base = Path.home() / "AppData" / "Local" / APP_NAME
    else:
        xdg = os.environ.get("XDG_DATA_HOME")
        base = (Path(xdg) if xdg else Path.home() / ".local" / "share") / APP_NAME
    base.mkdir(parents=True, exist_ok=True)
    return base


def get_default_models_dir() -> Path:
    """Default models folder: %LOCALAPPDATA%\\MirzaBenevis\\models."""
    d = get_app_data_dir() / "models"
    d.mkdir(parents=True, exist_ok=True)
    return d


def get_bundled_models_dir() -> Path:
    """Return read-only bundled_models directory next to the app/executable if shipped."""
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        cand = exe_dir / "bundled_models"
        if cand.is_dir():
            return cand
    return get_resource_path("bundled_models")


def get_logs_dir() -> Path:
    """Default logs folder: %LOCALAPPDATA%\\MirzaBenevis\\logs."""
    d = get_app_data_dir() / "logs"
    d.mkdir(parents=True, exist_ok=True)
    return d


def get_checkpoints_dir() -> Path:
    """Internal hidden checkpoints folder: %LOCALAPPDATA%\\MirzaBenevis\\checkpoints."""
    d = get_app_data_dir() / "checkpoints"
    d.mkdir(parents=True, exist_ok=True)
    return d


def get_config_path() -> Path:
    """Path to the persistent JSON configuration file."""
    return get_app_data_dir() / "config.json"


def get_default_output_dir() -> Path:
    """Default folder for generated transcripts (Desktop/MirzaBenevis)."""
    desktop = Path.home() / "Desktop"
    base = (desktop if desktop.exists() else Path.home()) / APP_NAME
    base.mkdir(parents=True, exist_ok=True)
    return base


def get_resource_path(relative_path: str) -> Path:
    """Resolve bundled assets cleanly in both source and PyInstaller 6 frozen builds."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        base = Path(sys._MEIPASS)  # type: ignore[attr-defined]
        # PyInstaller 6 extracts datas into _internal/; avoid creating _internal/mirzabenevis/
        # which would shadow the frozen mirzabenevis Python package.
        if relative_path.startswith("mirzabenevis/"):
            alt = base / relative_path[len("mirzabenevis/") :]
            if alt.exists():
                return alt
        return base / relative_path
    base = Path(__file__).resolve().parent.parent.parent
    return base / relative_path


def get_bundled_binary(name: str) -> Path | None:
    """Locate a bundled executable (e.g. ffmpeg.exe, llama-server.exe) if present."""
    exe_names = [f"{name}.exe", name] if os.name == "nt" else [name]

    roots = [get_resource_path("bin"), get_resource_path(".")]
    if getattr(sys, "frozen", False):
        roots.insert(0, Path(sys.executable).resolve().parent)
        roots.insert(1, Path(sys.executable).resolve().parent / "bin")

    for root in roots:
        for exe in exe_names:
            p = root / exe
            if p.is_file():
                return p
    return None


def get_bundled_library(name: str) -> Path | None:
    """Locate a bundled shared library (e.g. tinyasr.dll, libtinyasr.so, libtinyasr.dylib)."""
    if os.name == "nt":
        lib_names = [f"{name}.dll", f"lib{name}.dll"]
    elif sys.platform == "darwin":
        lib_names = [f"lib{name}.dylib", f"{name}.dylib"]
    else:
        lib_names = [f"lib{name}.so", f"{name}.so"]

    roots = [get_resource_path("bin"), get_resource_path(".")]
    if getattr(sys, "frozen", False):
        roots.insert(0, Path(sys.executable).resolve().parent)
        roots.insert(1, Path(sys.executable).resolve().parent / "bin")

    for root in roots:
        for lib in lib_names:
            p = root / lib
            if p.is_file():
                return p
    return None


def get_app_icon_path(prefer_ico: bool = False) -> Path | None:
    """Locate the bundled MirzaBenevis application icon (.ico or .png)."""
    candidates = (
        ("mirzabenevis/assets/icon.ico", "mirzabenevis/assets/icon.png")
        if prefer_ico
        else ("mirzabenevis/assets/icon.png", "mirzabenevis/assets/icon.ico")
    )
    for rel in candidates:
        p = get_resource_path(rel)
        if p.is_file():
            return p
    return None
