# Copyright (C) 2026 MirzaBenevis Contributors
# License: GPL-3.0-or-later

"""Upfront System Compatibility & Expected Speed dialog."""

from __future__ import annotations

from typing import Optional

from PyQt5.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from mirzabenevis.core.hardware import HardwareProfile, build_compatibility_report
from mirzabenevis.i18n.strings import Translator
from mirzabenevis.ui.theme import fit_window_to_screen


def tier_badge_object_name(tier: str) -> str:
    return {
        "fast": "BadgeOk",
        "good": "BadgeInfo",
        "moderate": "BadgeWarn",
        "limited": "BadgeDanger",
    }.get(tier, "BadgeMuted")


class SystemInfoDialog(QDialog):
    """Shows detected PC specs and honest, realistic ASR & LLM speed expectations."""

    def __init__(
        self,
        hw: HardwareProfile,
        tr: Translator,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr.t("system_details_title"))

        report = build_compatibility_report(hw, lang=tr.lang)

        root = QVBoxLayout(self)
        root.setContentsMargins(22, 20, 22, 20)
        root.setSpacing(14)

        hdr = QHBoxLayout()
        title = QLabel(tr.t("system_details_title"))
        title.setObjectName("TitleLabel")
        badge = QLabel(report.badge_text)
        badge.setObjectName(tier_badge_object_name(report.tier))
        hdr.addWidget(title, 1)
        hdr.addWidget(badge)
        root.addLayout(hdr)

        # Hardware specs card
        specs_card = QFrame()
        specs_card.setObjectName("InfoBanner")
        sv = QVBoxLayout(specs_card)
        sv.setContentsMargins(16, 14, 16, 14)
        sv.setSpacing(6)
        lbl_specs = QLabel(hw.summary_fa() if tr.lang == "fa" else hw.summary_en())
        lbl_specs.setWordWrap(True)
        lbl_specs.setStyleSheet("font-weight: 600;")
        lbl_head = QLabel(report.headline)
        lbl_head.setWordWrap(True)
        sv.addWidget(lbl_specs)
        sv.addWidget(lbl_head)
        root.addWidget(specs_card)

        # Speed expectations card
        exp_card = QFrame()
        exp_card.setObjectName("Card")
        ev = QVBoxLayout(exp_card)
        ev.setContentsMargins(16, 14, 16, 14)
        ev.setSpacing(10)

        lbl_asr = QLabel(f"• {report.asr_expectation}")
        lbl_asr.setWordWrap(True)
        lbl_llm = QLabel(f"• {report.llm_expectation}")
        lbl_llm.setWordWrap(True)
        ev.addWidget(lbl_asr)
        ev.addWidget(lbl_llm)
        root.addWidget(exp_card)

        # Notes / caveats if any
        if report.notes:
            warn_card = QFrame()
            warn_card.setObjectName("AccentCard")
            wv = QVBoxLayout(warn_card)
            wv.setContentsMargins(14, 12, 14, 12)
            wv.setSpacing(6)
            for note in report.notes:
                ln = QLabel(f"⚠ {note}")
                ln.setWordWrap(True)
                wv.addWidget(ln)
            root.addWidget(warn_card)

        root.addStretch(1)

        footer = QHBoxLayout()
        footer.addStretch(1)
        btn_close = QPushButton(tr.t("close_btn"))
        btn_close.setObjectName("PrimaryButton")
        btn_close.clicked.connect(self.accept)
        footer.addWidget(btn_close)
        root.addLayout(footer)

        fit_window_to_screen(self, 680, 460, min_w=540, min_h=380, fit_content=True)
