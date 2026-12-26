"""Onaylı tasarım tokenları (docs/03-tasarim.md §3) ve Qt stil sayfası."""
from __future__ import annotations

BG = "#1e1e1e"
CHROME = "#2b2b2b"
BORDER = "#3a3a3a"
BORDER2 = "#444444"
TEXT = "#d9d9d9"
MUTED = "#a8a8a8"
ACCENT = "#f07c6b"
ACCENT_TEXT = "#1e1e1e"
MODEL = "#9a9ef0"
MODEL_SELECTED = "#b8bbff"
SUPPORT = "#ef8f7e"
SUPPORT_SELECTED = "#ffe08a"   # seçili destek (onaylı tasarım A): destek rengiyle açıklıkça da ayrışır
RAFT = "#e8806f"
NO_SUPPORT = "#4fc3b5"          # desteksiz işaretli bölge (fırça): model ve destek renklerinden ayrışır
PLATE = "#2e2e2e"
GRID = "#3a3a3a"
VOLUME = "#4a4a4a"
# etkin olmayan plakalar (Y2, docs/superpowers/specs/2026-11-28-coklu-plaka-y2-design.md)
MODEL_DIM = "#55576e"
SUPPORT_DIM = "#6b4a45"
PLATE_DIM = "#262626"
GRID_DIM = "#2c2c2c"
VOLUME_DIM = "#353535"
DIM_OPACITY = 0.55
LOGO = "#e5483a"

FONT_HEAD = "Montserrat"
FONT_BODY = "Mulish"

QSS = f"""
* {{ font-family: "{FONT_BODY}", "Segoe UI", sans-serif; font-size: 12px; color: {TEXT}; }}
QMainWindow, QWidget#root {{ background: {BG}; }}
QWidget#chrome {{ background: {CHROME}; }}
QLabel#title {{ color: #cfcfcf; }}
QPushButton#moduleTab {{
    background: transparent; border: 0; border-bottom: 2px solid transparent;
    padding: 7px 4px 5px; color: {MUTED}; font-family: "{FONT_HEAD}"; font-weight: 600; letter-spacing: 1px;
}}
QPushButton#moduleTab:checked {{ color: #ffffff; border-bottom-color: {ACCENT}; }}
QToolButton#tool {{
    background: transparent; border: 0; border-radius: 4px; color: #cfcfcf; font-size: 10px;
    padding: 4px 2px 2px 2px;
}}
QToolButton#tool:hover {{ background: #353535; }}
QToolButton#tool:checked {{ background: #3d3d3d; color: #ffffff; }}
QToolButton#tool:disabled {{ color: #6a6a6a; }}
QToolButton#iconBtn {{ background: transparent; border: 0; padding: 4px; }}
QToolButton#iconBtn:hover {{ background: #353535; border-radius: 4px; }}
QFrame#floatPanel {{
    background: rgba(43,43,43,245); border: 1px solid #3d3d3d; border-radius: 4px;
}}
QLabel#panelTitle {{ color: #e6e6e6; font-weight: 600; }}
QPushButton {{
    background: #383838; border: 1px solid {BORDER2}; border-radius: 3px; padding: 5px 8px; color: #e6e6e6;
}}
QPushButton:hover {{ background: #444444; }}
QPushButton:disabled {{ color: #6a6a6a; }}
QCheckBox {{ spacing: 6px; }}
QPushButton#accent {{
    background: {ACCENT}; color: {ACCENT_TEXT}; border: 0; padding: 7px; font-weight: 700;
}}
QPushButton#accent:hover {{ background: #f4917f; }}
QPushButton#accent:disabled {{ background: #3d3d3d; color: #6a6a6a; }}
QPushButton#plateTab {{
    background: {CHROME}; border: 0; padding: 4px 12px; color: #bdbdbd;
}}
QPushButton#plateTab:checked {{ background: #3a3a3a; color: #ffffff; border-bottom: 2px solid {ACCENT}; }}
QLabel#info {{ color: #d0d0d0; font-size: 11px; background: transparent; }}
QLabel#hint {{ color: {MUTED}; font-size: 11px; }}
QListWidget {{ background: transparent; border: 0; }}
QListWidget::item {{ padding: 4px 6px; }}
QListWidget::item:selected {{ background: #3d3d3d; color: #ffffff; }}
QLineEdit, QDoubleSpinBox, QSpinBox, QComboBox {{
    background: #1f1f1f; border: 1px solid {BORDER2}; padding: 3px 6px; color: #e6e6e6;
}}
QSlider::groove:vertical {{ background: #4a4a4a; width: 2px; }}
QSlider::handle:vertical {{ background: #ffffff; height: 10px; width: 10px; margin: 0 -4px; border-radius: 5px; }}
QMenu {{ background: {CHROME}; border: 1px solid {BORDER2}; }}
QMenu::item:selected {{ background: #3d3d3d; }}
QToolTip {{ background: {CHROME}; color: {TEXT}; border: 1px solid {BORDER2}; }}
"""
