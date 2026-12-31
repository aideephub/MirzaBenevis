# Copyright (C) 2026 MirzaBenevis Contributors
# License: GPL-3.0-or-later

"""About dialog with MirzaBenevis branding, eitaa.com/AIDEEP channel link, and GPL v3 attribution."""

from __future__ import annotations

from typing import Optional

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QPixmap
from PyQt5.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from mirzabenevis import (
    APP_VERSION,
    CHANNEL_NAME_FA,
    CHANNEL_URL,
    UPSTREAM_AUTHOR,
    UPSTREAM_URL,
)
from mirzabenevis.core.paths import get_app_icon_path
from mirzabenevis.i18n.strings import Translator


class AboutDialog(QDialog):
    def __init__(self, tr: Translator, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr.t("about_title"))
        self.resize(500, 270)

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 20, 20, 20)
        root.setSpacing(14)

        body_row = QHBoxLayout()
        body_row.setSpacing(16)

        icon_path = get_app_icon_path(prefer_ico=False)
        if icon_path is not None:
            pix = QPixmap(str(icon_path))
            if not pix.isNull():
                icon_lbl = QLabel()
                icon_lbl.setPixmap(pix.scaled(72, 72, Qt.KeepAspectRatio, Qt.SmoothTransformation))
                icon_lbl.setAlignment(Qt.AlignTop | Qt.AlignHCenter)
                icon_lbl.setFixedSize(76, 76)
                body_row.addWidget(icon_lbl)

        lbl = QLabel(
            tr.t(
                "about_body",
                version=APP_VERSION,
                channel_name=CHANNEL_NAME_FA,
                channel_url=CHANNEL_URL,
                upstream_author=UPSTREAM_AUTHOR,
                upstream_url=UPSTREAM_URL,
            )
        )
        lbl.setTextFormat(Qt.RichText)
        lbl.setOpenExternalLinks(True)
        lbl.setWordWrap(True)
        body_row.addWidget(lbl, 1)
        root.addLayout(body_row)

        root.addStretch(1)

        row = QHBoxLayout()
        row.addStretch(1)
        btn = QPushButton(tr.t("close_btn"))
        btn.clicked.connect(self.accept)
        row.addWidget(btn)
        root.addLayout(row)
