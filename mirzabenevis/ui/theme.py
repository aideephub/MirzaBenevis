# Copyright (C) 2026 MirzaBenevis Contributors
# License: GPL-3.0-or-later

"""Multi-theme (4 distinct Light/Dark accent palettes), Vazirmatn font loader, screen-fit helper, and RTL/LTR."""

from __future__ import annotations

from typing import TYPE_CHECKING

from mirzabenevis.core.logging_setup import get_logger
from mirzabenevis.core.paths import get_resource_path

if TYPE_CHECKING:
    from PyQt5.QtWidgets import QApplication, QWidget

logger = get_logger("theme")

_FONT_LOADED = False
_VAZIRMATN_FAMILY = "Vazirmatn"

# (theme_id, swatch_hex, name_en, name_fa)
THEME_SWATCHES: list[tuple[str, str, str, str]] = [
    ("turquoise", "#0D6E7A", "Persian Turquoise", "فیروزه‌ای ایرانی"),
    ("indigo", "#3B49A8", "Royal Indigo", "لاجوردی سلطنتی"),
    ("terracotta", "#B84C29", "Warm Terracotta", "سفالی گرم"),
    ("emerald", "#157A54", "Forest Emerald", "زمردی جنگلی"),
]

_ACCENT_PALETTES: dict[str, dict[str, str]] = {
    "turquoise": {
        "primary": "#0D6E7A",
        "primary_hover": "#095761",
        "accent": "#C45D2C",
        "accent_hover": "#A64B20",
        "light_bg": "#EDF5F6",
        "light_card_bg": "#FFFFFF",
        "light_card_border": "#CCE0E3",
        "light_info_bg": "#E0F0F3",
        "light_info_border": "#B2D7DE",
        "light_ticker_bg": "#F4FAFA",
        "light_tab_bg": "#DFECEE",
        "light_title": "#0B3D45",
        "light_section": "#12464F",
        "light_select_bg": "#DDF1F4",
        "light_accent_card_bg": "#FFF6F0",
        "light_accent_card_border": "#F0C8AE",
        "light_accent_label": "#8C3C16",
        "light_drop_hover_bg": "#E9F7F9",
        "dark_primary": "#1E9AA9",
        "dark_primary_hover": "#28B0C0",
        "dark_accent": "#DF7543",
        "dark_accent_hover": "#EE8856",
        "dark_select_bg": "#1A3840",
        "dark_accent_card_bg": "#271F1C",
        "dark_accent_card_border": "#57392B",
        "dark_accent_label": "#F2A884",
        "dark_drop_hover_bg": "#182A30",
    },
    "indigo": {
        "primary": "#3B49A8",
        "primary_hover": "#2D3887",
        "accent": "#C87A19",
        "accent_hover": "#A76311",
        "light_bg": "#EFF1F9",
        "light_card_bg": "#FFFFFF",
        "light_card_border": "#CFD5EC",
        "light_info_bg": "#E4E8FA",
        "light_info_border": "#BAC4F0",
        "light_ticker_bg": "#F5F6FC",
        "light_tab_bg": "#E2E5F3",
        "light_title": "#202A6B",
        "light_section": "#273275",
        "light_select_bg": "#E4EAFC",
        "light_accent_card_bg": "#FFF9EE",
        "light_accent_card_border": "#EED29E",
        "light_accent_label": "#8C520C",
        "light_drop_hover_bg": "#ECEFFE",
        "dark_primary": "#6677E8",
        "dark_primary_hover": "#7B8AF0",
        "dark_accent": "#E39735",
        "dark_accent_hover": "#F0A849",
        "dark_select_bg": "#252B4D",
        "dark_accent_card_bg": "#292319",
        "dark_accent_card_border": "#5A4424",
        "dark_accent_label": "#F5C478",
        "dark_drop_hover_bg": "#1E2238",
    },
    "terracotta": {
        "primary": "#B84C29",
        "primary_hover": "#973B1E",
        "accent": "#167075",
        "accent_hover": "#0F595E",
        "light_bg": "#F8F1EA",
        "light_card_bg": "#FFFDFB",
        "light_card_border": "#E5D3C4",
        "light_info_bg": "#F4E5D8",
        "light_info_border": "#DFC0A7",
        "light_ticker_bg": "#FBF6F1",
        "light_tab_bg": "#EDE1D6",
        "light_title": "#6D2A15",
        "light_section": "#632816",
        "light_select_bg": "#FAEAE3",
        "light_accent_card_bg": "#EEF8F8",
        "light_accent_card_border": "#B2DADB",
        "light_accent_label": "#0E5256",
        "light_drop_hover_bg": "#FDF3EE",
        "dark_primary": "#DE6D47",
        "dark_primary_hover": "#EB815D",
        "dark_accent": "#2AA0A6",
        "dark_accent_hover": "#3BB5BC",
        "dark_select_bg": "#3E231B",
        "dark_accent_card_bg": "#19292B",
        "dark_accent_card_border": "#2A5458",
        "dark_accent_label": "#7FD6DA",
        "dark_drop_hover_bg": "#2D1E1A",
    },
    "emerald": {
        "primary": "#157A54",
        "primary_hover": "#0F5E40",
        "accent": "#B86B1D",
        "accent_hover": "#965413",
        "light_bg": "#EDF5F0",
        "light_card_bg": "#FFFFFF",
        "light_card_border": "#C9E0D2",
        "light_info_bg": "#DFF1E6",
        "light_info_border": "#B0D9C0",
        "light_ticker_bg": "#F3FAF6",
        "light_tab_bg": "#DFECE4",
        "light_title": "#0D4B34",
        "light_section": "#13523B",
        "light_select_bg": "#E0F5EB",
        "light_accent_card_bg": "#FFF8EE",
        "light_accent_card_border": "#ECCDA2",
        "light_accent_label": "#7E4810",
        "light_drop_hover_bg": "#EAF9F1",
        "dark_primary": "#29A876",
        "dark_primary_hover": "#38BD88",
        "dark_accent": "#DC8B38",
        "dark_accent_hover": "#EA9D4E",
        "dark_select_bg": "#19382B",
        "dark_accent_card_bg": "#292218",
        "dark_accent_card_border": "#574122",
        "dark_accent_label": "#F0BA7B",
        "dark_drop_hover_bg": "#172B23",
    },
}


