# Copyright (C) 2026 MirzaBenevis Contributors
# License: GPL-3.0-or-later

import os
import threading
from pathlib import Path

import pytest

from mirzabenevis.core.model_manager import (
    DownloadCancelledError,
    InstallState,
    ModelIntegrityError,
    ModelManager,
)
from mirzabenevis.core.model_registry import get_model_by_id


def test_mock_download_writes_license_and_verifies_integrity(tmp_path: Path):
    manager = ModelManager(tmp_path)
    spec = get_model_by_id("givia-persian-v3-turbo-ct2")
    assert spec is not None
    assert manager.get_install_state(spec).state == InstallState.NOT_INSTALLED

    progress_events = []

    def fake_downloader(spec, target_dir: Path, progress_cb, cancel_event):
        (target_dir / "model.bin").write_bytes(b"ct2-weights-bytes")
        (target_dir / "config.json").write_text('{"ok": true}', encoding="utf-8")
        if progress_cb:
            progress_cb(100, 100, "model.bin")
        return {"model.bin": 17, "config.json": 12}, "abc123"

    info = manager.download_model(
        spec,
        progress_cb=lambda d, t, s: progress_events.append((d, t, s)),
        downloader_fn=fake_downloader,
    )
    assert info.state == InstallState.INSTALLED
    assert info.revision == "abc123"
    assert (info.path / "LICENSE.txt").is_file()
    assert "CC-BY-4.0" in (info.path / "LICENSE.txt").read_text(encoding="utf-8")
    assert len(progress_events) == 1
    # Offline env must be restored immediately after download finishes
    assert os.environ.get("HF_HUB_OFFLINE") == "1"

    # Corrupting model.bin should be caught as CORRUPT
    (info.path / "model.bin").write_bytes(b"x")
    assert manager.get_install_state(spec).state == InstallState.CORRUPT

    # Deleting resets to NOT_INSTALLED
    manager.delete_model(spec)
    assert manager.get_install_state(spec).state == InstallState.NOT_INSTALLED


def test_download_cancel_and_integrity_error(tmp_path: Path):
    manager = ModelManager(tmp_path)
    spec = get_model_by_id("whisper-base-ct2")
    assert spec is not None

    cancel = threading.Event()
    cancel.set()
    with pytest.raises(DownloadCancelledError):
        manager.download_model(spec, cancel_event=cancel)

    def bad_size_downloader(spec, target_dir: Path, progress_cb, cancel_event):
        (target_dir / "model.bin").write_bytes(b"short")
        return {"model.bin": 9999}, "rev1"

    with pytest.raises(ModelIntegrityError):
        manager.download_model(spec, downloader_fn=bad_size_downloader)


def test_validate_custom_ct2_dir(tmp_path: Path):
    manager = ModelManager(tmp_path)
    empty_dir = tmp_path / "empty"
    empty_dir.mkdir()
    assert manager.validate_custom_ct2_dir(empty_dir)[0] is False

    good_dir = tmp_path / "taraneh_ct2"
    good_dir.mkdir()
    (good_dir / "model.bin").write_bytes(b"123")
    (good_dir / "config.json").write_text("{}", encoding="utf-8")
    assert manager.validate_custom_ct2_dir(good_dir)[0] is True
