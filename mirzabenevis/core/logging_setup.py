# Copyright (C) 2026 MirzaBenevis Contributors
# License: GPL-3.0-or-later

"""Application logging setup writing full diagnostics to %LOCALAPPDATA%\\MirzaBenevis\\logs."""

from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

from mirzabenevis.core.paths import get_logs_dir

_CONFIGURED = False


def setup_logging(level: int = logging.INFO) -> Path:
    """Configure rotating file logging and return the active log file path."""
    global _CONFIGURED
    log_dir = get_logs_dir()
    log_file = log_dir / "mirzabenevis.log"

    if _CONFIGURED:
        return log_file

    root = logging.getLogger("mirzabenevis")
    root.setLevel(level)

    formatter = logging.Formatter(
        "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    file_handler = RotatingFileHandler(
        log_file,
        maxBytes=5 * 1024 * 1024,
        backupCount=3,
        encoding="utf-8",
    )
    file_handler.setFormatter(formatter)
    root.addHandler(file_handler)

    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)
    console_handler.setLevel(logging.WARNING)
    root.addHandler(console_handler)

    _CONFIGURED = True
    return log_file


def get_logger(name: str) -> logging.Logger:
    if not _CONFIGURED:
        setup_logging()
    return logging.getLogger(f"mirzabenevis.{name}")
