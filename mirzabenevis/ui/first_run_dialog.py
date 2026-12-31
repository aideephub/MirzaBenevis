# Copyright (C) 2026 MirzaBenevis Contributors
# License: GPL-3.0-or-later

"""Guided First-Run Setup Wizard: hardware summary, approximate speed caveat, runtime check, and optional LLM download."""

from __future__ import annotations

import shutil
from typing import Optional

from PyQt5.QtWidgets import (
    QComboBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from mirzabenevis.core.config import AppConfig, ConfigStore
from mirzabenevis.core.hardware import (
    HardwareProfile,
    build_compatibility_report,
    recommend_asr_model_id,
)
from mirzabenevis.core.model_manager import ModelManager
from mirzabenevis.core.model_registry import LLM_MODELS, ModelKind, ModelSpec, get_model_by_id
from mirzabenevis.core.paths import get_bundled_binary, get_bundled_library
from mirzabenevis.i18n.strings import Translator
from mirzabenevis.ui.system_info_dialog import tier_badge_object_name
from mirzabenevis.ui.theme import fit_window_to_screen
from mirzabenevis.ui.workers import DownloadWorker


class FirstRunDialog(QDialog):
    def __init__(
        self,
        config: AppConfig,
        store: ConfigStore,
        manager: ModelManager,
        hw: HardwareProfile,
        tr: Translator,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.config = config
        self.store = store
        self.manager = manager
        self.hw = hw
        self.tr = tr
        self.worker: Optional[DownloadWorker] = None
        self._download_queue: list[ModelSpec] = []
        self._queue_index = 0

        rec_id = recommend_asr_model_id(hw)
        self.asr_spec = get_model_by_id(rec_id)
        report = build_compatibility_report(hw, lang=tr.lang)

        self.setWindowTitle(tr.t("first_run_title"))
        fit_window_to_screen(self, 740, 640, min_w=600, min_h=500)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(20, 18, 20, 18)
        outer.setSpacing(12)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)

        body = QWidget()
        root = QVBoxLayout(body)
        root.setContentsMargins(4, 4, 4, 4)
        root.setSpacing(12)

        # Header
        hdr = QHBoxLayout()
        lbl_title = QLabel(tr.t("first_run_title"))
        lbl_title.setObjectName("TitleLabel")
        lbl_badge = QLabel(report.badge_text)
        lbl_badge.setObjectName(tier_badge_object_name(report.tier))
        hdr.addWidget(lbl_title, 1)
        hdr.addWidget(lbl_badge)
        root.addLayout(hdr)

        lbl_desc = QLabel(tr.t("first_run_desc"))
        lbl_desc.setWordWrap(True)
        root.addWidget(lbl_desc)

        # 1. Hardware & Approximate Speed Summary
        hw_card = QFrame()
        hw_card.setObjectName("InfoBanner")
        hv = QVBoxLayout(hw_card)
        hv.setContentsMargins(14, 12, 14, 12)
        hv.setSpacing(6)

        lbl_hw = QLabel(hw.summary_fa() if tr.lang == "fa" else hw.summary_en())
        lbl_hw.setWordWrap(True)
        lbl_hw.setStyleSheet("font-weight: 700; font-size: 13px;")
        lbl_asr_exp = QLabel(f"• {report.asr_expectation}")
        lbl_asr_exp.setWordWrap(True)
        lbl_llm_exp = QLabel(f"• {report.llm_expectation}")
        lbl_llm_exp.setWordWrap(True)
        lbl_caveat = QLabel(tr.t("first_run_speed_caveat"))
        lbl_caveat.setObjectName("MutedLabel")
        lbl_caveat.setWordWrap(True)
        lbl_caveat.setStyleSheet("font-size: 12px;")
        hv.addWidget(lbl_hw)
        hv.addWidget(lbl_asr_exp)
        hv.addWidget(lbl_llm_exp)
        hv.addWidget(lbl_caveat)
        root.addWidget(hw_card)

        # 2. Required Minimum (ASR Model)
        if self.asr_spec:
            req_card = QFrame()
            req_card.setObjectName("Card")
            rv = QVBoxLayout(req_card)
            rv.setContentsMargins(16, 12, 16, 12)
            rv.setSpacing(6)

            lbl_req_hdr = QLabel(tr.t("first_run_required_title"))
            lbl_req_hdr.setObjectName("SectionLabel")
            name = self.asr_spec.name_fa if tr.lang == "fa" else self.asr_spec.name_en
            note = self.asr_spec.note_fa if tr.lang == "fa" else self.asr_spec.note_en
            lbl_m = QLabel(f"✓ {name} (~{self.asr_spec.size_gb:.2f} GB)")
            lbl_m.setStyleSheet("font-weight: 700;")
            lbl_n = QLabel(note)
            lbl_n.setObjectName("MutedLabel")
            lbl_n.setWordWrap(True)
            lbl_s = QLabel(
                tr.t(
                    "mm_specs_fmt",
                    disk=self.asr_spec.size_gb,
                    vram=self.asr_spec.min_vram_gb,
                    ram=self.asr_spec.min_ram_gb,
                    lic=self.asr_spec.license_id,
                )
            )
            lbl_s.setObjectName("MutedLabel")
            lbl_s.setStyleSheet("font-size: 12px;")
            rv.addWidget(lbl_req_hdr)
            rv.addWidget(lbl_m)
            rv.addWidget(lbl_n)
            rv.addWidget(lbl_s)
            root.addWidget(req_card)

        # 3. Local Runtime Check (ffmpeg & llama-server)
        rt_card = QFrame()
        rt_card.setObjectName("Card")
        rtv = QVBoxLayout(rt_card)
        rtv.setContentsMargins(16, 12, 16, 12)
        rtv.setSpacing(5)

        lbl_rt = QLabel(tr.t("first_run_runtime_title"))
        lbl_rt.setObjectName("SectionLabel")
        rtv.addWidget(lbl_rt)

        has_ffmpeg = bool(get_bundled_binary("ffmpeg") or shutil.which("ffmpeg"))
        has_tinyasr = bool(get_bundled_library("tinyasr"))
        has_llama = bool(get_bundled_binary("llama-server") or shutil.which("llama-server"))

        if tr.lang == "fa":
            ff_line = f"{'✓' if has_ffmpeg else '⚠'} ffmpeg: {'آماده' if has_ffmpeg else 'یافت نشد (فایل ffmpeg.exe را در پوشه bin قرار دهید)'}"
            ta_status_fa = "آماده (موتور پیش‌فرض فارسی)" if has_tinyasr else "یافت نشد (اسکریپت scripts\\setup_tinyasr.ps1 را اجرا کنید)"
            ta_line = f"{'✓' if has_tinyasr else '⚠'} tinyasr.dll: {ta_status_fa}"
            ll_line = f"{'✓' if has_llama else '○'} llama-server (اختیاری): {'آماده' if has_llama else 'نصب نشده — فقط برای ویراستار محلی GGUF لازم است (برای TinyASR یا API نیاز نیست)'}"
        else:
            ff_line = f"{'✓' if has_ffmpeg else '⚠'} ffmpeg: {'Ready' if has_ffmpeg else 'Missing (place ffmpeg.exe in bin/)'}"
            ta_status_en = "Ready (default fast CPU Persian engine)" if has_tinyasr else "Missing (run scripts\\setup_tinyasr.ps1)"
            ta_line = f"{'✓' if has_tinyasr else '⚠'} tinyasr.dll: {ta_status_en}"
            ll_line = f"{'✓' if has_llama else '○'} llama-server (optional): {'Ready' if has_llama else 'Not installed — only needed for local GGUF LLM (not needed for TinyASR or Cloud API)'}"

        for line in (ff_line, ta_line, ll_line):
            lbl_item = QLabel(line)
            lbl_item.setWordWrap(True)
            rtv.addWidget(lbl_item)
        root.addWidget(rt_card)

        # 4. Optional Local Proofreader Selector
        opt_card = QFrame()
        opt_card.setObjectName("AccentCard")
        ov = QVBoxLayout(opt_card)
        ov.setContentsMargins(16, 12, 16, 12)
        ov.setSpacing(8)

        lbl_opt = QLabel(tr.t("first_run_optional_llm_title"))
        lbl_opt.setObjectName("AccentSectionLabel")
        ov.addWidget(lbl_opt)

        self.cb_opt_llm = QComboBox()
        self.cb_opt_llm.addItem(tr.t("first_run_no_llm"), "")
        for spec in LLM_MODELS:
            label = spec.name_fa if tr.lang == "fa" else spec.name_en
            self.cb_opt_llm.addItem(f"{label} (~{spec.size_gb:.2f} GB)", spec.id)
        self.cb_opt_llm.currentIndexChanged.connect(self._update_total_size)
        ov.addWidget(self.cb_opt_llm)

        self.lbl_total = QLabel()
        self.lbl_total.setStyleSheet("font-weight: 700;")
        ov.addWidget(self.lbl_total)
        root.addWidget(opt_card)

        # 5. VPN & Resume Tip
        lbl_vpn = QLabel(tr.t("first_run_vpn_tip"))
        lbl_vpn.setObjectName("BadgeInfo")
        lbl_vpn.setWordWrap(True)
        root.addWidget(lbl_vpn)

        # Progress bar & status
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.hide()
        root.addWidget(self.progress)

        self.lbl_status = QLabel("")
        self.lbl_status.setObjectName("MutedLabel")
        self.lbl_status.setWordWrap(True)
        root.addWidget(self.lbl_status)

        root.addStretch(1)
        scroll.setWidget(body)
        outer.addWidget(scroll, 1)

        # Footer buttons
        btns = QHBoxLayout()
        self.btn_skip = QPushButton(tr.t("first_run_skip_btn"))
        self.btn_skip.clicked.connect(self._on_skip)
        self.btn_download = QPushButton()
        self.btn_download.setObjectName("PrimaryButton")
        self.btn_download.clicked.connect(self._on_download)
        self.btn_cancel = QPushButton(tr.t("cancel_btn"))
        self.btn_cancel.clicked.connect(self._on_cancel)
        self.btn_cancel.hide()

        btns.addWidget(self.btn_skip)
        btns.addStretch(1)
        btns.addWidget(self.btn_cancel)
        btns.addWidget(self.btn_download)
        outer.addLayout(btns)

        self._update_total_size()

    def _selected_specs(self) -> list[ModelSpec]:
        specs: list[ModelSpec] = []
        if self.asr_spec:
            specs.append(self.asr_spec)
        llm_id = str(self.cb_opt_llm.currentData() or "")
        if llm_id:
            llm_spec = get_model_by_id(llm_id)
            if llm_spec:
                specs.append(llm_spec)
        return specs

    def _update_total_size(self) -> None:
        total_gb = sum(s.size_gb for s in self._selected_specs())
        self.lbl_total.setText(self.tr.t("first_run_total_fmt", gb=total_gb))
        self.btn_download.setText(self.tr.t("first_run_download_btn", gb=total_gb))

    def _on_download(self) -> None:
        if not self._download_queue:
            self._download_queue = self._selected_specs()
            self._queue_index = 0
        if not self._download_queue:
            self._on_skip()
            return

        self.cb_opt_llm.setEnabled(False)
        self.btn_download.hide()
        self.btn_skip.setEnabled(False)
        self.btn_cancel.show()
        self.progress.setValue(0)
        self.progress.show()
        self._start_next_download()

    def _start_next_download(self) -> None:
        if self._queue_index >= len(self._download_queue):
            self.config.first_run_completed = True
            self.store.save(self.config)
            self.accept()
            return

        spec = self._download_queue[self._queue_index]
        self.worker = DownloadWorker(self.manager, spec, lang=self.tr.lang)
        self.worker.progress.connect(self._on_progress)
        self.worker.finished_ok.connect(self._on_item_done)
        self.worker.failed.connect(self._on_failed)
        self.worker.cancelled.connect(self._on_cancelled)
        self.worker.start()

    def _on_progress(self, pct: int, msg: str) -> None:
        step = f"[{self._queue_index + 1}/{len(self._download_queue)}] " if len(self._download_queue) > 1 else ""
        self.progress.setValue(pct)
        self.lbl_status.setText(f"{step}{msg}")

    def _on_item_done(self, model_id: str) -> None:
        spec = get_model_by_id(model_id)
        if spec and spec.kind == ModelKind.LLM_GGUF:
            self.config.selected_llm_model_id = model_id
            self.config.visible_llm_models[model_id] = True
        else:
            self.config.selected_asr_model_id = model_id
            self.config.visible_asr_models[model_id] = True
        self.store.save(self.config)

        self._queue_index += 1
        self._start_next_download()

    def _on_failed(self, _model_id: str, err: str) -> None:
        self.btn_cancel.hide()
        self.btn_skip.setEnabled(True)
        self.btn_download.setText(self.tr.t("mm_retry"))
        self.btn_download.show()
        self.lbl_status.setText(err)

    def _on_cancelled(self, _model_id: str) -> None:
        self._download_queue = []
        self._queue_index = 0
        self.cb_opt_llm.setEnabled(True)
        self.btn_cancel.hide()
        self.progress.hide()
        self.btn_skip.setEnabled(True)
        self._update_total_size()
        self.btn_download.show()
        self.lbl_status.setText("")

    def _on_cancel(self) -> None:
        if self.worker and self.worker.isRunning():
            self.worker.cancel()

    def _on_skip(self) -> None:
        self.config.first_run_completed = True
        self.store.save(self.config)
        self.accept()
