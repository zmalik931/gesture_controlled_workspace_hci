"""Design tokens, the app font and the global Qt stylesheet.

Look: near-black purple surfaces, orchid-to-violet gradients, Montserrat (bundled in assets/fonts).

Two accessibility options are read once at start-up from settings.json (so every module sees the same colours):
  large_ui      -> text 20 % bigger            high_contrast -> brighter text and borders, darker panels"""
from pathlib import Path

from PySide6.QtGui import QFont, QFontDatabase

from core.settings import settings as _settings

ASSETS = Path(__file__).resolve().parent.parent / "assets"

BG = "#08050D"
BG_2 = "#1A0B2B"
SIDEBAR = "#0D0716"
PANEL = "#160D24"
PANEL_2 = "#1F1232"
FIELD = "#100919"         # inside of inputs
BORDER = "#35214D"
BORDER_LIGHT = "#6B4A8F"
MAGENTA = "#BF3AAE"       # gradient start; white text on it is 4.8:1
VIOLET = "#8B3DF0"        # gradient end; white text on it is 5.2:1
SOLID = "#A843D9"         # flat version of the gradient (checked boxes, step numbers)
ACCENT = "#C77DFF"        # outlines and highlights
LAVENDER = "#DDB3FF"      # accent text
TEXT = "#F7F2FC"
MUTED = "#BDAED0"         # secondary text, above 7:1 on panels
FAINT = "#9C8DB0"         # placeholder / disabled text, still above 4.5:1
FOCUS = "#FACC15"         # keyboard focus ring: high contrast on every background
INPUT_BORDER = "#7A5FA0"  # borders of inputs/controls, above the 3:1 non-text minimum
SIDEBAR_WIDTH = 248
SIDEBAR_COMPACT = 84      # icons only, used in the 3D workspace to give the room more space

UI_SCALE = 1.2 if _settings.large_ui else 1.0
if _settings.high_contrast:
    BG, BG_2, SIDEBAR, PANEL, PANEL_2 = "#030105", "#0D0517", "#050209", "#0A0512", "#120920"
    BORDER, BORDER_LIGHT, INPUT_BORDER = "#A98BCB", "#C9B0E6", "#C9B0E6"
    TEXT, MUTED, FAINT = "#FFFFFF", "#EADFF5", "#D6C8E6"
    MAGENTA, VIOLET = "#A32C94", "#7A2BE0"

FONT = "Montserrat"
FONT_STACK = f'"{FONT}", "Segoe UI", "Helvetica Neue", Arial, sans-serif'


def load_fonts():
    """Register the bundled font. Call once, after QApplication exists and before any widget is created."""
    for path in sorted((ASSETS / "fonts").glob("*.ttf")):
        QFontDatabase.addApplicationFont(str(path))


def font(px, weight=600):
    """The app font at a pixel size, for widgets that paint their own text."""
    f = QFont()
    f.setFamilies([FONT, "Segoe UI", "Arial"])
    f.setPixelSize(round(px * UI_SCALE))
    f.setWeight(QFont.Weight(weight))
    return f


