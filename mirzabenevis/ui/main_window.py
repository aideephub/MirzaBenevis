# Copyright (C) 2026 MirzaBenevis Contributors
# License: GPL-3.0-or-later

"""Main Window for MirzaBenevis — spacious 2-column scrollable workspace with pinned action footer."""

from __future__ import annotations

import os
import platform
import subprocess
from pathlib import Path
from typing import Optional

from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtGui import QDragEnterEvent, QDropEvent, QIcon, QPixmap
from PyQt5.QtWidgets import (
    QAction,
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMainWindow,
    QMenu,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from mirzabenevis.core.config import (
    API_LLM_MODEL_ID,
    AppConfig,
    ConfigStore,
    parse_glossary_terms,
)
from mirzabenevis.core.hardware import (
    HardwareProfile,
    build_compatibility_report,
    detect_hardware,
)
from mirzabenevis.core.model_manager import InstallState, ModelManager, enforce_offline_env
from mirzabenevis.core.model_registry import ASR_MODELS, LLM_MODELS, ModelKind
from mirzabenevis.core.subtitles import SUPPORTED_MEDIA_EXTENSIONS
from mirzabenevis.core.paths import get_app_icon_path
from mirzabenevis.core.types import OutputArtifacts
from mirzabenevis.engines.prompts import (
    EXTERNAL_AI_LONG_TEXT_CHAR_THRESHOLD,
    build_external_ai_srt_prompt,
    build_external_ai_txt_prompt,
    resolve_artifact_file,
)
from mirzabenevis.i18n.strings import Translator
from mirzabenevis.ui.about_dialog import AboutDialog
from mirzabenevis.ui.diff_viewer_dialog import DiffViewerDialog
from mirzabenevis.ui.first_run_dialog import FirstRunDialog
from mirzabenevis.ui.model_manager_dialog import ModelManagerDialog
from mirzabenevis.ui.settings_dialog import SettingsDialog
from mirzabenevis.ui.system_info_dialog import SystemInfoDialog, tier_badge_object_name
from mirzabenevis.ui.theme import THEME_SWATCHES, apply_app_theme, fit_window_to_screen
from mirzabenevis.ui.workers import TranscriptionWorker

_TRANSCRIPT_EXTENSIONS = {".srt", ".txt"}
_ACCEPTED_DROP_EXTENSIONS = SUPPORTED_MEDIA_EXTENSIONS | _TRANSCRIPT_EXTENSIONS

_INPUT_LANGUAGES: list[tuple[str, str]] = [
    ("auto", "lang_auto"),
    ("fa", "lang_fa"),
    ("en", "lang_en"),
    ("ar", "lang_ar"),
    ("tr", "lang_tr"),
    ("de", "lang_de"),
    ("fr", "lang_fr"),
]

_OUTPUT_LANGUAGES: list[tuple[str, str]] = [
    ("fa", "lang_fa"),
    ("same", "lang_same"),
    ("en", "lang_en"),
    ("ar", "lang_ar"),
    ("tr", "lang_tr"),
]


class DropZoneFrame(QFrame):
    """Drag-and-drop + click area for selecting audio, video, or existing .srt/.txt files."""

    files_dropped = pyqtSignal(list)
    clicked = pyqtSignal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("DropZone")
        self.setAcceptDrops(True)
        self.setCursor(Qt.PointingHandCursor)

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event: QDropEvent) -> None:
        paths: list[str] = []
        for url in event.mimeData().urls():
            local = url.toLocalFile()
            if local and Path(local).suffix.lower() in _ACCEPTED_DROP_EXTENSIONS:
                paths.append(local)
        if paths:
            self.files_dropped.emit(paths)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)


