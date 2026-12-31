# Copyright (C) 2026 MirzaBenevis Contributors
# License: GPL-3.0-or-later

"""Model Manager dialog: resumable HF downloads with speed/ETA, local CT2 & GGUF import, and Manual Download Guide."""

from __future__ import annotations

import os
import platform
import re
import subprocess
from pathlib import Path
from typing import Optional

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QCheckBox,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QTabWidget,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from mirzabenevis.core.config import AppConfig, ConfigStore
from mirzabenevis.core.hardware import (
    HardwareProfile,
    build_compatibility_report,
    check_model_fit_warning,
    recommend_asr_model_id,
    recommend_llm_model_id,
)
from mirzabenevis.core.model_manager import InstallState, ModelManager
from mirzabenevis.core.model_registry import (
    ASR_MODELS,
    LLM_MODELS,
    ModelKind,
    ModelSpec,
    get_hf_direct_file_url,
    get_hf_repo_url,
)
from mirzabenevis.i18n.strings import Translator
from mirzabenevis.ui.system_info_dialog import tier_badge_object_name
from mirzabenevis.ui.theme import fit_window_to_screen
from mirzabenevis.ui.workers import DownloadWorker


def _open_folder(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    if platform.system() == "Windows":
        os.startfile(str(path))  # type: ignore[attr-defined]
    elif platform.system() == "Darwin":
        subprocess.Popen(["open", str(path)])
    else:
        subprocess.Popen(["xdg-open", str(path)])


class _ModelCard(QFrame):
    """Visual card representing one downloadable or online model."""

    def __init__(
        self,
        spec: ModelSpec,
        config: AppConfig,
        store: ConfigStore,
        manager: ModelManager,
        hw: HardwareProfile,
        tr: Translator,
        is_recommended: bool,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("Card")
        self.spec = spec
        self.config = config
        self.store = store
        self.manager = manager
        self.hw = hw
        self.tr = tr
        self.worker: Optional[DownloadWorker] = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(8)

        # Header row: Name + Status Badge
        top = QHBoxLayout()
        name_text = spec.name_fa if tr.lang == "fa" else spec.name_en
        if is_recommended:
            name_text = f"★ {name_text}"
        self.lbl_name = QLabel(name_text)
        self.lbl_name.setObjectName("SectionLabel")
        self.lbl_name.setWordWrap(True)
        top.addWidget(self.lbl_name, 1)

        self.lbl_status = QLabel()
        top.addWidget(self.lbl_status)
        layout.addLayout(top)

        # Plain-language note
        note = spec.note_fa if tr.lang == "fa" else spec.note_en
        lbl_note = QLabel(note)
        lbl_note.setObjectName("MutedLabel")
        lbl_note.setWordWrap(True)
        layout.addWidget(lbl_note)

        # Specs & license line
        if spec.kind != ModelKind.ASR_ONLINE:
            specs_txt = tr.t(
                "mm_specs_fmt",
                disk=spec.size_gb,
                vram=spec.min_vram_gb,
                ram=spec.min_ram_gb,
                lic=spec.license_id,
            )
            lbl_specs = QLabel(specs_txt)
            lbl_specs.setStyleSheet("font-size: 12px; color: #4B5563;")
            lbl_specs.setWordWrap(True)
            layout.addWidget(lbl_specs)

            warn = check_model_fit_warning(
                hw, spec.min_vram_gb, spec.min_ram_gb, spec.size_gb, lang=tr.lang
            )
            if warn:
                lbl_warn = QLabel(f"⚠ {warn}")
                lbl_warn.setObjectName("BadgeWarn")
                lbl_warn.setWordWrap(True)
                layout.addWidget(lbl_warn)

        # Download progress bar (hidden until active)
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.hide()
        layout.addWidget(self.progress)

        self.lbl_prog = QLabel()
        self.lbl_prog.setObjectName("MutedLabel")
        self.lbl_prog.setWordWrap(True)
        self.lbl_prog.hide()
        layout.addWidget(self.lbl_prog)

        # Action row
        actions = QHBoxLayout()
        self.chk_show = QCheckBox(
            tr.t("mm_enable_online") if spec.kind == ModelKind.ASR_ONLINE else tr.t("mm_show_in_main")
        )
        self.chk_show.stateChanged.connect(self._on_visibility_changed)
        actions.addWidget(self.chk_show, 1)

        self.btn_download = QPushButton(tr.t("mm_download"))
        self.btn_download.setObjectName("PrimaryButton")
        self.btn_download.setStyleSheet("padding: 7px 16px; font-size: 13px;")
        self.btn_download.clicked.connect(self._on_download_clicked)

        self.btn_cancel = QPushButton(tr.t("cancel_btn"))
        self.btn_cancel.clicked.connect(self._on_cancel_clicked)
        self.btn_cancel.hide()

        self.btn_delete = QPushButton(tr.t("mm_delete"))
        self.btn_delete.clicked.connect(self._on_delete_clicked)

        if spec.kind != ModelKind.ASR_ONLINE:
            actions.addWidget(self.btn_download)
            actions.addWidget(self.btn_cancel)
            actions.addWidget(self.btn_delete)
        layout.addLayout(actions)

        self.refresh_state()

    def refresh_state(self) -> None:
        if self.spec.kind == ModelKind.ASR_ONLINE:
            self.lbl_status.setText(self.tr.t("mm_online_warning"))
            self.lbl_status.setObjectName("BadgeWarn")
            self.lbl_status.style().unpolish(self.lbl_status)
            self.lbl_status.style().polish(self.lbl_status)
            self.chk_show.blockSignals(True)
            self.chk_show.setChecked(self.config.enable_online_google)
            self.chk_show.blockSignals(False)
            return

        info = self.manager.get_install_state(self.spec)
        installed = info.state == InstallState.INSTALLED

        if info.state == InstallState.INSTALLED:
            if getattr(info, "bundled", False):
                self.lbl_status.setText("آماده (همراه برنامه)" if self.tr.lang == "fa" else "Bundled (Ready)")
            else:
                status_key = "mm_installed_manual" if info.manual_install else "mm_installed"
                self.lbl_status.setText(self.tr.t(status_key))
            self.lbl_status.setObjectName("BadgeOk")
            self.btn_download.hide()
            self.btn_delete.setVisible(not getattr(info, "bundled", False))
            self.chk_show.setEnabled(True)
            vis = (
                self.config.is_llm_visible(self.spec.id)
                if self.spec.kind == ModelKind.LLM_GGUF
                else self.config.is_asr_visible(self.spec.id)
            )
            self.chk_show.blockSignals(True)
            self.chk_show.setChecked(vis)
            self.chk_show.blockSignals(False)
        elif info.state == InstallState.CORRUPT:
            self.lbl_status.setText(self.tr.t("mm_corrupt"))
            self.lbl_status.setObjectName("BadgeWarn")
            self.btn_download.setText(self.tr.t("mm_retry"))
            self.btn_download.show()
            self.btn_delete.show()
            self.chk_show.setEnabled(False)
            self.chk_show.setChecked(False)
        else:
            self.lbl_status.setText(self.tr.t("mm_not_installed"))
            self.lbl_status.setObjectName("BadgeMuted")
            self.btn_download.setText(self.tr.t("mm_download"))
            self.btn_download.show()
            self.btn_delete.hide()
            self.chk_show.setEnabled(False)
            self.chk_show.blockSignals(True)
            self.chk_show.setChecked(False)
            self.chk_show.blockSignals(False)

        self.lbl_status.style().unpolish(self.lbl_status)
        self.lbl_status.style().polish(self.lbl_status)

        if installed:
            if self.spec.kind == ModelKind.ASR_CT2 and not self.config.selected_asr_model_id:
                self.config.selected_asr_model_id = self.spec.id
                self.store.save(self.config)
            elif self.spec.kind == ModelKind.LLM_GGUF and not self.config.selected_llm_model_id:
                self.config.selected_llm_model_id = self.spec.id
                self.store.save(self.config)

    def _on_visibility_changed(self, state: int) -> None:
        checked = state == Qt.Checked
        if self.spec.kind == ModelKind.ASR_ONLINE:
            self.config.enable_online_google = checked
        elif self.spec.kind == ModelKind.LLM_GGUF:
            self.config.visible_llm_models[self.spec.id] = checked
        else:
            self.config.visible_asr_models[self.spec.id] = checked
        self.store.save(self.config)

    def _on_download_clicked(self) -> None:
        name = self.spec.name_fa if self.tr.lang == "fa" else self.spec.name_en
        reply = QMessageBox.question(
            self,
            self.tr.t("mm_license_confirm_title"),
            self.tr.t(
                "mm_license_confirm_body",
                name=name,
                size=self.spec.size_gb,
                license=self.spec.license_id,
                repo=self.spec.hf_repo_id,
            ),
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.Yes,
        )
        if reply != QMessageBox.Yes:
            return

        self.btn_download.hide()
        self.btn_delete.hide()
        self.btn_cancel.show()
        self.progress.setValue(0)
        self.progress.show()
        self.lbl_prog.setText("")
        self.lbl_prog.show()

        self.worker = DownloadWorker(self.manager, self.spec, lang=self.tr.lang)
        self.worker.progress.connect(self._on_progress)
        self.worker.finished_ok.connect(self._on_done)
        self.worker.failed.connect(self._on_failed)
        self.worker.cancelled.connect(self._on_cancelled)
        self.worker.start()

    def _on_progress(self, pct: int, text: str) -> None:
        self.progress.setValue(pct)
        self.lbl_prog.setText(text)

    def _on_done(self, _model_id: str) -> None:
        self.btn_cancel.hide()
        self.progress.hide()
        self.lbl_prog.hide()
        if self.spec.kind == ModelKind.LLM_GGUF:
            self.config.visible_llm_models[self.spec.id] = True
        else:
            self.config.visible_asr_models[self.spec.id] = True
        self.store.save(self.config)
        self.refresh_state()

    def _on_failed(self, _model_id: str, err: str) -> None:
        self.btn_cancel.hide()
        self.progress.hide()
        self.lbl_prog.setText(err)
        self.btn_download.setText(self.tr.t("mm_retry"))
        self.btn_download.show()

    def _on_cancelled(self, _model_id: str) -> None:
        self.btn_cancel.hide()
        self.progress.hide()
        self.lbl_prog.hide()
        self.refresh_state()

    def _on_cancel_clicked(self) -> None:
        if self.worker and self.worker.isRunning():
            self.worker.cancel()

    def _on_delete_clicked(self) -> None:
        name = self.spec.name_fa if self.tr.lang == "fa" else self.spec.name_en
        reply = QMessageBox.question(
            self,
            self.tr.t("mm_delete"),
            self.tr.t("mm_delete_confirm", name=name),
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply == QMessageBox.Yes:
            self.manager.delete_model(self.spec)
            self.refresh_state()


class ModelManagerDialog(QDialog):
    """Popup window for downloading/importing ASR & LLM models plus a Manual Download & Folder Guide."""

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
        self._cards: list[_ModelCard] = []

        self.setWindowTitle(tr.t("mm_title"))
        self.resize(860, 710)

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 18)
        root.setSpacing(14)

        # Hardware & Speed summary banner
        report = build_compatibility_report(hw, lang=tr.lang)
        hw_frame = QFrame()
        hw_frame.setObjectName("InfoBanner")
        hl = QHBoxLayout(hw_frame)
        hl.setContentsMargins(14, 10, 14, 10)
        hl.setSpacing(10)
        badge = QLabel(report.badge_text)
        badge.setObjectName(tier_badge_object_name(report.tier))
        hw_lbl = QLabel(hw.summary_fa() if tr.lang == "fa" else hw.summary_en())
        hw_lbl.setWordWrap(True)
        hw_lbl.setStyleSheet("font-size: 13px;")
        hl.addWidget(badge)
        hl.addWidget(hw_lbl, 1)
        root.addWidget(hw_frame)

        self.tabs = QTabWidget()
        rec_asr = recommend_asr_model_id(hw)
        rec_llm = recommend_llm_model_id(hw)

        self.tabs.addTab(self._build_tab(ASR_MODELS, rec_asr, kind="asr"), tr.t("mm_asr_tab"))
        self.tabs.addTab(self._build_tab(LLM_MODELS, rec_llm, kind="llm"), tr.t("mm_llm_tab"))
        self.tabs.addTab(self._build_manual_guide_tab(), tr.t("mm_manual_tab"))
        root.addWidget(self.tabs, 1)

        footer = QHBoxLayout()
        btn_open_dir = QPushButton(tr.t("mm_open_models_dir"))
        btn_open_dir.clicked.connect(lambda: _open_folder(self.manager.models_dir))
        btn_rescan = QPushButton(tr.t("mm_rescan"))
        btn_rescan.clicked.connect(self._rescan_all)
        btn_close = QPushButton(tr.t("close_btn"))
        btn_close.setObjectName("PrimaryButton")
        btn_close.setStyleSheet("padding: 8px 20px; font-size: 13px;")
        btn_close.clicked.connect(self.accept)

        footer.addWidget(btn_open_dir)
        footer.addWidget(btn_rescan)
        footer.addStretch(1)
        footer.addWidget(btn_close)
        root.addLayout(footer)

    def _build_tab(
        self,
        specs: tuple[ModelSpec, ...],
        rec_id: str,
        kind: str,
    ) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)

        container = QWidget()
        vbox = QVBoxLayout(container)
        vbox.setSpacing(12)
        vbox.setContentsMargins(6, 6, 6, 6)

        for spec in specs:
            card = _ModelCard(
                spec=spec,
                config=self.config,
                store=self.store,
                manager=self.manager,
                hw=self.hw,
                tr=self.tr,
                is_recommended=(spec.id == rec_id),
            )
            self._cards.append(card)
            vbox.addWidget(card)

        # Manual import button + list of user-imported models
        import_card = QFrame()
        import_card.setObjectName("AccentCard")
        ic = QVBoxLayout(import_card)
        ic.setContentsMargins(14, 12, 14, 12)
        ic.setSpacing(8)

        if kind == "asr":
            btn_import = QPushButton(self.tr.t("mm_import_ct2"))
            btn_import.clicked.connect(self._on_import_local_ct2)
            ic.addWidget(btn_import)
            for item in list(self.config.custom_asr_models):
                ic.addLayout(self._build_custom_row(item, is_llm=False))
        else:
            btn_import = QPushButton(self.tr.t("mm_import_gguf"))
            btn_import.clicked.connect(self._on_import_local_gguf)
            ic.addWidget(btn_import)
            for item in list(self.config.custom_llm_models):
                ic.addLayout(self._build_custom_row(item, is_llm=True))

        vbox.addWidget(import_card)
        vbox.addStretch(1)
        scroll.setWidget(container)
        return scroll

    def _build_custom_row(self, item: dict[str, str], is_llm: bool) -> QHBoxLayout:
        row = QHBoxLayout()
        lbl = QLabel(f"• {item.get('name', '')}  ({item.get('path', '')})")
        lbl.setWordWrap(True)
        lbl.setStyleSheet("font-size: 12px;")
        btn_rm = QPushButton(self.tr.t("remove_selected"))
        btn_rm.setFixedWidth(90)
        cid = item.get("id", "")
        btn_rm.clicked.connect(lambda: self._remove_custom_model(cid, is_llm))
        row.addWidget(lbl, 1)
        row.addWidget(btn_rm)
        return row

    def _remove_custom_model(self, cid: str, is_llm: bool) -> None:
        if is_llm:
            self.config.custom_llm_models = [c for c in self.config.custom_llm_models if c.get("id") != cid]
        else:
            self.config.custom_asr_models = [c for c in self.config.custom_asr_models if c.get("id") != cid]
        self.store.save(self.config)
        self._rebuild_tabs()

    def _rebuild_tabs(self) -> None:
        cur = self.tabs.currentIndex()
        self._cards.clear()
        while self.tabs.count() > 0:
            self.tabs.removeTab(0)
        rec_asr = recommend_asr_model_id(self.hw)
        rec_llm = recommend_llm_model_id(self.hw)
        self.tabs.addTab(self._build_tab(ASR_MODELS, rec_asr, kind="asr"), self.tr.t("mm_asr_tab"))
        self.tabs.addTab(self._build_tab(LLM_MODELS, rec_llm, kind="llm"), self.tr.t("mm_llm_tab"))
        self.tabs.addTab(self._build_manual_guide_tab(), self.tr.t("mm_manual_tab"))
        self.tabs.setCurrentIndex(min(cur, self.tabs.count() - 1))

    def _rescan_all(self) -> None:
        for card in self._cards:
            card.refresh_state()

    def _build_manual_guide_tab(self) -> QWidget:
        """Bilingual step-by-step tutorial for manually downloading & placing standard or custom models."""
        browser = QTextBrowser()
        browser.setOpenExternalLinks(True)
        browser.setStyleSheet("background: #FFFFFF; border: none; padding: 10px; font-size: 13px;")

        asr_root = self.manager.models_dir / "asr"
        llm_root = self.manager.models_dir / "llm"

        asr_rows = ""
        for s in ASR_MODELS:
            if s.kind != ModelKind.ASR_CT2:
                continue
            target = asr_root / s.id
            url = get_hf_direct_file_url(s)
            files_str = ", ".join(s.allow_patterns)
            asr_rows += (
                f"<li><b>{s.name_fa if self.tr.lang == 'fa' else s.name_en}</b> ({s.size_gb:.2f} GB)<br>"
                f"Link: <a href='{url}'>{s.hf_repo_id}</a><br>"
                f"Folder: <code>{target}</code><br>"
                f"Files: <code>{files_str}</code></li>"
            )

        llm_rows = ""
        for s in LLM_MODELS:
            target = llm_root / s.id
            url = get_hf_direct_file_url(s)
            repo_url = get_hf_repo_url(s)
            llm_rows += (
                f"<li><b>{s.name_fa if self.tr.lang == 'fa' else s.name_en}</b> ({s.size_gb:.2f} GB)<br>"
                f"Direct file: <a href='{url}'>{s.gguf_filename}</a> (<a href='{repo_url}'>Repo</a>)<br>"
                f"Folder: <code>{target}</code></li>"
            )

        if self.tr.lang == "fa":
            html = f"""
            <div dir="rtl" style="line-height: 1.7;">
            <h3>راهنمای دانلود دستی و افزودن مدل از سیستم</h3>
            <p>اگر اینترنت ناپایدار دارید، از دانلودمنیجر (مانند IDM) استفاده می‌کنید، یا مدل‌ها را از قبل روی هارد دارید، دو راه ساده وجود دارد:</p>
            <h4>روش ۱: افزودن مستقیم از هر پوشه‌ای روی سیستم</h4>
            <ul>
              <li>برای مدل‌های گفتار (CTranslate2): در تب <b>مدل‌های تبدیل گفتار</b> روی <b>«افزودن پوشه مدل محلی (CT2)»</b> کلیک کرده و پوشه حاوی <code>model.bin</code> و <code>config.json</code> را انتخاب کنید.</li>
              <li>برای مدل‌های ویراستار (GGUF): در تب <b>مدل‌های ویراستار متن</b> روی <b>«افزودن فایل مدل ویراستار محلی (GGUF)»</b> کلیک کرده و هر فایل <code>.gguf</code> دلخواه را انتخاب کنید.</li>
            </ul>
            <h4>روش ۲: قرار دادن مدل‌های استاندارد در پوشه میرزا بنویس (شناسایی خودکار)</h4>
            <p>روی دکمه <b>«باز کردن پوشه مدل‌ها»</b> در پایین کلیک کنید، فایل‌ها را دقیقاً در زیرپوشه مربوطه قرار دهید و سپس روی <b>«اسکن مجدد پوشه‌ها»</b> بزنید. میرزا بنویس مدل را به‌طور خودکار با برچسب «نصب‌شده (دستی)» می‌شناسد.</p>
            <p><b>مسیر فعلی پوشه مدل‌ها:</b> <code dir="ltr">{self.manager.models_dir}</code></p>
            <h4>مدل‌های تبدیل گفتار (ASR — CTranslate2)</h4>
            <ul dir="ltr">{asr_rows}</ul>
            <h4>مدل‌های ویراستار متن (LLM — GGUF)</h4>
            <ul dir="ltr">{llm_rows}</ul>
            </div>
            """
        else:
            html = f"""
            <div style="line-height: 1.65;">
            <h3>Manual Download &amp; Folder Placement Guide</h3>
            <p>If your connection is unstable, you prefer a download manager (e.g. IDM), or you already have models on disk, you have two easy options:</p>
            <h4>Option 1: Import from anywhere on your PC</h4>
            <ul>
              <li><b>ASR (CTranslate2):</b> Open the <b>Transcription Models</b> tab and click <b>Import Local CT2 Folder from Disk...</b> (select the folder containing <code>model.bin</code> and <code>config.json</code>).</li>
              <li><b>LLM (GGUF):</b> Open the <b>Proofreading LLMs</b> tab and click <b>Import Local GGUF File from Disk...</b> (select any <code>.gguf</code> file).</li>
            </ul>
            <h4>Option 2: Place standard models into MirzaBenevis folders (auto-detected)</h4>
            <p>Click <b>Open Models Folder</b> below, copy the downloaded files into the exact subfolder listed below, then click <b>Rescan Folders</b>. MirzaBenevis will automatically detect them as <b>Installed (Manual)</b>.</p>
            <p><b>Current Models Directory:</b> <code>{self.manager.models_dir}</code></p>
            <h4>Standard ASR Models (CTranslate2)</h4>
            <ul>{asr_rows}</ul>
            <h4>Standard Proofreading LLMs (GGUF)</h4>
            <ul>{llm_rows}</ul>
            </div>
            """

        browser.setHtml(html)
        return browser

    def _on_import_local_ct2(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, self.tr.t("mm_import_ct2"))
        if not folder:
            return
        ok, msg = self.manager.validate_custom_ct2_dir(folder)
        if not ok:
            QMessageBox.warning(self, self.tr.t("mm_import_ct2"), msg)
            return

        p = Path(folder)
        slug = re.sub(r"[^a-zA-Z0-9_-]+", "-", p.name).strip("-").lower() or "custom"
        cid = f"custom-asr-{slug}"
        self.config.custom_asr_models = [
            c for c in self.config.custom_asr_models if c.get("id") != cid
        ]
        self.config.custom_asr_models.append({"id": cid, "name": p.name, "path": str(p)})
        self.config.visible_asr_models[cid] = True
        self.store.save(self.config)
        self._rebuild_tabs()
        QMessageBox.information(
            self,
            self.tr.t("mm_import_ct2"),
            f"Added local CT2 model: {p.name}",
        )

    def _on_import_local_gguf(self) -> None:
        fpath, _ = QFileDialog.getOpenFileName(
            self,
            self.tr.t("mm_import_gguf"),
            "",
            "GGUF Models (*.gguf)",
        )
        if not fpath:
            return
        ok, msg = self.manager.validate_custom_gguf_file(fpath)
        if not ok:
            QMessageBox.warning(self, self.tr.t("mm_import_gguf"), msg)
            return

        p = Path(fpath)
        slug = re.sub(r"[^a-zA-Z0-9_-]+", "-", p.stem).strip("-").lower() or "custom"
        cid = f"custom-llm-{slug}"
        self.config.custom_llm_models = [
            c for c in self.config.custom_llm_models if c.get("id") != cid
        ]
        self.config.custom_llm_models.append({"id": cid, "name": p.stem, "path": str(p)})
        self.config.visible_llm_models[cid] = True
        self.config.selected_llm_model_id = cid
        self.store.save(self.config)
        self._rebuild_tabs()
        QMessageBox.information(
            self,
            self.tr.t("mm_import_gguf"),
            f"Added local GGUF model: {p.name}",
        )