def fit_window_to_screen(
    widget: QWidget,
    preferred_w: int,
    preferred_h: int,
    min_w: int = 640,
    min_h: int = 480,
    fit_content: bool = True,
) -> None:
    """Size a window/dialog automatically to its populated content, clamped to screen geometry."""
    from PyQt5.QtWidgets import QApplication

    want_w = preferred_w
    want_h = preferred_h
    if fit_content:
        layout = widget.layout()
        if layout is not None:
            layout.activate()
        hint = widget.sizeHint()
        if hint.isValid():
            # Add a small breathing margin for DPI scaling and scrollbars
            want_w = max(preferred_w, hint.width() + 24)
            want_h = max(preferred_h, hint.height() + 24)

    app = QApplication.instance()
    screen = app.primaryScreen() if app else None
    if screen is not None:
        avail = screen.availableGeometry()
        max_w = max(min_w, int(avail.width() * 0.90))
        max_h = max(min_h, int(avail.height() * 0.88))
        target_w = min(want_w, max_w)
        target_h = min(want_h, max_h)
        widget.setMinimumSize(min(min_w, target_w), min(min_h, target_h))
        widget.resize(target_w, target_h)
        # Center neatly on the available screen area
        x = avail.x() + max(0, (avail.width() - target_w) // 2)
        y = avail.y() + max(0, (avail.height() - target_h) // 2)
        widget.move(x, y)
    else:
        widget.setMinimumSize(min_w, min_h)
        widget.resize(want_w, want_h)


def load_vazirmatn_fonts() -> str:
    """Register bundled Vazirmatn TTF fonts with Qt and return the family name."""
    global _FONT_LOADED, _VAZIRMATN_FAMILY
    if _FONT_LOADED:
        return _VAZIRMATN_FAMILY

    from PyQt5.QtGui import QFontDatabase

    font_dir = get_resource_path("mirzabenevis/assets/fonts")
    loaded_any = False
    for fname in ("Vazirmatn-Regular.ttf", "Vazirmatn-Medium.ttf", "Vazirmatn-Bold.ttf"):
        fpath = font_dir / fname
        if fpath.is_file():
            font_id = QFontDatabase.addApplicationFont(str(fpath))
            if font_id >= 0:
                families = QFontDatabase.applicationFontFamilies(font_id)
                if families:
                    _VAZIRMATN_FAMILY = families[0]
                    loaded_any = True

    if not loaded_any:
        logger.warning("Vazirmatn TTF fonts not found in %s; falling back to system font.", font_dir)
    _FONT_LOADED = True
    return _VAZIRMATN_FAMILY


def build_qss(
    font_family: str,
    theme_color: str = "turquoise",
    theme_mode: str = "light",
) -> str:
    """Generate a coherent QSS stylesheet for any of the 8 (4 color × 2 mode) palettes."""
    pal = _ACCENT_PALETTES.get(theme_color, _ACCENT_PALETTES["turquoise"])
    is_dark = theme_mode == "dark"

    if is_dark:
        tokens = {
            "font_family": font_family,
            "bg": "#12161C",
            "card_bg": "#1B212B",
            "card_border": "#2C3545",
            "footer_bg": "#161B23",
            "input_bg": "#232B38",
            "input_border": "#3A4659",
            "text": "#E7ECF2",
            "title_text": "#F2F6FA",
            "section_text": "#DCE5F0",
            "muted": "#9AA8BA",
            "info_bg": "#192638",
            "info_border": "#2A4366",
            "primary": pal["dark_primary"],
            "primary_hover": pal["dark_primary_hover"],
            "accent": pal["dark_accent"],
            "accent_hover": pal["dark_accent_hover"],
            "accent_card_bg": pal["dark_accent_card_bg"],
            "accent_card_border": pal["dark_accent_card_border"],
            "accent_label": pal["dark_accent_label"],
            "select_bg": pal["dark_select_bg"],
            "select_text": "#F2F6FA",
            "drop_hover_bg": pal["dark_drop_hover_bg"],
            "btn_bg": "#232B38",
            "btn_border": "#3A4659",
            "btn_hover_bg": "#2B3545",
            "btn_disabled_bg": "#1D232D",
            "btn_disabled_text": "#637083",
            "progress_bg": "#252E3C",
            "tab_bg": "#181E27",
            "tab_text": "#9AA8BA",
            "badge_ok_bg": "#153626",
            "badge_ok_text": "#6EE7B7",
            "badge_ok_border": "#225B3F",
            "badge_info_bg": "#182D4A",
            "badge_info_text": "#93C5FD",
            "badge_info_border": "#294B7A",
            "badge_accent_bg": "#3A2218",
            "badge_accent_text": "#FDBA74",
            "badge_accent_border": "#663B27",
            "badge_warn_bg": "#3B2D12",
            "badge_warn_text": "#FCD34D",
            "badge_warn_border": "#6B501B",
            "badge_danger_bg": "#3D1B1E",
            "badge_danger_text": "#FCA5A5",
            "badge_danger_border": "#6E2B30",
            "badge_muted_bg": "#252C38",
            "badge_muted_text": "#A7B4C4",
            "badge_muted_border": "#364052",
            "ticker_bg": "#161D26",
            "ticker_border": "#2C3545",
            "scroll_handle": "#3A4659",
        }
    else:
        tokens = {
            "font_family": font_family,
            "bg": pal["light_bg"],
            "card_bg": pal["light_card_bg"],
            "card_border": pal["light_card_border"],
            "footer_bg": pal["light_card_bg"],
            "input_bg": "#FFFFFF",
            "input_border": pal["light_card_border"],
            "text": "#1C2530",
            "title_text": pal["light_title"],
            "section_text": pal["light_section"],
            "muted": "#536270",
            "info_bg": pal["light_info_bg"],
            "info_border": pal["light_info_border"],
            "primary": pal["primary"],
            "primary_hover": pal["primary_hover"],
            "accent": pal["accent"],
            "accent_hover": pal["accent_hover"],
            "accent_card_bg": pal["light_accent_card_bg"],
            "accent_card_border": pal["light_accent_card_border"],
            "accent_label": pal["light_accent_label"],
            "select_bg": pal["light_select_bg"],
            "select_text": pal["light_title"],
            "drop_hover_bg": pal["light_drop_hover_bg"],
            "btn_bg": "#FFFFFF",
            "btn_border": pal["light_card_border"],
            "btn_hover_bg": pal["light_drop_hover_bg"],
            "btn_disabled_bg": pal["light_tab_bg"],
            "btn_disabled_text": "#9AA3AE",
            "progress_bg": pal["light_tab_bg"],
            "tab_bg": pal["light_tab_bg"],
            "tab_text": "#4B5563",
            "badge_ok_bg": "#E3F6EC",
            "badge_ok_text": "#146C43",
            "badge_ok_border": "#B6E6CC",
            "badge_info_bg": "#E8F1FD",
            "badge_info_text": "#274C87",
            "badge_info_border": "#C2D8FA",
            "badge_accent_bg": "#FFF0E5",
            "badge_accent_text": "#A6471B",
            "badge_accent_border": "#F4C7AA",
            "badge_warn_bg": "#FEF4DB",
            "badge_warn_text": "#8F520A",
            "badge_warn_border": "#F6DA93",
            "badge_danger_bg": "#FDE8E8",
            "badge_danger_text": "#9B1C1C",
            "badge_danger_border": "#F8B4B4",
            "badge_muted_bg": pal["light_tab_bg"],
            "badge_muted_text": "#4B5563",
            "badge_muted_border": pal["light_card_border"],
            "ticker_bg": pal["light_ticker_bg"],
            "ticker_border": pal["light_card_border"],
            "scroll_handle": pal["light_card_border"],
        }

    return _QSS_TEMPLATE.format(**tokens)


def apply_app_theme(
    app: QApplication,
    lang: str = "fa",
    theme_color: str = "turquoise",
    theme_mode: str = "light",
) -> None:
    """Apply selected color theme + light/dark mode, Vazirmatn font, and RTL/LTR direction."""
    from PyQt5.QtCore import Qt
    from PyQt5.QtGui import QFont

    family = load_vazirmatn_fonts()
    if lang == "fa":
        app.setLayoutDirection(Qt.RightToLeft)
        app.setFont(QFont(family, 11))
        chosen_font = family
    else:
        app.setLayoutDirection(Qt.LeftToRight)
        app.setFont(QFont("Segoe UI", 11))
        chosen_font = "Segoe UI"

    app.setStyleSheet(build_qss(chosen_font, theme_color=theme_color, theme_mode=theme_mode))


_QSS_TEMPLATE = """
QWidget {{
    font-family: "{font_family}", "Vazirmatn", "Segoe UI", sans-serif;
    font-size: 14px;
    color: {text};
    background-color: {bg};
}}

QMainWindow, QDialog {{
    background-color: {bg};
}}

QFrame#Card {{
    background-color: {card_bg};
    border: 1px solid {card_border};
    border-radius: 14px;
}}

QFrame#StickyFooter {{
    background-color: {footer_bg};
    border-top: 1px solid {card_border};
}}

QFrame#AccentCard {{
    background-color: {accent_card_bg};
    border: 1px solid {accent_card_border};
    border-radius: 14px;
}}

QFrame#InfoBanner {{
    background-color: {info_bg};
    border: 1px solid {info_border};
    border-radius: 12px;
}}

QFrame#TickerBox {{
    background-color: {ticker_bg};
    border: 1px solid {ticker_border};
    border-radius: 10px;
}}

QLabel#DiffRawBox, QTextEdit#DiffRawBox {{
    background-color: {ticker_bg};
    border: 1px solid {card_border};
    border-radius: 8px;
    padding: 8px;
    color: {text};
}}

QFrame#DropZone {{
    background-color: {card_bg};
    border: 2px dashed {primary};
    border-radius: 16px;
}}

QFrame#DropZone:hover {{
    border-color: {accent};
    background-color: {drop_hover_bg};
}}

QLabel {{
    background: transparent;
    color: {text};
}}

QLabel#TitleLabel {{
    font-size: 24px;
    font-weight: 700;
    color: {title_text};
    background: transparent;
}}

QLabel#SubtitleLabel {{
    font-size: 13px;
    color: {muted};
    background: transparent;
}}

QLabel#SectionLabel {{
    font-size: 15px;
    font-weight: 700;
    color: {section_text};
    background: transparent;
}}

QLabel#AccentSectionLabel {{
    font-size: 15px;
    font-weight: 700;
    color: {accent_label};
    background: transparent;
}}

QLabel#MutedLabel {{
    font-size: 13px;
    color: {muted};
    background: transparent;
}}

QLabel#DropTitleLabel {{
    font-size: 15px;
    font-weight: 700;
    color: {title_text};
    background: transparent;
}}

QLabel#BadgeOk {{
    background-color: {badge_ok_bg};
    color: {badge_ok_text};
    border: 1px solid {badge_ok_border};
    border-radius: 8px;
    padding: 4px 10px;
    font-size: 12px;
    font-weight: 600;
}}

QLabel#BadgeInfo {{
    background-color: {badge_info_bg};
    color: {badge_info_text};
    border: 1px solid {badge_info_border};
    border-radius: 8px;
    padding: 4px 10px;
    font-size: 12px;
    font-weight: 600;
}}

QLabel#BadgeAccent {{
    background-color: {badge_accent_bg};
    color: {badge_accent_text};
    border: 1px solid {badge_accent_border};
    border-radius: 8px;
    padding: 4px 10px;
    font-size: 12px;
    font-weight: 600;
}}

QLabel#BadgeWarn {{
    background-color: {badge_warn_bg};
    color: {badge_warn_text};
    border: 1px solid {badge_warn_border};
    border-radius: 8px;
    padding: 5px 10px;
    font-size: 12px;
    font-weight: 500;
}}

QLabel#BadgeDanger {{
    background-color: {badge_danger_bg};
    color: {badge_danger_text};
    border: 1px solid {badge_danger_border};
    border-radius: 8px;
    padding: 4px 10px;
    font-size: 12px;
    font-weight: 600;
}}

QLabel#BadgeMuted {{
    background-color: {badge_muted_bg};
    color: {badge_muted_text};
    border: 1px solid {badge_muted_border};
    border-radius: 8px;
    padding: 4px 10px;
    font-size: 12px;
}}

QPushButton {{
    background-color: {btn_bg};
    border: 1px solid {btn_border};
    border-radius: 10px;
    padding: 8px 15px;
    font-size: 13px;
    font-weight: 600;
    color: {text};
    min-height: 22px;
}}

QPushButton:hover {{
    background-color: {btn_hover_bg};
    border-color: {primary};
    color: {primary};
}}

QPushButton:disabled {{
    background-color: {btn_disabled_bg};
    color: {btn_disabled_text};
    border-color: {card_border};
}}

QPushButton#PrimaryButton {{
    background-color: {primary};
    color: #FFFFFF;
    border: none;
    border-radius: 12px;
    padding: 12px 26px;
    font-size: 15px;
    font-weight: 700;
    min-height: 26px;
}}

QPushButton#PrimaryButton:hover {{
    background-color: {primary_hover};
    color: #FFFFFF;
}}

QPushButton#PrimaryButton:disabled {{
    background-color: {btn_disabled_text};
    color: #F8FAFC;
}}

QPushButton#AccentButton {{
    background-color: {accent};
    color: #FFFFFF;
    border: none;
    border-radius: 10px;
    padding: 9px 16px;
    font-size: 13px;
    font-weight: 700;
}}

QPushButton#AccentButton:hover {{
    background-color: {accent_hover};
    color: #FFFFFF;
}}

QPushButton#DangerButton {{
    background-color: #C81E1E;
    color: #FFFFFF;
    border: none;
    border-radius: 12px;
    padding: 12px 26px;
    font-size: 15px;
    font-weight: 700;
    min-height: 26px;
}}

QPushButton#DangerButton:hover {{
    background-color: #9B1C1C;
    color: #FFFFFF;
}}

QPushButton#LinkButton {{
    background: transparent;
    border: none;
    color: {primary};
    font-size: 13px;
    font-weight: 700;
    padding: 4px 10px;
    text-decoration: underline;
}}

QPushButton#LinkButton:hover {{
    color: {accent};
}}

QComboBox, QLineEdit, QTextEdit, QPlainTextEdit, QDoubleSpinBox {{
    background-color: {input_bg};
    border: 1px solid {input_border};
    border-radius: 10px;
    padding: 8px 12px;
    font-size: 14px;
    color: {text};
    min-height: 24px;
}}

QComboBox:focus, QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QDoubleSpinBox:focus {{
    border: 2px solid {primary};
}}

QComboBox QAbstractItemView {{
    background-color: {card_bg};
    color: {text};
    selection-background-color: {select_bg};
    selection-color: {select_text};
    border: 1px solid {input_border};
    padding: 4px;
}}

QListWidget {{
    background-color: {input_bg};
    color: {text};
    border: 1px solid {card_border};
    border-radius: 10px;
    padding: 6px;
    font-size: 13px;
}}

QProgressBar {{
    background-color: {progress_bg};
    border: none;
    border-radius: 7px;
    height: 15px;
    text-align: center;
    font-size: 11px;
    font-weight: 600;
    color: {text};
}}

QProgressBar::chunk {{
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {primary}, stop:1 {accent});
    border-radius: 7px;
}}

QCheckBox {{
    spacing: 10px;
    font-size: 14px;
    color: {text};
    background: transparent;
}}

QCheckBox::indicator {{
    width: 19px;
    height: 19px;
    border-radius: 5px;
    border: 2px solid {muted};
    background: {input_bg};
}}

QCheckBox::indicator:checked {{
    background-color: {primary};
    border-color: {primary};
}}

QTabWidget::pane {{
    border: 1px solid {card_border};
    border-radius: 12px;
    background: {card_bg};
    padding: 10px;
}}

QTabBar::tab {{
    background: {tab_bg};
    color: {tab_text};
    padding: 10px 18px;
    border-top-left-radius: 10px;
    border-top-right-radius: 10px;
    margin-right: 4px;
    font-size: 13px;
    font-weight: 600;
}}

QTabBar::tab:selected {{
    background: {card_bg};
    color: {primary};
    border-bottom: 3px solid {accent};
    font-weight: 700;
}}

QScrollArea {{
    background: transparent;
    border: none;
}}

QScrollBar:vertical {{
    background: transparent;
    width: 10px;
    margin: 2px;
}}

QScrollBar::handle:vertical {{
    background: {scroll_handle};
    border-radius: 5px;
    min-height: 28px;
}}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
}}

QPushButton::menu-indicator {{
    image: none;
    width: 0px;
}}

QMenu {{
    background-color: {card_bg};
    color: {text};
    border: 1px solid {input_border};
    border-radius: 10px;
    padding: 6px;
    font-size: 13px;
}}

QMenu::item {{
    padding: 8px 14px;
    border-radius: 7px;
}}

QMenu::item:selected {{
    background-color: {select_bg};
    color: {select_text};
}}

QMenu::item:disabled {{
    color: {btn_disabled_text};
}}

QToolTip {{
    background-color: {card_bg};
    color: {text};
    border: 1px solid {primary};
    border-radius: 8px;
    padding: 7px 10px;
    font-size: 12px;
}}
"""