class MainWindow(QMainWindow):
    def __init__(self, app: QApplication) -> None:
        super().__init__()
        self.app = app
        self.store = ConfigStore()
        self.config: AppConfig = self.store.load()
        self.tr = Translator(self.config.ui_language)
        self.manager = ModelManager(self.config.models_dir)
        self.hw: HardwareProfile = detect_hardware(self.config.models_dir)
        self.worker: Optional[TranscriptionWorker] = None
        self._is_running: bool = False
        self._last_artifacts: list[OutputArtifacts] = []
        self._swatch_buttons: dict[str, QPushButton] = {}

        enforce_offline_env(offline=True)
        icon_path = get_app_icon_path(prefer_ico=(platform.system() == "Windows"))
        if icon_path is not None:
            self.setWindowIcon(QIcon(str(icon_path)))
        self._apply_theme()

        self._build_ui()
        self._retranslate()
        self._refresh_model_dropdowns()
        self._update_swatch_styles()
        fit_window_to_screen(self, 1080, 780, min_w=860, min_h=600, fit_content=True)

        if not self.config.first_run_completed and self.cb_model.count() == 0:
            self._show_first_run()

    def _apply_theme(self) -> None:
        apply_app_theme(
            self.app,
            lang=self.config.ui_language,
            theme_color=self.config.theme_color,
            theme_mode=self.config.theme_mode,
        )

    def _build_ui(self) -> None:
        shell = QWidget()
        self.setCentralWidget(shell)
        shell_layout = QVBoxLayout(shell)
        shell_layout.setContentsMargins(0, 0, 0, 0)
        shell_layout.setSpacing(0)

        # ── Scrollable Upper Workspace ──
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)

        central = QWidget()
        scroll.setWidget(central)

        root = QVBoxLayout(central)
        root.setContentsMargins(24, 12, 24, 16)
        root.setSpacing(12)

        # Traditional top invocation
        self.lbl_bismillah = QLabel()
        self.lbl_bismillah.setObjectName("MutedLabel")
        self.lbl_bismillah.setAlignment(Qt.AlignCenter)
        self.lbl_bismillah.setStyleSheet("font-size: 13px; font-weight: 600; padding-bottom: 2px;")
        root.addWidget(self.lbl_bismillah)

        # Top Bar: Icon + Title + Subtitle | Color Dots + Dark/Light + EN/FA + Settings + About
        header = QHBoxLayout()
        header.setSpacing(10)

        self.lbl_app_icon = QLabel()
        self.lbl_app_icon.setFixedSize(46, 46)
        self.lbl_app_icon.setAlignment(Qt.AlignCenter)
        hdr_icon_path = get_app_icon_path(prefer_ico=False)
        if hdr_icon_path is not None:
            pix = QPixmap(str(hdr_icon_path))
            if not pix.isNull():
                self.lbl_app_icon.setPixmap(
                    pix.scaled(46, 46, Qt.KeepAspectRatio, Qt.SmoothTransformation)
                )
                header.addWidget(self.lbl_app_icon)

        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        self.lbl_title = QLabel()
        self.lbl_title.setObjectName("TitleLabel")
        self.lbl_subtitle = QLabel()
        self.lbl_subtitle.setObjectName("SubtitleLabel")
        title_col.addWidget(self.lbl_title)
        title_col.addWidget(self.lbl_subtitle)
        header.addLayout(title_col, 1)

        swatch_row = QHBoxLayout()
        swatch_row.setSpacing(6)
        for theme_id, hex_color, name_en, name_fa in THEME_SWATCHES:
            dot = QPushButton()
            dot.setFixedSize(22, 22)
            dot.setCursor(Qt.PointingHandCursor)
            dot.setToolTip(f"{name_fa} / {name_en}")
            dot.clicked.connect(lambda _checked=False, tid=theme_id: self._select_theme_color(tid))
            self._swatch_buttons[theme_id] = dot
            swatch_row.addWidget(dot)
        header.addLayout(swatch_row)

        self.btn_mode = QPushButton()
        self.btn_mode.setFixedWidth(78)
        self.btn_mode.clicked.connect(self._toggle_theme_mode)
        header.addWidget(self.btn_mode)

        self.btn_lang = QPushButton("EN / فا")
        self.btn_lang.setFixedWidth(82)
        self.btn_lang.clicked.connect(self._toggle_language)
        header.addWidget(self.btn_lang)

        self.btn_settings = QPushButton()
        self.btn_settings.clicked.connect(self._open_settings)
        header.addWidget(self.btn_settings)

        self.btn_about = QPushButton()
        self.btn_about.clicked.connect(self._open_about)
        header.addWidget(self.btn_about)

        root.addLayout(header)

        # Hardware & Speed Compatibility Banner
        self.hw_banner = QFrame()
        self.hw_banner.setObjectName("InfoBanner")
        hb = QHBoxLayout(self.hw_banner)
        hb.setContentsMargins(14, 9, 14, 9)
        hb.setSpacing(10)
        self.lbl_hw_badge = QLabel()
        self.lbl_hw_summary = QLabel()
        self.lbl_hw_summary.setWordWrap(True)
        self.btn_sys_details = QPushButton()
        self.btn_sys_details.setObjectName("LinkButton")
        self.btn_sys_details.clicked.connect(self._open_system_details)
        hb.addWidget(self.lbl_hw_badge)
        hb.addWidget(self.lbl_hw_summary, 1)
        hb.addWidget(self.btn_sys_details)
        root.addWidget(self.hw_banner)

        # Main 2-Column Workspace
        columns = QHBoxLayout()
        columns.setSpacing(16)

        # Column 1: Audio/Video Drop + ASR Model + Languages + Optional Paragraphed TXT
        col_asr = QFrame()
        col_asr.setObjectName("Card")
        al = QVBoxLayout(col_asr)
        al.setContentsMargins(18, 15, 18, 15)
        al.setSpacing(11)

        asr_top = QHBoxLayout()
        self.lbl_col_asr = QLabel()
        self.lbl_col_asr.setObjectName("SectionLabel")
        self.btn_manage_models = QPushButton()
        self.btn_manage_models.setObjectName("AccentButton")
        self.btn_manage_models.clicked.connect(self._open_model_manager)
        asr_top.addWidget(self.lbl_col_asr, 1)
        asr_top.addWidget(self.btn_manage_models)
        al.addLayout(asr_top)

        self.drop_zone = DropZoneFrame()
        self.drop_zone.setMinimumHeight(96)
        self.drop_zone.clicked.connect(self._browse_files)
        self.drop_zone.files_dropped.connect(self._add_files)
        dz_layout = QVBoxLayout(self.drop_zone)
        dz_layout.setAlignment(Qt.AlignCenter)
        dz_layout.setSpacing(4)
        self.lbl_drop_hint = QLabel()
        self.lbl_drop_hint.setObjectName("DropTitleLabel")
        self.lbl_drop_hint.setAlignment(Qt.AlignCenter)
        self.lbl_drop_hint.setWordWrap(True)
        self.lbl_drop_formats = QLabel()
        self.lbl_drop_formats.setObjectName("MutedLabel")
        self.lbl_drop_formats.setAlignment(Qt.AlignCenter)
        self.lbl_drop_formats.setWordWrap(True)
        dz_layout.addWidget(self.lbl_drop_hint)
        dz_layout.addWidget(self.lbl_drop_formats)
        al.addWidget(self.drop_zone)

        self.file_panel = QWidget()
        fp_layout = QVBoxLayout(self.file_panel)
        fp_layout.setContentsMargins(0, 0, 0, 0)
        fp_layout.setSpacing(6)
        self.list_files = QListWidget()
        self.list_files.setMaximumHeight(96)
        fp_layout.addWidget(self.list_files)

        file_btns = QHBoxLayout()
        self.btn_add_more = QPushButton()
        self.btn_add_more.clicked.connect(self._browse_files)
        self.btn_remove = QPushButton()
        self.btn_remove.clicked.connect(self._remove_selected_file)
        self.btn_clear = QPushButton()
        self.btn_clear.clicked.connect(self._clear_files)
        file_btns.addWidget(self.btn_add_more)
        file_btns.addStretch(1)
        file_btns.addWidget(self.btn_remove)
        file_btns.addWidget(self.btn_clear)
        fp_layout.addLayout(file_btns)
        self.file_panel.hide()
        al.addWidget(self.file_panel)

        self.lbl_model = QLabel()
        self.lbl_model.setObjectName("MutedLabel")
        al.addWidget(self.lbl_model)

        self.cb_model = QComboBox()
        self.cb_model.currentIndexChanged.connect(self._on_model_changed)
        al.addWidget(self.cb_model)

        self.lbl_no_models = QLabel()
        self.lbl_no_models.setObjectName("BadgeWarn")
        self.lbl_no_models.setWordWrap(True)
        self.lbl_no_models.hide()
        al.addWidget(self.lbl_no_models)

        # Input & Output language selectors side-by-side
        lang_row = QHBoxLayout()
        lang_row.setSpacing(10)

        in_col = QVBoxLayout()
        in_col.setSpacing(4)
        self.lbl_in_lang = QLabel()
        self.lbl_in_lang.setObjectName("MutedLabel")
        self.cb_in_lang = QComboBox()
        self.cb_in_lang.currentIndexChanged.connect(self._on_lang_options_changed)
        in_col.addWidget(self.lbl_in_lang)
        in_col.addWidget(self.cb_in_lang)

        out_col = QVBoxLayout()
        out_col.setSpacing(4)
        self.lbl_out_lang = QLabel()
        self.lbl_out_lang.setObjectName("MutedLabel")
        self.cb_out_lang = QComboBox()
        self.cb_out_lang.currentIndexChanged.connect(self._on_lang_options_changed)
        out_col.addWidget(self.lbl_out_lang)
        out_col.addWidget(self.cb_out_lang)

        lang_row.addLayout(in_col, 1)
        lang_row.addLayout(out_col, 1)
        al.addLayout(lang_row)

        # Positive checkbox: SRT is always default; check this to ALSO export paragraphed .txt
        self.chk_export_txt = QCheckBox()
        self.chk_export_txt.setChecked(self.config.export_paragraphed_txt)
        self.chk_export_txt.stateChanged.connect(self._on_options_changed)
        al.addWidget(self.chk_export_txt)

        al.addStretch(1)
        columns.addWidget(col_asr, 55)

        # Column 2: AI Proofreading + Glossary (with .txt import) + Standalone SRT/TXT
        col_llm = QFrame()
        col_llm.setObjectName("AccentCard")
        ll = QVBoxLayout(col_llm)
        ll.setContentsMargins(18, 15, 18, 15)
        ll.setSpacing(11)

        self.lbl_col_llm = QLabel()
        self.lbl_col_llm.setObjectName("AccentSectionLabel")
        ll.addWidget(self.lbl_col_llm)

        self.chk_llm = QCheckBox()
        self.chk_llm.setChecked(self.config.enable_llm_correction)
        self.chk_llm.stateChanged.connect(self._on_options_changed)
        ll.addWidget(self.chk_llm)

        self.lbl_llm_model = QLabel()
        self.lbl_llm_model.setObjectName("MutedLabel")
        ll.addWidget(self.lbl_llm_model)

        self.cb_llm = QComboBox()
        self.cb_llm.currentIndexChanged.connect(self._on_llm_model_changed)
        ll.addWidget(self.cb_llm)

        self.chk_thinking = QCheckBox()
        self.chk_thinking.setChecked(self.config.llm_enable_thinking)
        self.chk_thinking.stateChanged.connect(self._on_options_changed)
        ll.addWidget(self.chk_thinking)

        self.lbl_no_llms = QLabel()
        self.lbl_no_llms.setObjectName("BadgeWarn")
        self.lbl_no_llms.setWordWrap(True)
        self.lbl_no_llms.hide()
        ll.addWidget(self.lbl_no_llms)

        gl_hdr = QHBoxLayout()
        self.lbl_glossary = QLabel()
        self.lbl_glossary.setObjectName("MutedLabel")
        self.btn_import_glossary = QPushButton()
        self.btn_import_glossary.setObjectName("LinkButton")
        self.btn_import_glossary.clicked.connect(self._import_glossary_txt)
        gl_hdr.addWidget(self.lbl_glossary, 1)
        gl_hdr.addWidget(self.btn_import_glossary)
        ll.addLayout(gl_hdr)

        self.le_glossary = QLineEdit(self.config.custom_glossary)
        self.le_glossary.editingFinished.connect(self._on_glossary_changed)
        ll.addWidget(self.le_glossary)

        self.lbl_glossary_hint = QLabel()
        self.lbl_glossary_hint.setObjectName("MutedLabel")
        self.lbl_glossary_hint.setWordWrap(True)
        self.lbl_glossary_hint.setStyleSheet("font-size: 12px;")
        ll.addWidget(self.lbl_glossary_hint)

        ll.addStretch(1)

        self.btn_proofread_existing = QPushButton()
        self.btn_proofread_existing.clicked.connect(self._proofread_existing_file)
        ll.addWidget(self.btn_proofread_existing)

        columns.addWidget(col_llm, 45)
        root.addLayout(columns)
        root.addStretch(1)

        shell_layout.addWidget(scroll, 1)

        # ── Pinned Sticky Action Footer (ALWAYS visible without scrolling) ──
        footer = QFrame()
        footer.setObjectName("StickyFooter")
        fl = QVBoxLayout(footer)
        fl.setContentsMargins(24, 12, 24, 14)
        fl.setSpacing(8)

        self.btn_start = QPushButton()
        self.btn_start.setObjectName("PrimaryButton")
        self.btn_start.clicked.connect(self._on_start_or_cancel)
        fl.addWidget(self.btn_start)

        prog_row = QHBoxLayout()
        prog_row.setSpacing(10)
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.lbl_status = QLabel()
        self.lbl_status.setObjectName("MutedLabel")
        self.lbl_status.setWordWrap(True)
        prog_row.addWidget(self.progress, 2)
        prog_row.addWidget(self.lbl_status, 3)
        fl.addLayout(prog_row)

        # Live ASR & Proofread Ticker
        self.ticker_box = QFrame()
        self.ticker_box.setObjectName("TickerBox")
        tb_layout = QHBoxLayout(self.ticker_box)
        tb_layout.setContentsMargins(10, 6, 10, 6)
        tb_layout.setSpacing(8)
        self.lbl_ticker_tag = QLabel()
        self.lbl_ticker_tag.setObjectName("BadgeInfo")
        self.lbl_ticker_text = QLabel("")
        self.lbl_ticker_text.setWordWrap(True)
        tb_layout.addWidget(self.lbl_ticker_tag)
        tb_layout.addWidget(self.lbl_ticker_text, 1)
        self.ticker_box.hide()
        fl.addWidget(self.ticker_box)

        # Post-Run Result Bar (always pinned & visible once a job finishes; supports multi-file selection)
        self.result_bar = QFrame()
        self.result_bar.setObjectName("Card")
        rb_outer = QVBoxLayout(self.result_bar)
        rb_outer.setContentsMargins(12, 8, 12, 8)
        rb_outer.setSpacing(6)

        self.completed_row_widget = QWidget()
        comp_row = QHBoxLayout(self.completed_row_widget)
        comp_row.setContentsMargins(0, 0, 0, 0)
        comp_row.setSpacing(8)
        self.lbl_completed_files = QLabel()
        self.lbl_completed_files.setObjectName("MutedLabel")
        self.lbl_completed_files.setStyleSheet("font-weight: 600;")
        self.cb_completed_files = QComboBox()
        self.cb_completed_files.currentIndexChanged.connect(self._on_completed_file_selected)
        comp_row.addWidget(self.lbl_completed_files)
        comp_row.addWidget(self.cb_completed_files, 1)
        self.completed_row_widget.hide()
        rb_outer.addWidget(self.completed_row_widget)

        rb = QHBoxLayout()
        rb.setSpacing(8)

        self.lbl_result_stats = QLabel()
        self.lbl_result_stats.setObjectName("MutedLabel")
        self.lbl_result_stats.setWordWrap(True)

        self.btn_copy_text = QPushButton()
        self.btn_copy_text.clicked.connect(self._copy_latest_transcript)

        self.btn_copy_ai = QPushButton()
        self.btn_copy_ai.setCursor(Qt.PointingHandCursor)
        self.menu_copy_ai = QMenu(self)
        self.act_copy_ai_txt = QAction(self)
        self.act_copy_ai_txt.triggered.connect(lambda: self._copy_for_external_ai("txt"))
        self.act_copy_ai_srt = QAction(self)
        self.act_copy_ai_srt.triggered.connect(lambda: self._copy_for_external_ai("srt"))
        self.menu_copy_ai.addAction(self.act_copy_ai_txt)
        self.menu_copy_ai.addAction(self.act_copy_ai_srt)
        self.btn_copy_ai.setMenu(self.menu_copy_ai)

        self.btn_proofread_now = QPushButton()
        self.btn_proofread_now.setObjectName("AccentButton")
        self.btn_proofread_now.clicked.connect(self._proofread_last_output_now)

        self.btn_diff = QPushButton()
        self.btn_diff.setObjectName("AccentButton")
        self.btn_diff.clicked.connect(self._open_diff_viewer)

        self.btn_open_out = QPushButton()
        self.btn_open_out.clicked.connect(self._open_output_folder)

        rb.addWidget(self.lbl_result_stats, 1)
        rb.addWidget(self.btn_copy_text)
        rb.addWidget(self.btn_copy_ai)
        rb.addWidget(self.btn_proofread_now)
        rb.addWidget(self.btn_diff)
        rb.addWidget(self.btn_open_out)
        rb_outer.addLayout(rb)
        self.result_bar.hide()
        fl.addWidget(self.result_bar)

        shell_layout.addWidget(footer)

    def _update_swatch_styles(self) -> None:
        is_dark = self.config.theme_mode == "dark"
        ring_color = "#F2F6FA" if is_dark else "#1C2530"
        idle_border = "#4B5563" if is_dark else "#B8C2CC"
        for theme_id, hex_color, _en, _fa in THEME_SWATCHES:
            btn = self._swatch_buttons.get(theme_id)
            if not btn:
                continue
            active = theme_id == self.config.theme_color
            border = f"3px solid {ring_color}" if active else f"1px solid {idle_border}"
            btn.setStyleSheet(
                f"QPushButton {{ background-color: {hex_color}; border: {border}; "
                f"border-radius: 11px; min-height: 0px; padding: 0px; }}"
                f"QPushButton:hover {{ border: 2px solid {ring_color}; }}"
            )

    def _select_theme_color(self, theme_id: str) -> None:
        if self.config.theme_color == theme_id:
            return
        self.config.theme_color = theme_id
        self.store.save(self.config)
        self._apply_theme()
        self._update_swatch_styles()

    def _toggle_theme_mode(self) -> None:
        self.config.theme_mode = "dark" if self.config.theme_mode == "light" else "light"
        self.store.save(self.config)
        self._apply_theme()
        self._update_swatch_styles()
        self._update_mode_button_text()

    def _update_mode_button_text(self) -> None:
        if self.config.theme_mode == "dark":
            self.btn_mode.setText(f"☀ {self.tr.t('light_mode_btn')}")
        else:
            self.btn_mode.setText(f"🌙 {self.tr.t('dark_mode_btn')}")

    def _populate_language_combos(self) -> None:
        self.cb_in_lang.blockSignals(True)
        self.cb_in_lang.clear()
        for code, key in _INPUT_LANGUAGES:
            self.cb_in_lang.addItem(self.tr.t(key), code)
        in_idx = self.cb_in_lang.findData(self.config.input_language)
        self.cb_in_lang.setCurrentIndex(in_idx if in_idx >= 0 else 0)
        self.cb_in_lang.blockSignals(False)

        self.cb_out_lang.blockSignals(True)
        self.cb_out_lang.clear()
        for code, key in _OUTPUT_LANGUAGES:
            self.cb_out_lang.addItem(self.tr.t(key), code)
        out_idx = self.cb_out_lang.findData(self.config.output_language)
        self.cb_out_lang.setCurrentIndex(out_idx if out_idx >= 0 else 0)
        self.cb_out_lang.blockSignals(False)

    def _refresh_hw_banner(self) -> None:
        report = build_compatibility_report(self.hw, lang=self.tr.lang)
        self.lbl_hw_badge.setText(report.badge_text)
        self.lbl_hw_badge.setObjectName(tier_badge_object_name(report.tier))
        self.lbl_hw_badge.style().unpolish(self.lbl_hw_badge)
        self.lbl_hw_badge.style().polish(self.lbl_hw_badge)
        self.lbl_hw_summary.setText(report.headline)

    def _update_start_button_label(self, running: Optional[bool] = None) -> None:
        is_run = self._is_running if running is None else running
        if is_run:
            self.btn_start.setText(self.tr.t("cancel_btn"))
            return
        files = [Path(self.list_files.item(i).text()) for i in range(self.list_files.count())]
        if files and all(p.suffix.lower() in _TRANSCRIPT_EXTENSIONS for p in files):
            self.btn_start.setText(self.tr.t("start_proofread_btn"))
        else:
            self.btn_start.setText(self.tr.t("start_btn"))

    def _retranslate(self) -> None:
        t = self.tr.t
        self.setWindowTitle(t("app_title"))
        self.lbl_bismillah.setText(t("bismillah_header"))
        self.lbl_title.setText(t("app_title"))
        self.lbl_subtitle.setText(t("app_subtitle"))
        self.btn_settings.setText(t("settings"))
        self.btn_about.setText(t("about"))
        self._update_mode_button_text()
        self.btn_sys_details.setText(t("system_details_btn"))
        self.lbl_col_asr.setText(t("col_asr_title"))
        self.lbl_col_llm.setText(t("col_llm_title"))
        self.lbl_drop_hint.setText(t("drop_hint"))
        self.lbl_drop_formats.setText(t("drop_formats"))
        self.btn_add_more.setText(t("add_files"))
        self.btn_remove.setText(t("remove_selected"))
        self.btn_clear.setText(t("clear_all"))
        self.lbl_model.setText(t("model_label"))
        self.lbl_in_lang.setText(t("input_lang_label"))
        self.lbl_out_lang.setText(t("output_lang_label"))
        self.lbl_llm_model.setText(t("llm_model_label"))
        self.lbl_glossary.setText(t("glossary_label"))
        self.btn_import_glossary.setText(t("import_glossary_btn"))
        self.le_glossary.setPlaceholderText(t("glossary_placeholder"))
        self.lbl_glossary_hint.setText(t("glossary_hint"))
        self.btn_proofread_existing.setText(t("proofread_existing_btn"))
        self.btn_manage_models.setText(t("manage_models"))
        self.lbl_no_models.setText(t("no_models_installed"))
        self.lbl_no_llms.setText(t("no_llms_installed_inline"))
        self.chk_llm.setText(t("correct_with_llm"))
        self.chk_thinking.setText(t("enable_thinking_label"))
        self.chk_export_txt.setText(t("export_paragraphed_txt"))
        self.lbl_ticker_tag.setText(t("live_ticker_prefix"))
        self._populate_language_combos()
        self._update_start_button_label()
        if not self._is_running:
            self.lbl_status.setText(t("ready"))
        self.btn_copy_text.setText(t("copy_text_btn"))
        self.btn_copy_ai.setText(t("copy_for_ai_btn"))
        self.btn_copy_ai.setToolTip(t("copy_for_ai_tooltip"))
        self.act_copy_ai_txt.setText(t("copy_for_ai_txt_action"))
        self.act_copy_ai_srt.setText(t("copy_for_ai_srt_action"))
        self.btn_proofread_now.setText(t("proofread_now_btn"))
        self.btn_open_out.setText(t("open_output_folder"))
        self.btn_diff.setText(t("review_diff"))
        self.lbl_completed_files.setText(t("completed_files_label"))
        self._refresh_hw_banner()

    def _refresh_model_dropdowns(self) -> None:
        self.cb_model.blockSignals(True)
        self.cb_model.clear()

        for spec in ASR_MODELS:
            if spec.kind == ModelKind.ASR_ONLINE:
                if self.config.enable_online_google:
                    label = spec.name_fa if self.tr.lang == "fa" else spec.name_en
                    self.cb_model.addItem(label, spec.id)
                continue
            info = self.manager.get_install_state(spec)
            if info.state == InstallState.INSTALLED and self.config.is_asr_visible(spec.id):
                label = spec.name_fa if self.tr.lang == "fa" else spec.name_en
                self.cb_model.addItem(label, spec.id)

        for custom in self.config.custom_asr_models:
            cid = custom.get("id", "")
            cpath = custom.get("path", "")
            if cid and Path(cpath).is_dir() and self.config.is_asr_visible(cid):
                self.cb_model.addItem(f"{custom.get('name', cid)} (Local CT2)", cid)

        has_any_asr = self.cb_model.count() > 0
        self.cb_model.setVisible(has_any_asr)
        self.lbl_no_models.setVisible(not has_any_asr)

        if has_any_asr:
            idx = self.cb_model.findData(self.config.selected_asr_model_id)
            if idx >= 0:
                self.cb_model.setCurrentIndex(idx)
            else:
                self.cb_model.setCurrentIndex(0)
                self.config.selected_asr_model_id = str(self.cb_model.currentData() or "")
                self.store.save(self.config)
        self.cb_model.blockSignals(False)

        self.cb_llm.blockSignals(True)
        self.cb_llm.clear()

        for spec in LLM_MODELS:
            info = self.manager.get_install_state(spec)
            if info.state == InstallState.INSTALLED and self.config.is_llm_visible(spec.id):
                label = spec.name_fa if self.tr.lang == "fa" else spec.name_en
                self.cb_llm.addItem(label, spec.id)

        for custom in self.config.custom_llm_models:
            cid = custom.get("id", "")
            cpath = custom.get("path", "")
            if cid and Path(cpath).is_file() and self.config.is_llm_visible(cid):
                self.cb_llm.addItem(f"{custom.get('name', cid)} (Local GGUF)", cid)

        if self.config.api_llm_enabled:
            for prof in self.config.get_api_profiles():
                pid = prof.get("id", "").strip()
                pname = prof.get("name", "").strip() or prof.get("preset", "API").title()
                pmodel = prof.get("model_name", "").strip()
                if pid and prof.get("base_url", "").strip() and pmodel:
                    label = f"API: {pname}" if pmodel in pname else f"API: {pname} — {pmodel}"
                    self.cb_llm.addItem(label, pid)

        has_any_llm = self.cb_llm.count() > 0
        self.cb_llm.setVisible(has_any_llm)
        self.lbl_no_llms.setVisible(not has_any_llm)

        if has_any_llm:
            idx = self.cb_llm.findData(self.config.selected_llm_model_id)
            if idx >= 0:
                self.cb_llm.setCurrentIndex(idx)
            else:
                self.cb_llm.setCurrentIndex(0)
                self.config.selected_llm_model_id = str(self.cb_llm.currentData() or "")
                self.store.save(self.config)
        self.cb_llm.blockSignals(False)

    def _toggle_language(self) -> None:
        new_lang = "en" if self.config.ui_language == "fa" else "fa"
        self.config.ui_language = new_lang
        self.store.save(self.config)
        self.tr.set_language(new_lang)
        self._apply_theme()
        self._retranslate()
        self._refresh_model_dropdowns()
        self._update_swatch_styles()

    def _show_first_run(self) -> None:
        dlg = FirstRunDialog(self.config, self.store, self.manager, self.hw, self.tr, self)
        dlg.exec_()
        self._refresh_model_dropdowns()

    def _open_model_manager(self) -> None:
        dlg = ModelManagerDialog(self.config, self.store, self.manager, self.hw, self.tr, self)
        dlg.exec_()
        self._refresh_model_dropdowns()

    def _open_system_details(self) -> None:
        SystemInfoDialog(self.hw, self.tr, self).exec_()

    def _open_settings(self) -> None:
        prev_lang = self.config.ui_language
        prev_models = self.config.models_dir
        dlg = SettingsDialog(self.config, self.store, self.manager, self.hw, self.tr, self)
        if dlg.exec_() == SettingsDialog.Accepted:
            self.le_glossary.setText(self.config.custom_glossary)
            if self.config.models_dir != prev_models:
                self.manager = ModelManager(self.config.models_dir)
                self.hw = detect_hardware(self.config.models_dir)
                self._refresh_hw_banner()
            if self.config.ui_language != prev_lang:
                self.tr.set_language(self.config.ui_language)
                self._apply_theme()
                self._retranslate()
                self._update_swatch_styles()
            self._refresh_model_dropdowns()

    def _open_about(self) -> None:
        AboutDialog(self.tr, self).exec_()

    def _import_glossary_txt(self) -> None:
        fpath, _ = QFileDialog.getOpenFileName(
            self,
            self.tr.t("import_glossary_btn"),
            "",
            "Text Files (*.txt)",
        )
        if not fpath:
            return
        try:
            raw = Path(fpath).read_text(encoding="utf-8-sig")
            existing = parse_glossary_terms(self.le_glossary.text())
            imported = parse_glossary_terms(raw)
            merged = list(dict.fromkeys(existing + imported))
            joined = "، ".join(merged)
            self.le_glossary.setText(joined)
            self.config.custom_glossary = joined
            self.store.save(self.config)
        except Exception as exc:
            QMessageBox.warning(self, self.tr.t("app_title"), str(exc))

    def _browse_files(self) -> None:
        exts = " ".join(f"*{e}" for e in sorted(_ACCEPTED_DROP_EXTENSIONS))
        files, _ = QFileDialog.getOpenFileNames(
            self,
            self.tr.t("add_files"),
            "",
            f"Audio, Video & Transcripts ({exts})",
        )
        if files:
            self._add_files(files)

    def _add_files(self, paths: list[str]) -> None:
        existing = {self.list_files.item(i).text() for i in range(self.list_files.count())}
        for p in paths:
            if p not in existing:
                self.list_files.addItem(p)
                existing.add(p)
        self.file_panel.setVisible(self.list_files.count() > 0)
        self._update_start_button_label()

    def _remove_selected_file(self) -> None:
        row = self.list_files.currentRow()
        if row >= 0:
            self.list_files.takeItem(row)
        self.file_panel.setVisible(self.list_files.count() > 0)
        self._update_start_button_label()

    def _clear_files(self) -> None:
        self.list_files.clear()
        self.file_panel.hide()
        self._update_start_button_label()

    def _on_model_changed(self) -> None:
        mid = str(self.cb_model.currentData() or "")
        if mid:
            self.config.selected_asr_model_id = mid
            self.store.save(self.config)

    def _on_llm_model_changed(self) -> None:
        mid = str(self.cb_llm.currentData() or "")
        if mid:
            self.config.selected_llm_model_id = mid
            self.store.save(self.config)

    def _on_lang_options_changed(self) -> None:
        self.config.input_language = str(self.cb_in_lang.currentData() or "auto")
        self.config.transcription_language = self.config.input_language
        self.config.output_language = str(self.cb_out_lang.currentData() or "fa")
        self.store.save(self.config)

    def _on_glossary_changed(self) -> None:
        self.config.custom_glossary = self.le_glossary.text().strip()
        self.store.save(self.config)

    def _on_options_changed(self) -> None:
        self.config.enable_llm_correction = self.chk_llm.isChecked()
        self.config.llm_enable_thinking = self.chk_thinking.isChecked()
        self.config.export_paragraphed_txt = self.chk_export_txt.isChecked()
        self.store.save(self.config)

    def _set_running_ui(self, running: bool) -> None:
        self._is_running = running
        for w in (
            self.cb_model,
            self.cb_llm,
            self.cb_in_lang,
            self.cb_out_lang,
            self.chk_llm,
            self.chk_thinking,
            self.chk_export_txt,
            self.le_glossary,
            self.btn_import_glossary,
            self.btn_settings,
            self.btn_manage_models,
            self.btn_proofread_existing,
            self.drop_zone,
        ):
            w.setEnabled(not running)

        self.btn_start.setEnabled(True)
        if running:
            self.btn_start.setObjectName("DangerButton")
            self._update_start_button_label(running=True)
            self.result_bar.hide()
            self.lbl_ticker_text.setText("")
            self.ticker_box.hide()
        else:
            self.btn_start.setObjectName("PrimaryButton")
            self._update_start_button_label(running=False)
            self.ticker_box.hide()

        self.btn_start.style().unpolish(self.btn_start)
        self.btn_start.style().polish(self.btn_start)

    def _launch_worker(self, files: list[Path], force_llm: Optional[bool] = None, paragraph_only: bool = False) -> None:
        needs_asr = any(p.suffix.lower() not in _TRANSCRIPT_EXTENSIONS for p in files)
        model_id = str(self.cb_model.currentData() or "")
        if needs_asr and not model_id:
            QMessageBox.warning(self, self.tr.t("app_title"), self.tr.t("no_model_error"))
            self._open_model_manager()
            return

        use_llm = self.chk_llm.isChecked() if force_llm is None else force_llm
        if not needs_asr:
            use_llm = True

        llm_model_id = str(self.cb_llm.currentData() or "") if use_llm else ""
        if use_llm and not llm_model_id:
            QMessageBox.warning(self, self.tr.t("app_title"), self.tr.t("no_llm_error"))
            self._open_model_manager()
            return

        self.config.custom_glossary = self.le_glossary.text().strip()
        self.store.save(self.config)

        self._last_artifacts = []
        self.progress.setValue(0)
        self._set_running_ui(True)

        self.worker = TranscriptionWorker(
            files=files,
            config=self.config,
            manager=self.manager,
            hw=self.hw,
            asr_model_id=model_id,
            use_llm=use_llm,
            export_paragraphed_txt=self.chk_export_txt.isChecked() or paragraph_only,
            llm_model_id=llm_model_id,
            input_language=str(self.cb_in_lang.currentData() or "auto"),
            output_language=str(self.cb_out_lang.currentData() or "fa"),
            custom_glossary=self.config.custom_glossary,
            paragraph_only=paragraph_only,
        )
        self.worker.progress.connect(self._on_progress)
        self.worker.live_preview.connect(self._on_live_preview)
        self.worker.file_finished.connect(self._on_file_finished)
        self.worker.all_finished.connect(self._on_all_finished)
        self.worker.cancelled.connect(self._on_cancelled)
        self.worker.failed.connect(self._on_failed)
        self.worker.start()

    def _on_start_or_cancel(self) -> None:
        if self._is_running and self.worker:
            # Immediately lock button & abort active backend/LLM for instant cancellation
            self.btn_start.setEnabled(False)
            self.btn_start.setText(self.tr.t("cancelling"))
            self.lbl_status.setText(self.tr.t("cancelling"))
            self.worker.cancel()
            return

        if self.list_files.count() == 0:
            QMessageBox.information(self, self.tr.t("app_title"), self.tr.t("no_files_error"))
            return

        files = [Path(self.list_files.item(i).text()) for i in range(self.list_files.count())]
        self._launch_worker(files)

    def _proofread_existing_file(self) -> None:
        if self._is_running:
            return
        files, _ = QFileDialog.getOpenFileNames(
            self,
            self.tr.t("proofread_existing_btn"),
            self.config.output_dir,
            "Transcript Files (*.srt *.txt)",
        )
        if not files:
            return
        self._launch_worker([Path(f) for f in files], force_llm=True)

    def _selected_artifact(self) -> Optional[OutputArtifacts]:
        if not self._last_artifacts:
            return None
        idx = self.cb_completed_files.currentIndex()
        if 0 <= idx < len(self._last_artifacts):
            return self._last_artifacts[idx]
        return self._last_artifacts[-1]

    def _populate_completed_selector(self) -> None:
        self.cb_completed_files.blockSignals(True)
        self.cb_completed_files.clear()
        for idx, art in enumerate(self._last_artifacts, start=1):
            icon = "✓" if art.succeeded else "✗"
            self.cb_completed_files.addItem(f"{icon}  [{idx}/{len(self._last_artifacts)}] {art.source_file.name}", idx - 1)
        if self._last_artifacts:
            self.cb_completed_files.setCurrentIndex(len(self._last_artifacts) - 1)
        self.cb_completed_files.blockSignals(False)
        self.completed_row_widget.setVisible(len(self._last_artifacts) > 1)
        self._render_selected_artifact_bar()

    def _on_completed_file_selected(self) -> None:
        self._render_selected_artifact_bar()

    def _render_selected_artifact_bar(self) -> None:
        art = self._selected_artifact()
        if art is None:
            return

        if not art.succeeded:
            self.lbl_result_stats.setText(f"{self.tr.t('file_failed_prefix')} {art.error_message}")
            self.btn_copy_text.hide()
            self.btn_copy_ai.hide()
            self.btn_diff.hide()
            self.btn_proofread_now.hide()
            return

        self.btn_copy_text.show()
        txt_path = self._resolve_artifact_file(art, "txt")
        srt_path = self._resolve_artifact_file(art, "srt")
        self.act_copy_ai_txt.setEnabled(txt_path is not None)
        self.act_copy_ai_txt.setVisible(txt_path is not None)
        self.act_copy_ai_srt.setEnabled(srt_path is not None)
        self.act_copy_ai_srt.setVisible(srt_path is not None)
        self.btn_copy_ai.setVisible(txt_path is not None or srt_path is not None)
        pp = art.post_process_result
        has_raw = bool(art.raw_srt or art.raw_txt)

        if pp and pp.used_llm:
            stats_txt = self.tr.t(
                "llm_stats_fmt",
                changed=pp.stats.changed,
                unchanged=pp.stats.unchanged,
                fallback=pp.stats.total_fallbacks,
            )
            if pp.stats.total_tokens > 0:
                if pp.stats.tokens_per_second > 0:
                    stats_txt += " · " + self.tr.t(
                        "api_tokens_speed_fmt",
                        tokens=pp.stats.total_tokens,
                        tps=pp.stats.tokens_per_second,
                    )
                else:
                    stats_txt += " · " + self.tr.t(
                        "api_tokens_only_fmt",
                        tokens=pp.stats.total_tokens,
                    )
            if pp.warning_message:
                stats_txt += f" — {pp.warning_message}"
            self.lbl_result_stats.setText(stats_txt)
            self.btn_diff.show()
            self.btn_proofread_now.setText(self.tr.t("reproofread_now_btn"))
            self.btn_proofread_now.setVisible(has_raw)
        else:
            self.lbl_result_stats.setText(
                pp.warning_message if (pp and pp.warning_message) else self.tr.t("done_status")
            )
            self.btn_diff.hide()
            self.btn_proofread_now.setText(self.tr.t("proofread_now_btn"))
            self.btn_proofread_now.setVisible(has_raw)

    def _proofread_last_output_now(self) -> None:
        """One-click post-transcription proofreading/re-formatting for the selected completed file."""
        art = self._selected_artifact()
        if not art or not art.succeeded or self._is_running:
            return
        src = art.raw_srt or art.raw_txt
        if not src or not src.is_file():
            return
        self._launch_worker([src], force_llm=True)

    def _copy_latest_transcript(self) -> None:
        art = self._selected_artifact()
        if not art or not art.succeeded:
            return
        for candidate in (art.corrected_txt, art.corrected_srt, art.raw_txt, art.raw_srt):
            if candidate and candidate.is_file():
                text = candidate.read_text(encoding="utf-8-sig")
                QApplication.clipboard().setText(text)
                self.lbl_status.setText(self.tr.t("copied_ok"))
                return

    @staticmethod
    def _resolve_artifact_file(art: OutputArtifacts, fmt: str) -> Optional[Path]:
        return resolve_artifact_file(art, fmt)

    def _copy_for_external_ai(self, fmt: str) -> None:
        art = self._selected_artifact()
        if not art or not art.succeeded:
            return
        path = self._resolve_artifact_file(art, fmt)
        if path is None:
            return
        content = path.read_text(encoding="utf-8-sig")
        glossary = self.le_glossary.text().strip()
        if fmt == "srt":
            payload = build_external_ai_srt_prompt(content, glossary=glossary)
            ok_key = "copied_ai_srt_ok"
        else:
            payload = build_external_ai_txt_prompt(content, glossary=glossary)
            ok_key = "copied_ai_txt_ok"
        QApplication.clipboard().setText(payload)
        if len(content) > EXTERNAL_AI_LONG_TEXT_CHAR_THRESHOLD:
            self.lbl_status.setText(self.tr.t("copied_ai_long_tip", chars=len(content)))
        else:
            self.lbl_status.setText(self.tr.t(ok_key))

    def _on_progress(self, pct: int, msg: str) -> None:
        self.progress.setValue(pct)
        self.lbl_status.setText(msg)

    def _on_live_preview(self, snippet: str) -> None:
        if snippet:
            self.lbl_ticker_text.setText(snippet)
            self.ticker_box.show()

    def _on_file_finished(self, artifact: OutputArtifacts) -> None:
        if artifact not in self._last_artifacts:
            self._last_artifacts.append(artifact)

    def _on_all_finished(self, artifacts: list[OutputArtifacts]) -> None:
        self._last_artifacts = artifacts
        self._set_running_ui(False)
        self.progress.setValue(100)

        if len(artifacts) > 1:
            ok_count = sum(1 for a in artifacts if a.succeeded)
            fail_count = len(artifacts) - ok_count
            self.lbl_status.setText(
                self.tr.t("batch_summary_fmt", ok=ok_count, failed=fail_count)
            )
        else:
            self.lbl_status.setText(self.tr.t("done_status"))

        self._populate_completed_selector()
        self.result_bar.show()

    def _on_cancelled(self) -> None:
        self._set_running_ui(False)
        self.progress.setValue(0)
        self.lbl_status.setText(self.tr.t("ready"))

    def _on_failed(self, msg: str) -> None:
        self._set_running_ui(False)
        self.progress.setValue(0)
        self.lbl_status.setText(self.tr.t("ready"))
        QMessageBox.warning(self, self.tr.t("app_title"), msg)

    def _open_output_folder(self) -> None:
        p = Path(self.config.output_dir)
        p.mkdir(parents=True, exist_ok=True)
        if platform.system() == "Windows":
            os.startfile(str(p))  # type: ignore[attr-defined]
        elif platform.system() == "Darwin":
            subprocess.Popen(["open", str(p)])
        else:
            subprocess.Popen(["xdg-open", str(p)])

    def _open_diff_viewer(self) -> None:
        art = self._selected_artifact()
        if not art or not art.succeeded:
            return
        dlg = DiffViewerDialog(
            art,
            self.tr,
            with_bom=self.config.srt_utf8_bom,
            parent=self,
        )
        if dlg.exec_() == DiffViewerDialog.Accepted and dlg.request_regenerate_txt:
            src = art.corrected_srt or art.raw_srt
            if src and src.is_file():
                self._launch_worker([src], force_llm=True, paragraph_only=True)