_QSS = """
QWidget { font-family: @FONT@; font-size: @FS@px; color: @TEXT@; }
QMainWindow { background: @BG@; }
QLabel { background: transparent; }
QScrollArea { border: none; background: transparent; }
QWidget#Inner { background: transparent; }
QScrollBar:vertical { background: transparent; width: 12px; margin: 4px 2px; }
QScrollBar::handle:vertical { background: #4A2F6B; border-radius: 4px; min-height: 36px; }
QScrollBar::handle:vertical:hover { background: @ACCENT@; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QLabel#Chip { background: rgba(199,125,255,45); color: @LAVENDER@; border-radius: 12px; padding: 4px 12px;
              font-size: @SMALL@px; font-weight: 600; }
QToolTip { background: @PANEL_2@; color: @TEXT@; border: 1px solid @BORDER_LIGHT@; padding: 8px 12px; font-size: @SMALL@px; }

QLineEdit, QComboBox { background: @FIELD@; border: 1px solid @INPUT_BORDER@; border-radius: 12px;
                       padding: 10px 14px; color: @TEXT@; selection-background-color: @SOLID@; }
QLineEdit:hover, QComboBox:hover { border-color: @ACCENT@; }
QLineEdit:focus, QComboBox:focus { border: 2px solid @FOCUS@; padding: 9px 13px; }
QLineEdit:disabled, QComboBox:disabled { color: @FAINT@; border-color: @BORDER@; }
QComboBox { min-width: 120px; }
QComboBox::drop-down { border: none; width: 34px; }
QComboBox::down-arrow { image: url("@ICONS@/chevron.png"); width: 14px; height: 14px; }
QComboBox QAbstractItemView { background: @PANEL_2@; color: @TEXT@; border: 1px solid @BORDER_LIGHT@;
                              selection-background-color: #5A2A85; outline: none; padding: 4px; }

QCheckBox { spacing: 12px; padding: 4px 0; }
QCheckBox:hover { color: @LAVENDER@; }
QCheckBox:focus { outline: none; color: @FOCUS@; }
QCheckBox::indicator { width: 24px; height: 24px; border-radius: 7px; border: 2px solid @INPUT_BORDER@; background: @FIELD@; }
QCheckBox::indicator:hover { border-color: @ACCENT@; }
QCheckBox::indicator:checked { background: @SOLID@; border-color: @SOLID@; image: url("@ICONS@/check.png"); }
QCheckBox::indicator:focus { border: 2px solid @FOCUS@; }

QRadioButton { spacing: 6px; padding: 4px 0; }
QRadioButton::indicator { width: 22px; height: 22px; border-radius: 13px; border: 2px solid @INPUT_BORDER@; background: @FIELD@; }
QRadioButton::indicator:hover { border-color: @ACCENT@; }
QRadioButton::indicator:checked { background: @SOLID@; border-color: @SOLID@; image: url("@ICONS@/check.png"); }
QRadioButton:focus { outline: none; color: @FOCUS@; }

QSlider { min-height: 28px; }
QSlider::groove:horizontal { height: 8px; background: #33204A; border-radius: 4px; }
QSlider::sub-page:horizontal { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 @MAGENTA@, stop:1 @VIOLET@); border-radius: 4px; }
QSlider::handle:horizontal { background: @TEXT@; border: 3px solid @ACCENT@; width: 16px; height: 16px; margin: -7px 0; border-radius: 11px; }
QSlider::handle:horizontal:hover { background: @ACCENT@; border-color: @TEXT@; }
QSlider:focus { outline: none; }
QSlider::handle:horizontal:focus { border: 3px solid @FOCUS@; }

QPushButton:focus { outline: none; }
QMenu { background: @PANEL_2@; border: 1px solid @BORDER@; border-radius: 8px; padding: 6px; }
QMenu::item { padding: 10px 20px; border-radius: 6px; color: @MUTED@; }
QMenu::item:selected { background: #3A2157; color: @TEXT@; }
QMessageBox, QDialog { background: @PANEL@; }
QMessageBox QLabel { color: @TEXT@; }
QMessageBox QPushButton { background: @PANEL_2@; border: 1px solid @INPUT_BORDER@; border-radius: 12px;
                          padding: 10px 18px; margin: 4px; min-width: 110px; }
QMessageBox QPushButton:hover { background: #3A2157; border-color: @ACCENT@; margin: 1px; padding: 13px 21px; }
QMessageBox QPushButton:default { border: 2px solid @ACCENT@; }
QMessageBox QPushButton:focus { border: 2px solid @FOCUS@; }
"""


def stylesheet() -> str:
    tokens = {name: value for name, value in globals().items() if name.isupper() and isinstance(value, str)}
    tokens.update(FONT=FONT_STACK, FS=str(round(15 * UI_SCALE)), SMALL=str(round(14 * UI_SCALE)),
                  ICONS=(ASSETS / "icons").as_posix())
    out = _QSS
    for k, v in tokens.items():
        out = out.replace(f"@{k}@", v)
    return out
