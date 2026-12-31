# Copyright (C) 2026 MirzaBenevis Contributors
# License: GPL-3.0-or-later

"""Redesigned side-by-side editable Diff Viewer: true native RTL/LTR BiDi, zero inner scrollbars, auto-growing boxes."""

from __future__ import annotations

import html
from typing import Optional

from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtGui import QTextCursor
from PyQt5.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from mirzabenevis.core.subtitles import (
    format_srt_timestamp,
    segments_to_srt,
    segments_to_txt,
    write_text_utf8,
)
from mirzabenevis.core.types import OutputArtifacts, SegmentDecision, SegmentStatus
from mirzabenevis.engines.llm_guards import compute_word_diff, persian_script_ratio
from mirzabenevis.i18n.strings import Translator
from mirzabenevis.ui.theme import fit_window_to_screen


def _wrap_bidi_html(inner_html: str, direction: str) -> str:
    """Wrap diff HTML with explicit BiDi direction, alignment, and leading RLM/LRM mark."""
    if direction == "rtl":
        return (
            "<div dir='rtl' style='direction:rtl; text-align:right; unicode-bidi:embed; "
            f"line-height:1.7; margin:0;'>&#x200F;{inner_html}</div>"
        )
    return (
        "<div dir='ltr' style='direction:ltr; text-align:left; unicode-bidi:embed; "
        f"line-height:1.7; margin:0;'>&#x200E;{inner_html}</div>"
    )


def _render_raw_diff_html(raw: str, corrected: str, direction: str) -> str:
    parts = compute_word_diff(raw, corrected)
    chunks: list[str] = []
    for op, text in parts:
        esc = html.escape(text)
        if op == "equal":
            chunks.append(esc)
        elif op == "delete":
            chunks.append(
                f"<span style='background-color:#FEE2E2;color:#991B1B;text-decoration:line-through;'>{esc}</span>"
            )
    return _wrap_bidi_html(" ".join(chunks), direction)


def _render_corrected_preview_html(raw: str, corrected: str, direction: str) -> str:
    parts = compute_word_diff(raw, corrected)
    chunks: list[str] = []
    for op, text in parts:
        esc = html.escape(text)
        if op == "equal":
            chunks.append(esc)
        elif op == "insert":
            chunks.append(
                f"<span style='background-color:#DCFCE7;color:#166534;font-weight:600;'>{esc}</span>"
            )
    return _wrap_bidi_html(" ".join(chunks), direction)


def _detect_direction(decisions: list[SegmentDecision]) -> str:
    sample = " ".join(d.final_text or d.raw_text for d in decisions[:20])
    return "rtl" if persian_script_ratio(sample) >= 0.40 else "ltr"


def _apply_document_direction(widget: QPlainTextEdit | QTextEdit, direction: str) -> None:
    """Force native Qt BiDi text direction and alignment on every block of a QTextEdit/QPlainTextEdit."""
    qt_dir = Qt.RightToLeft if direction == "rtl" else Qt.LeftToRight
    qt_align = Qt.AlignRight if direction == "rtl" else Qt.AlignLeft
    widget.setLayoutDirection(qt_dir)
    doc = widget.document()
    opt = doc.defaultTextOption()
    opt.setTextDirection(qt_dir)
    opt.setAlignment(qt_align)
    doc.setDefaultTextOption(opt)

    cursor = QTextCursor(doc)
    cursor.select(QTextCursor.Document)
    fmt = cursor.blockFormat()
    fmt.setLayoutDirection(qt_dir)
    fmt.setAlignment(qt_align)
    cursor.mergeBlockFormat(fmt)


