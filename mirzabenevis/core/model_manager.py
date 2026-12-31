# Copyright (C) 2026 MirzaBenevis Contributors
# License: GPL-3.0-or-later

"""On-demand Hugging Face model manager with persistent resume/retry, speed tracking, manual placement detection, and offline mode."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import threading
import time
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Callable, Optional

from mirzabenevis import APP_VERSION
from mirzabenevis.core.logging_setup import get_logger
from mirzabenevis.core.model_registry import ModelKind, ModelSpec
from mirzabenevis.core.paths import get_bundled_models_dir

logger = get_logger("model_manager")

ProgressCallback = Callable[[int, int, str], None]  # downloaded_bytes, total_bytes, status_text


class InstallState(str, Enum):
    NOT_INSTALLED = "not_installed"
    INSTALLED = "installed"
    UPDATE_AVAILABLE = "update_available"
    CORRUPT = "corrupt"


class DownloadCancelledError(Exception):
    """Raised when the user cancels an in-progress download."""


class InsufficientDiskSpaceError(Exception):
    """Raised when free disk space is too low before download starts."""


class ModelIntegrityError(Exception):
    """Raised when downloaded files fail size or hash verification."""


@dataclass
class InstalledModelInfo:
    model_id: str
    path: Path
    state: InstallState
    size_bytes: int = 0
    revision: str = ""
    license_id: str = ""
    manual_install: bool = False
    bundled: bool = False


def enforce_offline_env(offline: bool = True) -> None:
    """Ensure Hugging Face Hub makes zero network calls during offline inference."""
    if offline:
        os.environ["HF_HUB_OFFLINE"] = "1"
        os.environ["TRANSFORMERS_OFFLINE"] = "1"
        os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    else:
        os.environ.pop("HF_HUB_OFFLINE", None)
        os.environ.pop("TRANSFORMERS_OFFLINE", None)
        os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"


def sha256_file(path: Path, chunk_size: int = 1024 * 1024) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            chunk = f.read(chunk_size)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


class ModelManager:
    """Manages local storage, persistent downloads, manual placement detection, verification, and deletion."""

    MAX_FILE_RETRIES = 4

    def __init__(self, models_dir: Path | str) -> None:
        self.models_dir = Path(models_dir)
        self.models_dir.mkdir(parents=True, exist_ok=True)
        (self.models_dir / "asr").mkdir(parents=True, exist_ok=True)
        (self.models_dir / "llm").mkdir(parents=True, exist_ok=True)

    def get_model_dir(self, spec: ModelSpec) -> Path:
        sub = "llm" if spec.kind == ModelKind.LLM_GGUF else "asr"
        return self.models_dir / sub / spec.id

    def get_gguf_path(self, spec: ModelSpec) -> Path:
        """Return the exact GGUF path (falling back to any manually placed .gguf inside model_dir)."""
        model_dir = self.get_model_dir(spec)
        expected = model_dir / spec.gguf_filename
        if expected.is_file():
            return expected
        if model_dir.is_dir():
            ggufs = sorted(
                (p for p in model_dir.glob("*.gguf") if p.is_file() and p.stat().st_size > 0),
                key=lambda p: p.stat().st_size,
                reverse=True,
            )
            if ggufs:
                return ggufs[0]
        return expected

    def _meta_path(self, model_dir: Path) -> Path:
        return model_dir / "model_meta.json"

    def _detect_manual_install(self, spec: ModelSpec, model_dir: Path) -> Optional[InstalledModelInfo]:
        """Auto-detect standard models manually downloaded and placed into the expected subfolder."""
        if not model_dir.is_dir():
            return None

        if spec.kind == ModelKind.ASR_TINYASR:
            from mirzabenevis.engines.tinyasr_engine import find_tinyasr_files

            asr_p, vad_p, _para_p = find_tinyasr_files(model_dir)
            if asr_p is not None and vad_p is not None:
                total_bytes = sum(p.stat().st_size for p in model_dir.rglob("*") if p.is_file())
                if total_bytes > 0:
                    return InstalledModelInfo(
                        model_id=spec.id,
                        path=model_dir,
                        state=InstallState.INSTALLED,
                        size_bytes=total_bytes,
                        revision="manual",
                        license_id=spec.license_id,
                        manual_install=True,
                    )
        elif spec.kind == ModelKind.ASR_CT2:
            if (model_dir / "model.bin").is_file() and (model_dir / "config.json").is_file():
                total_bytes = sum(p.stat().st_size for p in model_dir.rglob("*") if p.is_file())
                if total_bytes > 0:
                    return InstalledModelInfo(
                        model_id=spec.id,
                        path=model_dir,
                        state=InstallState.INSTALLED,
                        size_bytes=total_bytes,
                        revision="manual",
                        license_id=spec.license_id,
                        manual_install=True,
                    )
        elif spec.kind == ModelKind.LLM_GGUF:
            gguf = self.get_gguf_path(spec)
            if gguf.is_file():
                ok, _ = self.validate_custom_gguf_file(gguf)
                if ok:
                    return InstalledModelInfo(
                        model_id=spec.id,
                        path=model_dir,
                        state=InstallState.INSTALLED,
                        size_bytes=gguf.stat().st_size,
                        revision="manual",
                        license_id=spec.license_id,
                        manual_install=True,
                    )
        return None

    def _detect_bundled_install(self, spec: ModelSpec) -> Optional[InstalledModelInfo]:
        """Detect a pre-bundled model shipped in bundled_models/asr/<id> (e.g. TinyASR default)."""
        if spec.kind == ModelKind.ASR_ONLINE:
            return None
        sub = "llm" if spec.kind == ModelKind.LLM_GGUF else "asr"
        bundled_dir = get_bundled_models_dir() / sub / spec.id
        if not bundled_dir.is_dir():
            return None
        detected = self._detect_manual_install(spec, bundled_dir)
        if detected is not None:
            detected.bundled = True
            detected.revision = "bundled"
            return detected
        return None

    def get_install_state(self, spec: ModelSpec) -> InstalledModelInfo:
        if spec.kind == ModelKind.ASR_ONLINE:
            return InstalledModelInfo(spec.id, self.models_dir, InstallState.INSTALLED)

        model_dir = self.get_model_dir(spec)
        meta_file = self._meta_path(model_dir)
        if not model_dir.exists():
            bundled = self._detect_bundled_install(spec)
            if bundled is not None:
                return bundled
            return InstalledModelInfo(spec.id, model_dir, InstallState.NOT_INSTALLED)

        if not meta_file.is_file():
            # Support users who manually downloaded files and placed them in the folder
            manual = self._detect_manual_install(spec, model_dir)
            if manual is not None:
                return manual
            bundled = self._detect_bundled_install(spec)
            if bundled is not None:
                return bundled
            return InstalledModelInfo(spec.id, model_dir, InstallState.NOT_INSTALLED)

        try:
            meta = json.loads(meta_file.read_text(encoding="utf-8"))
        except Exception:
            return InstalledModelInfo(spec.id, model_dir, InstallState.CORRUPT)

        if not self._verify_local_files(spec, model_dir, meta):
            return InstalledModelInfo(spec.id, model_dir, InstallState.CORRUPT)

        total_bytes = sum(
            p.stat().st_size for p in model_dir.rglob("*") if p.is_file()
        )
        return InstalledModelInfo(
            model_id=spec.id,
            path=model_dir,
            state=InstallState.INSTALLED,
            size_bytes=total_bytes,
            revision=meta.get("revision", ""),
            license_id=meta.get("license_id", spec.license_id),
        )

    def _verify_local_files(self, spec: ModelSpec, model_dir: Path, meta: dict) -> bool:
        expected_files: dict[str, dict] = meta.get("files", {})
        if not expected_files:
            return False

        if spec.kind == ModelKind.ASR_TINYASR:
            from mirzabenevis.engines.tinyasr_engine import find_tinyasr_files

            asr_p, vad_p, _para_p = find_tinyasr_files(model_dir)
            if asr_p is None or vad_p is None:
                return False
        elif spec.kind == ModelKind.ASR_CT2:
            if not (model_dir / "model.bin").is_file():
                return False
        elif spec.kind == ModelKind.LLM_GGUF:
            if not (model_dir / spec.gguf_filename).is_file():
                return False

        for rel_name, fmeta in expected_files.items():
            fpath = model_dir / rel_name
            if not fpath.is_file():
                return False
            expected_size = fmeta.get("size")
            if expected_size is not None and fpath.stat().st_size != expected_size:
                return False
        return True

    def check_free_space(self, required_gb: float, safety_margin_gb: float = 0.5) -> None:
        free_bytes = shutil.disk_usage(str(self.models_dir)).free
        eff_margin = min(safety_margin_gb, 0.1) if required_gb < 0.2 else safety_margin_gb
        needed_bytes = int((required_gb + eff_margin) * (1024**3))
        if free_bytes < needed_bytes:
            raise InsufficientDiskSpaceError(
                f"Need {(needed_bytes / (1024**3)):.2f} GB free, "
                f"only {(free_bytes / (1024**3)):.2f} GB available in {self.models_dir}."
            )

    def _write_license_file(self, spec: ModelSpec, model_dir: Path) -> None:
        license_text = (
            f"Model: {spec.name_en}\n"
            f"Hugging Face Repo: https://huggingface.co/{spec.hf_repo_id}\n"
            f"License: {spec.license_id}\n"
            f"License URL: {spec.license_url}\n"
        )
        if spec.upstream_source_repo:
            license_text += f"Upstream Source: https://huggingface.co/{spec.upstream_source_repo}\n"
        (model_dir / "LICENSE.txt").write_text(license_text, encoding="utf-8")

    def download_model(
        self,
        spec: ModelSpec,
        progress_cb: Optional[ProgressCallback] = None,
        cancel_event: Optional[threading.Event] = None,
        downloader_fn: Optional[Callable] = None,
    ) -> InstalledModelInfo:
        """Download a model from Hugging Face with persistent resume/retry, progress, cancel, and integrity checks.

        ``downloader_fn`` can be injected by unit tests to mock network downloads cleanly.
        """
        if spec.kind == ModelKind.ASR_ONLINE:
            return InstalledModelInfo(spec.id, self.models_dir, InstallState.INSTALLED)

        self.check_free_space(spec.size_gb)
        model_dir = self.get_model_dir(spec)
        model_dir.mkdir(parents=True, exist_ok=True)

        if cancel_event and cancel_event.is_set():
            raise DownloadCancelledError("Download cancelled before start.")

        # Allow network strictly for this user-initiated download
        enforce_offline_env(offline=False)
        try:
            if downloader_fn is not None:
                downloaded_files, revision = downloader_fn(
                    spec=spec,
                    target_dir=model_dir,
                    progress_cb=progress_cb,
                    cancel_event=cancel_event,
                )
            else:
                downloaded_files, revision = self._download_via_hf_hub(
                    spec=spec,
                    target_dir=model_dir,
                    progress_cb=progress_cb,
                    cancel_event=cancel_event,
                )

            if cancel_event and cancel_event.is_set():
                raise DownloadCancelledError("Download cancelled by user.")

            # Integrity verification (non-empty files + size/hash record)
            file_manifest: dict[str, dict] = {}
            for rel_name, expected_size in downloaded_files.items():
                fpath = model_dir / rel_name
                if not fpath.is_file():
                    raise ModelIntegrityError(f"Expected file missing after download: {rel_name}")
                actual_size = fpath.stat().st_size
                if actual_size <= 0:
                    raise ModelIntegrityError(f"Downloaded file is empty: {rel_name}")
                if expected_size and actual_size != expected_size:
                    raise ModelIntegrityError(
                        f"Size mismatch for {rel_name}: expected {expected_size}, got {actual_size}"
                    )
                file_manifest[rel_name] = {
                    "size": actual_size,
                    "sha256": sha256_file(fpath) if actual_size < 100 * 1024 * 1024 else "",
                }

            self._write_license_file(spec, model_dir)
            meta = {
                "model_id": spec.id,
                "hf_repo_id": spec.hf_repo_id,
                "license_id": spec.license_id,
                "revision": revision,
                "files": file_manifest,
            }
            tmp_meta = self._meta_path(model_dir).with_suffix(".tmp")
            tmp_meta.write_text(json.dumps(meta, indent=2), encoding="utf-8")
            tmp_meta.replace(self._meta_path(model_dir))

            return self.get_install_state(spec)
        finally:
            enforce_offline_env(offline=True)

    def _download_single_file_persistent(
        self,
        url: str,
        dest: Path,
        part_file: Path,
        expected_size: int,
        base_downloaded: int,
        total_bytes: int,
        rname: str,
        progress_cb: Optional[ProgressCallback],
        cancel_event: Optional[threading.Event],
    ) -> int:
        """Download one file with HTTP Range resume and automatic retry with backoff on network drops."""
        import requests

        ua = f"MirzaBenevis/{APP_VERSION}"
        last_exc: Optional[Exception] = None

        for attempt in range(1, self.MAX_FILE_RETRIES + 1):
            if cancel_event and cancel_event.is_set():
                raise DownloadCancelledError("Download cancelled by user.")

            resume_pos = part_file.stat().st_size if part_file.is_file() else 0
            if expected_size and resume_pos > expected_size:
                resume_pos = 0
                part_file.unlink(missing_ok=True)
            elif expected_size and resume_pos == expected_size:
                part_file.replace(dest)
                if progress_cb:
                    progress_cb(base_downloaded + expected_size, total_bytes, rname)
                return expected_size

            headers = {"User-Agent": ua}
            if resume_pos > 0:
                headers["Range"] = f"bytes={resume_pos}-"

            try:
                with requests.get(url, headers=headers, stream=True, timeout=(20, 45)) as resp:
                    if resp.status_code == 416:
                        resume_pos = 0
                        part_file.unlink(missing_ok=True)
                        with requests.get(url, headers={"User-Agent": ua}, stream=True, timeout=(20, 45)) as resp2:
                            resp2.raise_for_status()
                            self._stream_to_part(
                                resp2, part_file, "wb", 0, base_downloaded, total_bytes, rname, progress_cb, cancel_event
                            )
                    else:
                        resp.raise_for_status()
                        mode = "ab" if (resume_pos > 0 and resp.status_code == 206) else "wb"
                        if mode == "wb":
                            resume_pos = 0
                        self._stream_to_part(
                            resp, part_file, mode, resume_pos, base_downloaded, total_bytes, rname, progress_cb, cancel_event
                        )

                actual = part_file.stat().st_size if part_file.is_file() else 0
                if expected_size and actual < expected_size:
                    raise requests.exceptions.ChunkedEncodingError(
                        f"Incomplete download for {rname}: {actual}/{expected_size} bytes"
                    )

                part_file.replace(dest)
                return expected_size or dest.stat().st_size

            except DownloadCancelledError:
                raise
            except Exception as exc:
                last_exc = exc
                logger.warning(
                    "Download interrupted for %s (attempt %d/%d): %s",
                    rname,
                    attempt,
                    self.MAX_FILE_RETRIES,
                    exc,
                )
                if attempt >= self.MAX_FILE_RETRIES:
                    break
                backoff = min(10, 2 ** attempt)
                cur_pos = part_file.stat().st_size if part_file.is_file() else 0
                if progress_cb:
                    progress_cb(
                        base_downloaded + cur_pos,
                        total_bytes,
                        f"{rname} — retrying ({attempt}/{self.MAX_FILE_RETRIES - 1}) in {backoff}s...",
                    )
                for _ in range(backoff * 5):
                    if cancel_event and cancel_event.is_set():
                        raise DownloadCancelledError("Download cancelled by user.")
                    time.sleep(0.2)

        assert last_exc is not None
        raise last_exc

    @staticmethod
    def _stream_to_part(
        resp,
        part_file: Path,
        mode: str,
        resume_pos: int,
        base_downloaded: int,
        total_bytes: int,
        rname: str,
        progress_cb: Optional[ProgressCallback],
        cancel_event: Optional[threading.Event],
    ) -> None:
        written = resume_pos
        with part_file.open(mode) as fh:
            for chunk in resp.iter_content(chunk_size=1024 * 512):
                if cancel_event and cancel_event.is_set():
                    raise DownloadCancelledError("Download cancelled by user.")
                if chunk:
                    fh.write(chunk)
                    written += len(chunk)
                    if progress_cb:
                        progress_cb(base_downloaded + written, total_bytes, rname)

    def _download_via_hf_hub(
        self,
        spec: ModelSpec,
        target_dir: Path,
        progress_cb: Optional[ProgressCallback],
        cancel_event: Optional[threading.Event],
    ) -> tuple[dict[str, int], str]:
        """Download files from Hugging Face Hub with persistent streaming resume + retry + cancellation."""
        from huggingface_hub import HfApi, hf_hub_url  # type: ignore

        api = HfApi()
        info = api.model_info(spec.hf_repo_id, files_metadata=True)
        revision = getattr(info, "sha", "") or "main"

        selected_siblings = []
        for s in info.siblings or []:
            rname = s.rfilename
            if spec.allow_patterns:
                if rname in spec.allow_patterns:
                    selected_siblings.append(s)
            else:
                selected_siblings.append(s)

        if not selected_siblings:
            raise ModelIntegrityError(
                f"No matching files found in {spec.hf_repo_id} for patterns {spec.allow_patterns}"
            )

        total_bytes = sum((getattr(s, "size", 0) or 0) for s in selected_siblings)
        downloaded_total = 0
        file_sizes: dict[str, int] = {}

        for s in selected_siblings:
            if cancel_event and cancel_event.is_set():
                raise DownloadCancelledError("Download cancelled by user.")

            rname = s.rfilename
            expected_size = getattr(s, "size", 0) or 0
            dest = target_dir / rname
            dest.parent.mkdir(parents=True, exist_ok=True)
            part_file = dest.with_suffix(dest.suffix + ".part")

            if dest.is_file() and expected_size and dest.stat().st_size == expected_size:
                downloaded_total += expected_size
                file_sizes[rname] = expected_size
                if progress_cb:
                    progress_cb(downloaded_total, total_bytes, rname)
                continue

            url = hf_hub_url(repo_id=spec.hf_repo_id, filename=rname, revision=revision)
            final_size = self._download_single_file_persistent(
                url=url,
                dest=dest,
                part_file=part_file,
                expected_size=expected_size,
                base_downloaded=downloaded_total,
                total_bytes=total_bytes,
                rname=rname,
                progress_cb=progress_cb,
                cancel_event=cancel_event,
            )
            downloaded_total += final_size
            file_sizes[rname] = final_size

        return file_sizes, revision

    def delete_model(self, spec: ModelSpec) -> None:
        model_dir = self.get_model_dir(spec)
        if model_dir.exists():
            shutil.rmtree(model_dir, ignore_errors=True)

    def validate_custom_ct2_dir(self, folder: Path | str) -> tuple[bool, str]:
        """Validate a user-supplied local CTranslate2 Whisper folder."""
        p = Path(folder)
        if not p.is_dir():
            return False, "Selected path is not a directory."
        if not (p / "model.bin").is_file():
            return False, "Missing model.bin (not a CTranslate2 model directory)."
        if not (p / "config.json").is_file():
            return False, "Missing config.json in model directory."
        return True, "Valid CTranslate2 Whisper model directory."

    def validate_custom_gguf_file(self, file_path: Path | str) -> tuple[bool, str]:
        """Validate a user-supplied local GGUF LLM file (extension + GGUF magic header)."""
        p = Path(file_path)
        if not p.is_file():
            return False, "Selected path is not a file."
        if p.suffix.lower() != ".gguf":
            return False, "Selected file must have a .gguf extension."
        try:
            if p.stat().st_size < 16:
                return False, "Selected GGUF file is empty or too small."
            with p.open("rb") as fh:
                magic = fh.read(4)
            if magic != b"GGUF":
                return False, "Invalid GGUF file header (missing GGUF signature)."
        except OSError as exc:
            return False, f"Cannot read GGUF file: {exc}"
        return True, "Valid GGUF model file."

    def check_update_available(self, spec: ModelSpec) -> InstallState:
        """Check Hugging Face (user-initiated only) whether a newer revision exists."""
        info = self.get_install_state(spec)
        if info.state != InstallState.INSTALLED or not spec.hf_repo_id or info.manual_install:
            return info.state
        enforce_offline_env(offline=False)
        try:
            from huggingface_hub import HfApi  # type: ignore

            remote = HfApi().model_info(spec.hf_repo_id)
            remote_sha = getattr(remote, "sha", "") or ""
            if remote_sha and info.revision and remote_sha != info.revision:
                return InstallState.UPDATE_AVAILABLE
            return InstallState.INSTALLED
        except Exception as exc:
            logger.warning("Update check failed for %s: %s", spec.id, exc)
            return info.state
        finally:
            enforce_offline_env(offline=True)
