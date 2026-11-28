"""Design tokens and the global Qt stylesheet.

Two accessibility options are read once at start-up from settings.json (so every module sees the same colours):
  large_ui      -> text 20 % bigger            high_contrast -> brighter text and borders, darker panels"""
from core.settings import settings as _settings

BG = "#0B1020"
BG_2 = "#101938"
SIDEBAR = "#0D1327"
PANEL = "#121A2F"
PANEL_2 = "#18223C"
BORDER = "#25304F"
BORDER_LIGHT = "#4A5A8C"
BLUE = "#2563EB"        # darker than before so white text on buttons passes WCAG AA (5.2:1)
ELECTRIC = "#4F8CFF"
VIOLET = "#7C3AED"      # white on this is 5.7:1
TEXT = "#F1F5F9"
MUTED = "#A8B5C9"        # secondary text, 7.6:1 on panels
FAINT = "#94A3B8"        # placeholder / disabled text, still above 4.5:1
FOCUS = "#FACC15"        # keyboard focus ring: high contrast on every background
INPUT_BORDER = "#5B6B99" # borders of inputs/controls, above the 3:1 non-text minimum
SIDEBAR_WIDTH = 230

UI_SCALE = 1.2 if _settings.large_ui else 1.0
if _settings.high_contrast:
    BG, BG_2, SIDEBAR, PANEL, PANEL_2 = "#050810", "#080D1E", "#060A16", "#0A0F1F", "#0F1730"
    BORDER, BORDER_LIGHT, INPUT_BORDER = "#7C8DB8", "#9FB0DC", "#9FB0DC"
    TEXT, MUTED, FAINT = "#FFFFFF", "#DCE3F0", "#C9D3E6"
    BLUE, VIOLET = "#1D4ED8", "#6D28D9"

_QSS = """
QWidget { font-family: "Segoe UI", "Inter", "SF Pro Text", "Helvetica Neue", Arial, sans-serif; font-size: @FS@px; color: @TEXT@; }
QMainWindow { background: @BG@; }
QLabel { background: transparent; }
QScrollArea { border: none; background: transparent; }
QWidget#Inner { background: transparent; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 4px 2px; }
QScrollBar::handle:vertical { background: #2A3558; border-radius: 4px; min-height: 30px; }
QScrollBar::handle:vertical:hover { background: #3B4A7A; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QFrame#Tile { background: rgba(255,255,255,10); border: 1px solid @BORDER@; border-radius: 14px; }
QFrame#Tile:hover { background: rgba(79,140,255,28); border: 1px solid @ELECTRIC@; }
QLabel#Chip { background: rgba(139,92,246,45); color: #C4B5FD; border-radius: 9px; padding: 3px 10px; font-size: 11px; font-weight: 600; }
QToolTip { background: @PANEL_2@; color: @TEXT@; border: 1px solid @BORDER_LIGHT@; padding: 6px 10px; font-size: 13px; }
QLineEdit:focus, QComboBox:focus { border: 2px solid @FOCUS@; }
QCheckBox:focus { outline: none; color: @FOCUS@; }
QCheckBox::indicator:focus { border: 2px solid @FOCUS@; }
QSlider:focus { outline: none; }
QSlider::handle:horizontal:focus { border: 3px solid @FOCUS@; }
QPushButton:focus { outline: none; }
QMenu { background: @PANEL_2@; border: 1px solid @BORDER@; border-radius: 8px; padding: 6px; }
QMenu::item { padding: 8px 18px; border-radius: 6px; color: @MUTED@; }
QMessageBox, QDialog { background: @PANEL@; }
QMessageBox QLabel { color: @TEXT@; }
QMessageBox QPushButton { background: @PANEL_2@; border: 1px solid @BORDER_LIGHT@; border-radius: 8px; padding: 7px 22px; min-width: 70px; }
QMessageBox QPushButton:hover { border-color: @ELECTRIC@; }
"""


def stylesheet() -> str:
    tokens = {"TEXT": TEXT, "BG": BG, "BORDER": BORDER, "BORDER_LIGHT": BORDER_LIGHT,
              "ELECTRIC": ELECTRIC, "FOCUS": FOCUS, "FS": str(round(13 * UI_SCALE)), "PANEL": PANEL, "PANEL_2": PANEL_2, "MUTED": MUTED}
    out = _QSS
    for k, v in tokens.items():
        out = out.replace(f"@{k}@", v)
    return out