class _DiffRichBox(QTextEdit):
    """Read-only, zero-scrollbar, auto-sizing RichText box with true Qt BiDi RTL/LTR orientation."""

    def __init__(self, is_preview: bool = False, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setReadOnly(True)
        self.setFrameShape(QFrame.NoFrame)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.document().setDocumentMargin(6)
        if is_preview:
            self.setStyleSheet("QTextEdit { background: transparent; border: none; padding: 2px; }")
        else:
            self.setObjectName("DiffRawBox")

    def set_diff_html(self, html_str: str, direction: str) -> None:
        self.setHtml(html_str)
        _apply_document_direction(self, direction)
        self.fit_height()

    def fit_height(self) -> None:
        vp_w = self.viewport().width()
        if vp_w < 120:
            return
        doc = self.document()
        doc.setTextWidth(float(vp_w))
        h = int(doc.size().height()) + 14
        self.setFixedHeight(max(38, h))

    def resizeEvent(self, event) -> None:  # type: ignore[override]
        super().resizeEvent(event)
        self.fit_height()


class _AutoGrowPlainTextEdit(QPlainTextEdit):
    """Zero-scrollbar, auto-growing QPlainTextEdit so 100% of every editable segment is visible."""

    def __init__(self, text: str = "", parent: Optional[QWidget] = None) -> None:
        super().__init__(text, parent)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.document().setDocumentMargin(6)
        self.textChanged.connect(self.fit_height)

    def fit_height(self) -> None:
        vp_w = self.viewport().width()
        if vp_w < 120:
            return
        doc = self.document()
        doc.setTextWidth(float(vp_w))
        fm = self.fontMetrics()
        line_h = max(fm.lineSpacing(), 20)
        # QPlainTextEdit document().size().height() returns number of visual lines
        visual_lines = max(1, int(doc.size().height()))
        margins = self.contentsMargins()
        h = int(visual_lines * line_h + margins.top() + margins.bottom() + 20)
        self.setFixedHeight(max(44, h))

    def resizeEvent(self, event) -> None:  # type: ignore[override]
        super().resizeEvent(event)
        self.fit_height()


class DiffViewerDialog(QDialog):
    """Side-by-side editable diff viewer with Auto/RTL/LTR orientation controls and zero inner scrollbars."""

    def __init__(
        self,
        artifacts: OutputArtifacts,
        tr: Translator,
        with_bom: bool = True,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.artifacts = artifacts
        self.tr = tr
        self.with_bom = with_bom
        self._editors: list[tuple[SegmentDecision, _AutoGrowPlainTextEdit]] = []
        self.request_regenerate_txt: bool = False
        self._raw_boxes: list[tuple[SegmentDecision, _DiffRichBox]] = []
        self._previews: list[tuple[SegmentDecision, _DiffRichBox]] = []

        pp = artifacts.post_process_result
        decisions = pp.decisions if pp else []
        self._auto_dir = _detect_direction(decisions)
        self._current_dir = self._auto_dir

        self.setWindowTitle(tr.t("diff_title"))
        fit_window_to_screen(self, 1020, 720, min_w=760, min_h=520)

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(10)

        # Top toolbar: Stats + Token telemetry badge + RTL/LTR/Auto buttons
        top_bar = QHBoxLayout()
        top_bar.setSpacing(8)
        if pp:
            stats_txt = tr.t(
                "llm_stats_fmt",
                changed=pp.stats.changed,
                unchanged=pp.stats.unchanged,
                fallback=pp.stats.total_fallbacks,
            )
            if pp.stats.total_tokens > 0:
                tps = pp.stats.tokens_per_second
                tok_part = (
                    f" · {pp.stats.total_tokens:,} توکن" + (f" ({tps:.0f} tok/s)" if tps > 0 else "")
                    if tr.lang == "fa"
                    else f" · {pp.stats.total_tokens:,} tok" + (f" ({tps:.0f} tok/s)" if tps > 0 else "")
                )
                stats_txt += tok_part
            stats_lbl = QLabel(stats_txt)
            stats_lbl.setObjectName("BadgeMuted")
            top_bar.addWidget(stats_lbl)
        top_bar.addStretch(1)

        self.btn_dir_rtl = QPushButton(f"⇄ {tr.t('diff_dir_rtl')}")
        self.btn_dir_rtl.clicked.connect(lambda: self._set_direction("rtl"))
        self.btn_dir_ltr = QPushButton(f"⇄ {tr.t('diff_dir_ltr')}")
        self.btn_dir_ltr.clicked.connect(lambda: self._set_direction("ltr"))
        self.btn_dir_auto = QPushButton(tr.t("diff_dir_auto"))
        self.btn_dir_auto.clicked.connect(lambda: self._set_direction(self._auto_dir))
        top_bar.addWidget(self.btn_dir_rtl)
        top_bar.addWidget(self.btn_dir_ltr)
        top_bar.addWidget(self.btn_dir_auto)
        root.addLayout(top_bar)

        if pp and pp.warning_message:
            warn_lbl = QLabel(f"⚠ {pp.warning_message}")
            warn_lbl.setObjectName("BadgeWarn")
            warn_lbl.setWordWrap(True)
            root.addWidget(warn_lbl)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        container = QWidget()
        vbox = QVBoxLayout(container)
        vbox.setSpacing(12)

        raw_hdr_txt = "متن خام (تبدیل گفتار)" if tr.lang == "fa" else "Raw Transcript (ASR)"
        edit_hdr_txt = "متن اصلاح‌شده (قابل ویرایش)" if tr.lang == "fa" else "Edited Output (Editable)"

        for dec in decisions:
            card = QFrame()
            card.setObjectName("Card")
            cl = QVBoxLayout(card)
            cl.setContentsMargins(14, 12, 14, 12)
            cl.setSpacing(8)

            header = QHBoxLayout()
            ts = f"#{dec.index}  {format_srt_timestamp(dec.start)} → {format_srt_timestamp(dec.end)}"
            lbl_ts = QLabel(ts)
            lbl_ts.setObjectName("MutedLabel")
            lbl_ts.setStyleSheet("font-size: 12px; font-weight: 600;")
            header.addWidget(lbl_ts)

            badge_text = dec.status.value
            if dec.status in (SegmentStatus.REJECTED_FALLBACK, SegmentStatus.ERROR_FALLBACK) and dec.reason:
                badge_text = f"{dec.status.value} ({dec.reason})"
            badge = QLabel(badge_text)
            if dec.status == SegmentStatus.CHANGED:
                badge.setObjectName("BadgeOk")
            elif dec.status in (SegmentStatus.REJECTED_FALLBACK, SegmentStatus.ERROR_FALLBACK):
                badge.setObjectName("BadgeWarn")
                if dec.reason:
                    badge.setToolTip(dec.reason)
            else:
                badge.setObjectName("BadgeMuted")
            header.addWidget(badge)
            header.addStretch(1)

            btn_raw = QPushButton(tr.t("diff_use_raw"))
            btn_raw.setStyleSheet("padding: 4px 10px; font-size: 12px;")
            header.addWidget(btn_raw)
            cl.addLayout(header)

            cols = QHBoxLayout()
            cols.setSpacing(14)

            # Raw column
            raw_col = QVBoxLayout()
            raw_col.setSpacing(4)
            lbl_raw_hdr = QLabel(raw_hdr_txt)
            lbl_raw_hdr.setObjectName("MutedLabel")
            lbl_raw_hdr.setStyleSheet("font-size: 11px; font-weight: 600;")
            raw_col.addWidget(lbl_raw_hdr)
            raw_box = _DiffRichBox(is_preview=False)
            raw_col.addWidget(raw_box)
            raw_col.addStretch(1)
            cols.addLayout(raw_col, 1)
            self._raw_boxes.append((dec, raw_box))

            # Corrected + Editable column
            right_col = QVBoxLayout()
            right_col.setSpacing(6)
            lbl_edit_hdr = QLabel(edit_hdr_txt)
            lbl_edit_hdr.setObjectName("MutedLabel")
            lbl_edit_hdr.setStyleSheet("font-size: 11px; font-weight: 600;")
            right_col.addWidget(lbl_edit_hdr)

            if dec.status == SegmentStatus.CHANGED:
                preview = _DiffRichBox(is_preview=True)
                right_col.addWidget(preview)
                self._previews.append((dec, preview))

            editor = _AutoGrowPlainTextEdit(dec.final_text)
            right_col.addWidget(editor)
            right_col.addStretch(1)
            cols.addLayout(right_col, 1)

            btn_raw.clicked.connect(lambda _=False, ed=editor, txt=dec.raw_text: ed.setPlainText(txt))
            self._editors.append((dec, editor))

            cl.addLayout(cols)
            vbox.addWidget(card)

        vbox.addStretch(1)
        scroll.setWidget(container)
        root.addWidget(scroll, 1)

        footer = QHBoxLayout()
        footer.addStretch(1)
        btn_close = QPushButton(tr.t("close_btn"))
        btn_close.clicked.connect(self.reject)
        btn_save = QPushButton(tr.t("diff_save_btn"))
        btn_save.setObjectName("PrimaryButton")
        btn_save.clicked.connect(self._on_save)
        footer.addWidget(btn_close)
        footer.addWidget(btn_save)
        root.addLayout(footer)

        self._set_direction(self._current_dir)

    def showEvent(self, event) -> None:  # type: ignore[override]
        super().showEvent(event)
        QTimer.singleShot(0, self._refit_all_heights)

    def _refit_all_heights(self) -> None:
        for _dec, box in self._raw_boxes:
            box.fit_height()
        for _dec, box in self._previews:
            box.fit_height()
        for _dec, ed in self._editors:
            ed.fit_height()

    def _set_direction(self, direction: str) -> None:
        self._current_dir = direction
        for dec, raw_box in self._raw_boxes:
            raw_box.set_diff_html(_render_raw_diff_html(dec.raw_text, dec.final_text, direction), direction)
        for dec, preview in self._previews:
            preview.set_diff_html(
                _render_corrected_preview_html(dec.raw_text, dec.final_text, direction),
                direction,
            )
        for _dec, editor in self._editors:
            _apply_document_direction(editor, direction)
            editor.fit_height()

        self.btn_dir_rtl.setObjectName("AccentButton" if direction == "rtl" else "")
        self.btn_dir_ltr.setObjectName("AccentButton" if direction == "ltr" else "")
        for b in (self.btn_dir_rtl, self.btn_dir_ltr):
            b.style().unpolish(b)
            b.style().polish(b)

        QTimer.singleShot(0, self._refit_all_heights)

    def _on_save(self) -> None:
        pp = self.artifacts.post_process_result
        if not pp:
            return
        updated_segments = []
        edited_count = 0
        for idx, (dec, editor) in enumerate(self._editors):
            new_text = editor.toPlainText().strip() or dec.raw_text
            if new_text != dec.final_text:
                edited_count += 1
            dec.final_text = new_text
            seg = pp.corrected_segments[idx].clone(new_text)
            updated_segments.append(seg)

        pp.corrected_segments = updated_segments
        if self.artifacts.corrected_srt:
            write_text_utf8(
                self.artifacts.corrected_srt,
                segments_to_srt(updated_segments),
                with_bom=self.with_bom,
            )
        if self.artifacts.corrected_txt:
            write_text_utf8(
                self.artifacts.corrected_txt,
                segments_to_txt(updated_segments),
                with_bom=self.with_bom,
            )

        self.request_regenerate_txt = False
        if edited_count > 0 and self.artifacts.corrected_srt:
            reply = QMessageBox.question(
                self,
                self.tr.t("diff_regen_txt_title"),
                self.tr.t("diff_regen_txt_body", count=edited_count),
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.Yes,
            )
            if reply == QMessageBox.Yes:
                self.request_regenerate_txt = True
                self.accept()
                return

        QMessageBox.information(self, self.tr.t("diff_title"), self.tr.t("diff_saved_ok"))
        self.accept()
