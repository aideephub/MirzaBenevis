# Copyright (C) 2026 MirzaBenevis Contributors
# License: GPL-3.0-or-later

"""Settings dialog with Proofreading Behavior, Multi-Provider API Profiles, Live Model Fetch & Connection Test."""

from __future__ import annotations

import os
import platform
import subprocess
import uuid
from pathlib import Path
from typing import Optional

from PyQt5.QtCore import Qt, QThread, pyqtSignal
from PyQt5.QtWidgets import (
    QCheckBox,
    QComboBox,
    QCompleter,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from mirzabenevis.core.config import (
    AppConfig,
    ConfigStore,
    parse_glossary_terms,
)
from mirzabenevis.core.hardware import HardwareProfile
from mirzabenevis.core.model_manager import InstallState, ModelManager
from mirzabenevis.core.model_registry import LLM_MODELS
from mirzabenevis.core.paths import get_logs_dir
from mirzabenevis.engines.api_providers import (
    API_PROVIDER_PRESETS,
    ConnectionTestResult,
    FetchModelsResult,
    fetch_provider_models,
    get_preset,
    test_provider_connection,
)
from mirzabenevis.i18n.strings import Translator
from mirzabenevis.ui.model_manager_dialog import ModelManagerDialog
from mirzabenevis.ui.theme import fit_window_to_screen

_NEW_PROFILE_SENTINEL = "__new__"


def _open_folder(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    if platform.system() == "Windows":
        os.startfile(str(path))  # type: ignore[attr-defined]
    elif platform.system() == "Darwin":
        subprocess.Popen(["open", str(path)])
    else:
        subprocess.Popen(["xdg-open", str(path)])


class _FetchModelsWorker(QThread):
    finished_result = pyqtSignal(object)

    def __init__(self, base_url: str, api_key: str, preset: str) -> None:
        super().__init__()
        self.base_url = base_url
        self.api_key = api_key
        self.preset = preset

    def run(self) -> None:
        res = fetch_provider_models(self.base_url, self.api_key, preset=self.preset)
        self.finished_result.emit(res)


class _TestConnectionWorker(QThread):
    finished_result = pyqtSignal(object)

    def __init__(self, base_url: str, api_key: str, model_name: str) -> None:
        super().__init__()
        self.base_url = base_url
        self.api_key = api_key
        self.model_name = model_name

    def run(self) -> None:
        res = test_provider_connection(self.base_url, self.api_key, self.model_name)
        self.finished_result.emit(res)


class SettingsDialog(QDialog):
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
        self._api_profiles: list[dict[str, str]] = [dict(p) for p in config.get_api_profiles()]
        self._fetch_worker: Optional[_FetchModelsWorker] = None
        self._test_worker: Optional[_TestConnectionWorker] = None
        self._loading_profile = False
        self._fetched_models: list[str] = []

        self.setWindowTitle(tr.t("settings_title"))
        fit_window_to_screen(self, 780, 720, min_w=620, min_h=520)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 18, 18, 18)
        outer.setSpacing(12)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)

        body = QWidget()
        root = QVBoxLayout(body)
        root.setContentsMargins(4, 4, 4, 4)
        root.setSpacing(14)

        # 1. General settings card
        card = QFrame()
        card.setObjectName("Card")
        form = QFormLayout(card)
        form.setContentsMargins(16, 16, 16, 16)
        form.setSpacing(10)

        self.cb_lang = QComboBox()
        self.cb_lang.addItem("فارسی (Persian — RTL)", "fa")
        self.cb_lang.addItem("English (LTR)", "en")
        idx = self.cb_lang.findData(config.ui_language)
        if idx >= 0:
            self.cb_lang.setCurrentIndex(idx)
        form.addRow(tr.t("ui_language_label"), self.cb_lang)

        out_row = QHBoxLayout()
        self.le_output = QLineEdit(config.output_dir)
        btn_out = QPushButton(tr.t("browse"))
        btn_out.clicked.connect(lambda: self._pick_dir(self.le_output))
        out_row.addWidget(self.le_output, 1)
        out_row.addWidget(btn_out)
        form.addRow(tr.t("output_folder_label"), out_row)

        mod_row = QHBoxLayout()
        self.le_models = QLineEdit(config.models_dir)
        btn_mod = QPushButton(tr.t("browse"))
        btn_mod.clicked.connect(lambda: self._pick_dir(self.le_models))
        mod_row.addWidget(self.le_models, 1)
        mod_row.addWidget(btn_mod)
        form.addRow(tr.t("models_folder_label"), mod_row)

        llm_row = QHBoxLayout()
        self.cb_llm = QComboBox()
        btn_mm = QPushButton(tr.t("manage_models"))
        btn_mm.setObjectName("LinkButton")
        btn_mm.clicked.connect(self._open_model_manager)
        llm_row.addWidget(self.cb_llm, 1)
        llm_row.addWidget(btn_mm)
        form.addRow(tr.t("active_llm_label"), llm_row)

        root.addWidget(card)

        # 2. Proofreading behavior & glossary card
        beh_card = QFrame()
        beh_card.setObjectName("AccentCard")
        beh_layout = QVBoxLayout(beh_card)
        beh_layout.setContentsMargins(16, 14, 16, 14)
        beh_layout.setSpacing(10)

        lbl_beh = QLabel(tr.t("llm_behavior_title"))
        lbl_beh.setObjectName("AccentSectionLabel")
        beh_layout.addWidget(lbl_beh)

        self.chk_punctuation = QCheckBox(tr.t("punctuation_pass_label"))
        self.chk_punctuation.setChecked(config.llm_punctuation_pass)
        beh_layout.addWidget(self.chk_punctuation)

        self.chk_only_uncertain = QCheckBox(tr.t("only_uncertain_label"))
        self.chk_only_uncertain.setChecked(config.llm_only_uncertain_words)
        beh_layout.addWidget(self.chk_only_uncertain)

        thresh_row = QHBoxLayout()
        thresh_row.addWidget(QLabel(tr.t("uncertain_threshold_label")))
        self.sp_uncertain = QDoubleSpinBox()
        self.sp_uncertain.setRange(0.40, 0.95)
        self.sp_uncertain.setSingleStep(0.05)
        self.sp_uncertain.setValue(config.llm_uncertain_word_threshold)
        thresh_row.addWidget(self.sp_uncertain)
        thresh_row.addStretch(1)
        beh_layout.addLayout(thresh_row)

        self.chk_paragraph = QCheckBox(tr.t("paragraph_plain_label"))
        self.chk_paragraph.setChecked(config.llm_paragraph_plain_text)
        beh_layout.addWidget(self.chk_paragraph)

        self.chk_retry = QCheckBox(tr.t("retry_on_reject_label"))
        self.chk_retry.setChecked(config.llm_retry_on_reject)
        beh_layout.addWidget(self.chk_retry)

        self.chk_det_zwnj = QCheckBox(tr.t("deterministic_zwnj_label"))
        self.chk_det_zwnj.setChecked(config.enable_deterministic_zwnj)
        beh_layout.addWidget(self.chk_det_zwnj)

        gl_hdr = QHBoxLayout()
        lbl_gl = QLabel(tr.t("glossary_label"))
        lbl_gl.setObjectName("MutedLabel")
        btn_imp_gl = QPushButton(tr.t("import_glossary_btn"))
        btn_imp_gl.setObjectName("LinkButton")
        btn_imp_gl.clicked.connect(self._import_glossary_txt)
        gl_hdr.addWidget(lbl_gl, 1)
        gl_hdr.addWidget(btn_imp_gl)
        beh_layout.addLayout(gl_hdr)

        self.te_glossary = QPlainTextEdit(config.custom_glossary)
        self.te_glossary.setPlaceholderText(tr.t("glossary_placeholder"))
        self.te_glossary.setFixedHeight(64)
        beh_layout.addWidget(self.te_glossary)

        root.addWidget(beh_card)

        # 3. Multi-Provider OpenAI-Compatible API Proofreaders card
        api_card = QFrame()
        api_card.setObjectName("Card")
        api_vbox = QVBoxLayout(api_card)
        api_vbox.setContentsMargins(16, 14, 16, 14)
        api_vbox.setSpacing(10)

        lbl_api = QLabel(tr.t("api_section_title"))
        lbl_api.setObjectName("SectionLabel")
        api_vbox.addWidget(lbl_api)

        self.chk_api_enable = QCheckBox(tr.t("api_enable_label"))
        self.chk_api_enable.setChecked(config.api_llm_enabled)
        self.chk_api_enable.stateChanged.connect(self._toggle_api_fields)
        api_vbox.addWidget(self.chk_api_enable)

        self.api_form_box = QWidget()
        api_form = QFormLayout(self.api_form_box)
        api_form.setContentsMargins(0, 4, 0, 0)
        api_form.setSpacing(8)

        # Saved profile picker + Delete button
        prof_row = QHBoxLayout()
        prof_row.setSpacing(8)
        self.cb_api_profile = QComboBox()
        self.cb_api_profile.currentIndexChanged.connect(self._on_profile_selected)
        self.btn_del_profile = QPushButton(tr.t("api_delete_profile_btn"))
        self.btn_del_profile.clicked.connect(self._on_delete_profile)
        prof_row.addWidget(self.cb_api_profile, 1)
        prof_row.addWidget(self.btn_del_profile)
        api_form.addRow(tr.t("api_saved_profile_label"), prof_row)

        self.le_api_name = QLineEdit()
        self.le_api_name.setPlaceholderText(tr.t("api_profile_name_placeholder"))
        api_form.addRow(tr.t("api_profile_name_label"), self.le_api_name)

        self.cb_api_preset = QComboBox()
        for preset in API_PROVIDER_PRESETS:
            label = preset.label_fa if tr.lang == "fa" else preset.label_en
            self.cb_api_preset.addItem(label, preset.key)
        self.cb_api_preset.currentIndexChanged.connect(self._on_api_preset_changed)
        api_form.addRow(tr.t("api_preset_label"), self.cb_api_preset)

        self.le_api_url = QLineEdit()
        self.le_api_url.setPlaceholderText("https://openrouter.ai/api/v1")
        api_form.addRow(tr.t("api_base_url_label"), self.le_api_url)

        self.le_api_key = QLineEdit()
        self.le_api_key.setEchoMode(QLineEdit.Password)
        self.le_api_key.setPlaceholderText("sk-...")
        api_form.addRow(tr.t("api_key_label"), self.le_api_key)

        # Editable Model ComboBox + Live Search Filter + Live Fetch Models button
        model_col = QVBoxLayout()
        model_col.setSpacing(5)
        model_row = QHBoxLayout()
        model_row.setSpacing(8)
        self.cb_api_model = QComboBox()
        self.cb_api_model.setEditable(True)
        self.cb_api_model.setInsertPolicy(QComboBox.NoInsert)
        if self.cb_api_model.lineEdit() is not None:
            self.cb_api_model.lineEdit().setPlaceholderText("deepseek/deepseek-chat-v3-0324:free")
        self.btn_fetch_models = QPushButton(tr.t("api_fetch_models_btn"))
        self.btn_fetch_models.clicked.connect(self._on_fetch_models)
        model_row.addWidget(self.cb_api_model, 1)
        model_row.addWidget(self.btn_fetch_models)
        model_col.addLayout(model_row)

        self.le_api_model_filter = QLineEdit()
        self.le_api_model_filter.setClearButtonEnabled(True)
        self.le_api_model_filter.setPlaceholderText(tr.t("api_model_filter_placeholder"))
        self.le_api_model_filter.textChanged.connect(self._on_filter_models)
        self.le_api_model_filter.hide()
        model_col.addWidget(self.le_api_model_filter)
        api_form.addRow(tr.t("api_model_label"), model_col)

        # Test Connection + Save/Update Profile buttons
        api_actions = QHBoxLayout()
        api_actions.setSpacing(8)
        self.btn_test_api = QPushButton(tr.t("api_test_conn_btn"))
        self.btn_test_api.clicked.connect(self._on_test_connection)
        self.btn_save_profile = QPushButton(tr.t("api_save_profile_btn"))
        self.btn_save_profile.setObjectName("AccentButton")
        self.btn_save_profile.clicked.connect(self._on_save_profile)
        api_actions.addWidget(self.btn_test_api)
        api_actions.addWidget(self.btn_save_profile)
        api_actions.addStretch(1)
        api_form.addRow("", api_actions)

        # Live status banner for fetch/test/save feedback
        self.lbl_api_status = QLabel("")
        self.lbl_api_status.setWordWrap(True)
        self.lbl_api_status.setObjectName("MutedLabel")
        self.lbl_api_status.hide()
        api_form.addRow("", self.lbl_api_status)

        self.api_form_box.setVisible(config.api_llm_enabled)
        api_vbox.addWidget(self.api_form_box)
        root.addWidget(api_card)

        # Populate profile picker and top active-LLM dropdown
        self._populate_api_profiles_combo(select_id=config.selected_llm_model_id)
        self._populate_llm_combo()

        # 4. Collapsible Advanced section (collapsed by default)
        self.btn_adv = QPushButton(tr.t("advanced_toggle_show"))
        self.btn_adv.setObjectName("LinkButton")
        self.btn_adv.clicked.connect(self._toggle_advanced)
        root.addWidget(self.btn_adv)

        self.adv_card = QFrame()
        self.adv_card.setObjectName("Card")
        adv_form = QFormLayout(self.adv_card)
        adv_form.setContentsMargins(16, 14, 16, 14)
        adv_form.setSpacing(10)

        prompt_col = QVBoxLayout()
        prompt_col.setSpacing(4)
        self.te_prompt = QPlainTextEdit(config.initial_prompt)
        self.te_prompt.setFixedHeight(60)
        lbl_phint = QLabel(tr.t("initial_prompt_hint"))
        lbl_phint.setObjectName("MutedLabel")
        lbl_phint.setWordWrap(True)
        lbl_phint.setStyleSheet("font-size: 12px;")
        prompt_col.addWidget(self.te_prompt)
        prompt_col.addWidget(lbl_phint)
        adv_form.addRow(tr.t("initial_prompt_label"), prompt_col)

        self.chk_vad = QCheckBox(tr.t("vad_filter_label"))
        self.chk_vad.setChecked(config.vad_filter)
        adv_form.addRow(self.chk_vad)

        self.cb_device = QComboBox()
        self.cb_device.addItem(tr.t("device_auto"), "auto")
        self.cb_device.addItem(tr.t("device_cuda"), "cuda")
        self.cb_device.addItem(tr.t("device_cpu"), "cpu")
        d_idx = self.cb_device.findData(config.device_preference)
        if d_idx >= 0:
            self.cb_device.setCurrentIndex(d_idx)
        adv_form.addRow(tr.t("device_pref_label"), self.cb_device)

        self.cb_offload = QComboBox()
        self.cb_offload.addItem(tr.t("offload_auto"), "auto")
        self.cb_offload.addItem(tr.t("offload_hybrid_75"), "hybrid_75")
        self.cb_offload.addItem(tr.t("offload_hybrid_50"), "hybrid_50")
        self.cb_offload.addItem(tr.t("offload_hybrid_25"), "hybrid_25")
        self.cb_offload.addItem(tr.t("offload_cpu"), "cpu")
        o_idx = self.cb_offload.findData(config.llm_gpu_offload)
        if o_idx >= 0:
            self.cb_offload.setCurrentIndex(o_idx)
        adv_form.addRow(tr.t("llm_offload_label"), self.cb_offload)

        self.chk_bom = QCheckBox(tr.t("bom_label"))
        self.chk_bom.setChecked(config.srt_utf8_bom)
        adv_form.addRow(self.chk_bom)

        self.sp_min_ratio = QDoubleSpinBox()
        self.sp_min_ratio.setRange(0.40, 1.00)
        self.sp_min_ratio.setSingleStep(0.05)
        self.sp_min_ratio.setValue(config.llm_min_length_ratio)
        adv_form.addRow(tr.t("guard_min_ratio"), self.sp_min_ratio)

        self.sp_max_ratio = QDoubleSpinBox()
        self.sp_max_ratio.setRange(1.05, 2.00)
        self.sp_max_ratio.setSingleStep(0.05)
        self.sp_max_ratio.setValue(config.llm_max_length_ratio)
        adv_form.addRow(tr.t("guard_max_ratio"), self.sp_max_ratio)

        self.sp_edit_ratio = QDoubleSpinBox()
        self.sp_edit_ratio.setRange(0.10, 0.90)
        self.sp_edit_ratio.setSingleStep(0.05)
        self.sp_edit_ratio.setValue(config.llm_max_word_edit_ratio)
        adv_form.addRow(tr.t("guard_edit_ratio"), self.sp_edit_ratio)

        btn_logs = QPushButton(tr.t("open_logs"))
        btn_logs.clicked.connect(lambda: _open_folder(get_logs_dir()))
        adv_form.addRow(btn_logs)

        self.adv_card.hide()
        root.addWidget(self.adv_card)
        root.addStretch(1)

        scroll.setWidget(body)
        outer.addWidget(scroll, 1)

        footer = QHBoxLayout()
        footer.addStretch(1)
        btn_cancel = QPushButton(tr.t("cancel_btn"))
        btn_cancel.clicked.connect(self.reject)
        btn_save = QPushButton(tr.t("save_btn"))
        btn_save.setObjectName("PrimaryButton")
        btn_save.clicked.connect(self._on_save)
        footer.addWidget(btn_cancel)
        footer.addWidget(btn_save)
        outer.addLayout(footer)

    # ── API Profile Management ────────────────────────────────────────────────

    def _set_api_status(self, message: str, kind: str = "info") -> None:
        self.lbl_api_status.setText(message)
        if kind == "ok":
            self.lbl_api_status.setStyleSheet("color: #15803d; font-weight: 600;")
        elif kind == "error":
            self.lbl_api_status.setStyleSheet("color: #b91c1c; font-weight: 600;")
        else:
            self.lbl_api_status.setStyleSheet("")
        self.lbl_api_status.setVisible(bool(message))

    def _populate_api_profiles_combo(self, select_id: str = "") -> None:
        self._loading_profile = True
        self.cb_api_profile.clear()
        for prof in self._api_profiles:
            name = prof.get("name") or prof.get("preset", "API").title()
            model = prof.get("model_name", "")
            label = f"{name} — {model}" if (model and model not in name) else name
            self.cb_api_profile.addItem(label, prof.get("id", ""))
        self.cb_api_profile.addItem(self.tr.t("api_new_profile_item"), _NEW_PROFILE_SENTINEL)

        target_idx = -1
        if select_id:
            target_idx = self.cb_api_profile.findData(select_id)
        if target_idx < 0:
            target_idx = 0  # First saved profile if any, else "+ Add New"
        self.cb_api_profile.setCurrentIndex(target_idx)
        self._loading_profile = False
        self._load_selected_profile_into_fields()

    def _load_selected_profile_into_fields(self) -> None:
        self._loading_profile = True
        pid = str(self.cb_api_profile.currentData() or _NEW_PROFILE_SENTINEL)
        prof = next((p for p in self._api_profiles if p.get("id") == pid), None)

        if prof is not None:
            self.le_api_name.setText(prof.get("name", ""))
            p_idx = self.cb_api_preset.findData(prof.get("preset", "custom"))
            if p_idx >= 0:
                self.cb_api_preset.setCurrentIndex(p_idx)
            self.le_api_url.setText(prof.get("base_url", ""))
            self.le_api_key.setText(prof.get("api_key", ""))
            model = prof.get("model_name", "")
            self.cb_api_model.clear()
            if model:
                self.cb_api_model.addItem(model)
            self.cb_api_model.setEditText(model)
            self.btn_del_profile.setEnabled(True)
        else:
            # New profile: prefill with OpenRouter preset by default
            self.le_api_name.clear()
            p_idx = self.cb_api_preset.findData("openrouter")
            if p_idx >= 0:
                self.cb_api_preset.setCurrentIndex(p_idx)
            preset = get_preset("openrouter")
            self.le_api_url.setText(preset.default_base_url)
            self.le_api_key.clear()
            self.cb_api_model.clear()
            self.cb_api_model.setEditText("")
            if self.cb_api_model.lineEdit() is not None:
                self.cb_api_model.lineEdit().setPlaceholderText(preset.default_model_placeholder)
            self.btn_del_profile.setEnabled(False)
        self._loading_profile = False

    def _on_profile_selected(self) -> None:
        if self._loading_profile:
            return
        self._set_api_status("")
        self._load_selected_profile_into_fields()

    def _on_api_preset_changed(self) -> None:
        if self._loading_profile:
            return
        preset_key = str(self.cb_api_preset.currentData() or "custom")
        preset = get_preset(preset_key)
        if preset_key != "custom" or not self.le_api_url.text().strip():
            self.le_api_url.setText(preset.default_base_url)
        if self.cb_api_model.lineEdit() is not None:
            self.cb_api_model.lineEdit().setPlaceholderText(preset.default_model_placeholder)

    def _upsert_current_profile(self, *, require_fields: bool) -> Optional[str]:
        base_url = self.le_api_url.text().strip()
        model_name = self.cb_api_model.currentText().strip()
        if not base_url or not model_name:
            if require_fields:
                self._set_api_status(self.tr.t("api_profile_missing_fields"), kind="error")
            return None

        preset_key = str(self.cb_api_preset.currentData() or "custom")
        preset = get_preset(preset_key)
        name = self.le_api_name.text().strip() or f"{preset.key.title()} ({model_name})"
        api_key = self.le_api_key.text().strip()
        current_id = str(self.cb_api_profile.currentData() or _NEW_PROFILE_SENTINEL)

        if current_id != _NEW_PROFILE_SENTINEL:
            for prof in self._api_profiles:
                if prof.get("id") == current_id:
                    prof["name"] = name
                    prof["preset"] = preset_key
                    prof["base_url"] = base_url
                    prof["api_key"] = api_key
                    prof["model_name"] = model_name
                    return current_id

        new_id = f"api:{uuid.uuid4().hex[:8]}"
        self._api_profiles.append(
            {
                "id": new_id,
                "name": name,
                "preset": preset_key,
                "base_url": base_url,
                "api_key": api_key,
                "model_name": model_name,
            }
        )
        return new_id

    def _on_save_profile(self) -> None:
        saved_id = self._upsert_current_profile(require_fields=True)
        if not saved_id:
            return
        prof = next((p for p in self._api_profiles if p.get("id") == saved_id), None)
        pname = prof.get("name", "") if prof else ""
        self._populate_api_profiles_combo(select_id=saved_id)
        self._populate_llm_combo()
        self._set_api_status(self.tr.t("api_profile_saved_fmt", name=pname), kind="ok")

    def _on_delete_profile(self) -> None:
        current_id = str(self.cb_api_profile.currentData() or _NEW_PROFILE_SENTINEL)
        if current_id == _NEW_PROFILE_SENTINEL:
            return
        self._api_profiles = [p for p in self._api_profiles if p.get("id") != current_id]
        self._populate_api_profiles_combo()
        self._populate_llm_combo()
        self._set_api_status(self.tr.t("api_profile_deleted"), kind="info")

    def _on_fetch_models(self) -> None:
        base_url = self.le_api_url.text().strip()
        api_key = self.le_api_key.text().strip()
        preset_key = str(self.cb_api_preset.currentData() or "custom")
        if not base_url:
            self._set_api_status(self.tr.t("api_profile_missing_fields"), kind="error")
            return

        self.btn_fetch_models.setEnabled(False)
        self._set_api_status(self.tr.t("api_fetching_models"), kind="info")
        self._fetch_worker = _FetchModelsWorker(base_url, api_key, preset_key)
        self._fetch_worker.finished_result.connect(self._on_fetch_models_done)
        self._fetch_worker.start()

    def _apply_model_list_to_combo(self, models: list[str], keep_text: str = "") -> None:
        self.cb_api_model.blockSignals(True)
        self.cb_api_model.clear()
        self.cb_api_model.addItems(models)
        completer = QCompleter(models, self.cb_api_model)
        completer.setCaseSensitivity(Qt.CaseInsensitive)
        completer.setFilterMode(Qt.MatchContains)
        self.cb_api_model.setCompleter(completer)
        if keep_text:
            idx = self.cb_api_model.findText(keep_text)
            if idx >= 0:
                self.cb_api_model.setCurrentIndex(idx)
            else:
                self.cb_api_model.setEditText(keep_text)
        elif models:
            self.cb_api_model.setCurrentIndex(0)
        self.cb_api_model.blockSignals(False)

    def _on_filter_models(self, query: str) -> None:
        if not self._fetched_models:
            return
        tokens = [tok.strip().lower() for tok in query.split() if tok.strip()]
        if not tokens:
            matched = list(self._fetched_models)
        else:
            matched = [m for m in self._fetched_models if all(tok in m.lower() for tok in tokens)]
        keep = self.cb_api_model.currentText().strip()
        self._apply_model_list_to_combo(matched, keep_text=keep if keep in matched else "")
        if tokens:
            self._set_api_status(f"{len(matched)} / {len(self._fetched_models)}", kind="info")

    def _on_fetch_models_done(self, result: FetchModelsResult) -> None:
        self.btn_fetch_models.setEnabled(True)
        if result.ok and result.models:
            self._fetched_models = list(result.models)
            self.le_api_model_filter.blockSignals(True)
            self.le_api_model_filter.clear()
            self.le_api_model_filter.blockSignals(False)
            self.le_api_model_filter.setVisible(len(self._fetched_models) > 6)
            current_text = self.cb_api_model.currentText().strip()
            self._apply_model_list_to_combo(self._fetched_models, keep_text=current_text)
            self._set_api_status(
                self.tr.t("api_fetch_ok_fmt", count=len(result.models), ms=result.latency_ms),
                kind="ok",
            )
        else:
            self._set_api_status(
                self.tr.t("api_fetch_err_fmt", err=result.error or "No models returned"),
                kind="error",
            )

    def _on_test_connection(self) -> None:
        base_url = self.le_api_url.text().strip()
        api_key = self.le_api_key.text().strip()
        model_name = self.cb_api_model.currentText().strip()
        if not base_url or not model_name:
            self._set_api_status(self.tr.t("api_profile_missing_fields"), kind="error")
            return

        self.btn_test_api.setEnabled(False)
        self._set_api_status(self.tr.t("api_testing_conn"), kind="info")
        self._test_worker = _TestConnectionWorker(base_url, api_key, model_name)
        self._test_worker.finished_result.connect(self._on_test_connection_done)
        self._test_worker.start()

    def _on_test_connection_done(self, result: ConnectionTestResult) -> None:
        self.btn_test_api.setEnabled(True)
        if result.ok:
            self._set_api_status(
                self.tr.t("api_test_ok_fmt", ms=result.latency_ms, tokens=result.tokens_used),
                kind="ok",
            )
        else:
            self._set_api_status(
                self.tr.t("api_test_err_fmt", ms=result.latency_ms, err=result.detail),
                kind="error",
            )

    # ── General Settings Helpers ──────────────────────────────────────────────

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
            existing = parse_glossary_terms(self.te_glossary.toPlainText())
            imported = parse_glossary_terms(raw)
            merged = list(dict.fromkeys(existing + imported))
            self.te_glossary.setPlainText("، ".join(merged))
        except Exception as exc:
            QMessageBox.warning(self, self.tr.t("settings_title"), str(exc))

    def _populate_llm_combo(self) -> None:
        prev_selected = str(self.cb_llm.currentData() or self.config.selected_llm_model_id)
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
        if self.chk_api_enable.isChecked():
            for prof in self._api_profiles:
                pid = prof.get("id", "").strip()
                pname = prof.get("name", "").strip() or prof.get("preset", "API").title()
                pmodel = prof.get("model_name", "").strip()
                if pid and prof.get("base_url", "").strip() and pmodel:
                    label = f"API: {pname}" if pmodel in pname else f"API: {pname} — {pmodel}"
                    self.cb_llm.addItem(label, pid)

        if self.cb_llm.count() == 0:
            self.cb_llm.addItem("—", "")
        else:
            idx = self.cb_llm.findData(prev_selected)
            if idx >= 0:
                self.cb_llm.setCurrentIndex(idx)

    def _toggle_api_fields(self) -> None:
        self.api_form_box.setVisible(self.chk_api_enable.isChecked())
        self._populate_llm_combo()

    def _open_model_manager(self) -> None:
        dlg = ModelManagerDialog(self.config, self.store, self.manager, self.hw, self.tr, self)
        dlg.exec_()
        self._populate_llm_combo()

    def _toggle_advanced(self) -> None:
        visible = not self.adv_card.isVisible()
        self.adv_card.setVisible(visible)
        self.btn_adv.setText(
            self.tr.t("advanced_toggle_hide") if visible else self.tr.t("advanced_toggle_show")
        )

    def _pick_dir(self, line_edit: QLineEdit) -> None:
        d = QFileDialog.getExistingDirectory(self, self.tr.t("browse"), line_edit.text())
        if d:
            line_edit.setText(d)

    def _on_save(self) -> None:
        self.config.ui_language = str(self.cb_lang.currentData() or "fa")
        self.config.output_dir = self.le_output.text().strip() or self.config.output_dir
        self.config.models_dir = self.le_models.text().strip() or self.config.models_dir
        self.config.llm_punctuation_pass = self.chk_punctuation.isChecked()
        self.config.llm_only_uncertain_words = self.chk_only_uncertain.isChecked()
        self.config.llm_uncertain_word_threshold = float(self.sp_uncertain.value())
        self.config.llm_paragraph_plain_text = self.chk_paragraph.isChecked()
        self.config.llm_retry_on_reject = self.chk_retry.isChecked()
        self.config.enable_deterministic_zwnj = self.chk_det_zwnj.isChecked()
        self.config.custom_glossary = self.te_glossary.toPlainText().strip()

        self.config.api_llm_enabled = self.chk_api_enable.isChecked()
        if self.config.api_llm_enabled:
            # Auto-save any edits currently in the form so the user never loses them
            self._upsert_current_profile(require_fields=False)
        self.config.api_profiles = [dict(p) for p in self._api_profiles]

        # Keep legacy single-provider fields synced with active/first profile
        active_prof = None
        cur_pid = str(self.cb_api_profile.currentData() or "")
        for p in self._api_profiles:
            if p.get("id") == cur_pid:
                active_prof = p
                break
        if active_prof is None and self._api_profiles:
            active_prof = self._api_profiles[0]

        if active_prof is not None:
            self.config.api_llm_preset = active_prof.get("preset", "custom")
            self.config.api_llm_base_url = active_prof.get("base_url", "")
            self.config.api_llm_api_key = active_prof.get("api_key", "")
            self.config.api_llm_model_name = active_prof.get("model_name", "")
        else:
            self.config.api_llm_preset = str(self.cb_api_preset.currentData() or "custom")
            self.config.api_llm_base_url = self.le_api_url.text().strip()
            self.config.api_llm_api_key = self.le_api_key.text().strip()
            self.config.api_llm_model_name = self.cb_api_model.currentText().strip()

        self._populate_llm_combo()
        self.config.selected_llm_model_id = str(self.cb_llm.currentData() or "")

        self.config.initial_prompt = self.te_prompt.toPlainText().strip()
        self.config.vad_filter = self.chk_vad.isChecked()
        self.config.device_preference = str(self.cb_device.currentData() or "auto")
        self.config.llm_gpu_offload = str(self.cb_offload.currentData() or "auto")
        self.config.srt_utf8_bom = self.chk_bom.isChecked()
        self.config.llm_min_length_ratio = float(self.sp_min_ratio.value())
        self.config.llm_max_length_ratio = float(self.sp_max_ratio.value())
        self.config.llm_max_word_edit_ratio = float(self.sp_edit_ratio.value())
        self.config.ensure_defaults()
        self.store.save(self.config)
        self.accept()
