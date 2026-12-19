"""Left sidebar: logo, navigation items, app info and profile."""
from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QFrame, QHBoxLayout, QPushButton, QVBoxLayout, QWidget

from core.app_info import APP_NAME, APP_VERSION
from ui.components import Avatar, HoverRepaint, KeyActivate, draw_focus_ring, make_label
from ui.icons import draw_icon
from ui.theme import BLUE, BORDER, ELECTRIC, MUTED, SIDEBAR, SIDEBAR_WIDTH, TEXT, VIOLET

NAV_ITEMS = [
    ("dashboard", "Dashboard", "dashboard"),
    ("projects", "My Projects", "folder"),
    ("templates", "Room Templates", "house"),
    ("furniture", "Furniture Library", "armchair"),
    ("tutorial", "Gesture Tutorial", "hand"),
    ("study", "Usability Study", "chart"),
    ("results", "Study Results", "chart"),
    ("settings", "Settings", "settings"),
]


class LogoMark(QWidget):
    def __init__(self, size=42, parent=None):
        super().__init__(parent)
        self.setFixedSize(size, size)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        g = QLinearGradient(r.topLeft(), r.bottomRight())
        g.setColorAt(0, QColor(BLUE)); g.setColorAt(1, QColor(VIOLET))
        p.setPen(Qt.NoPen); p.setBrush(g)
        p.drawRoundedRect(r, 13, 13)
        k = r.width() * 0.58
        draw_icon(p, "hand", QRectF(r.center().x() - k / 2, r.center().y() - k / 2, k, k), "white", 2.0)


class NavItem(KeyActivate, HoverRepaint, QPushButton):
    def __init__(self, key, label, icon, shortcut="", parent=None):
        super().__init__(parent)
        self.key, self.label, self.icon_name, self.active = key, label, icon, False
        self.setFixedHeight(46)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAccessibleName(label)
        self.setToolTip(f"{label}  ({shortcut})" if shortcut else label)

    def set_active(self, value):
        self.active = value
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect())
        hover, down = self.underMouse(), self.isDown()
        p.setPen(Qt.NoPen)
        if self.active:
            g = QLinearGradient(r.topLeft(), r.topRight())
            g.setColorAt(0, QColor(79, 140, 255, 75)); g.setColorAt(1, QColor(139, 92, 246, 35))
            p.setBrush(g); p.drawRoundedRect(r, 12, 12)
            p.setBrush(QColor(VIOLET)); p.drawRoundedRect(QRectF(0, 11, 3.5, r.height() - 22), 1.75, 1.75)
        elif hover:
            p.setBrush(QColor(255, 255, 255, 26 if down else 14)); p.drawRoundedRect(r, 12, 12)
        color = TEXT if (self.active or hover) else MUTED
        draw_icon(p, self.icon_name, QRectF(16, r.height() / 2 - 10, 20, 20), "#9DB9FF" if self.active else color)
        f = QFont(self.font()); f.setPixelSize(14)
        f.setWeight(QFont.Weight.DemiBold if self.active else QFont.Weight.Medium)
        p.setFont(f); p.setPen(QColor(color))
        p.drawText(QRectF(50, 0, r.width() - 56, r.height()), Qt.AlignVCenter | Qt.AlignLeft, self.label)
        if self.hasFocus():
            draw_focus_ring(p, r.adjusted(1, 1, -1, -1), 12)


class Sidebar(QFrame):
    navigate = Signal(str)
    help_requested = Signal()
    PARENT = {"room_selection": "dashboard", "workspace": "dashboard"}   # pages not in the menu highlight their parent

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedWidth(SIDEBAR_WIDTH)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 24, 16, 16)
        lay.setSpacing(6)

        logo = QHBoxLayout()
        logo.setContentsMargins(6, 0, 0, 0)
        logo.setSpacing(12)
        logo.addWidget(LogoMark(42))
        col = QVBoxLayout()
        col.setSpacing(0)
        title = make_label(APP_NAME, 19, 800)
        font = title.font(); font.setLetterSpacing(QFont.AbsoluteSpacing, 2.5); title.setFont(font)
        col.addWidget(title)
        col.addWidget(make_label("Interior Studio", 11, 500, MUTED))
        logo.addLayout(col)
        lay.addLayout(logo)
        lay.addSpacing(26)

        self.items = {}
        for n, (key, label, icon) in enumerate(NAV_ITEMS, 1):
            item = NavItem(key, label, icon, f"Alt+{n}")
            item.clicked.connect(lambda _=False, k=key: self.navigate.emit(k))
            lay.addWidget(item)
            self.items[key] = item
        lay.addStretch(1)

        help_btn = NavItem("help", "Help & gestures", "hand", "F1")
        help_btn.clicked.connect(self.help_requested)
        lay.addWidget(help_btn)
        welcome = NavItem("welcome", "Welcome tour", "house", "")
        welcome.setToolTip("Show the welcome screen again")
        welcome.clicked.connect(lambda: self.navigate.emit("welcome"))
        lay.addWidget(welcome)
        lay.addSpacing(6)
        lay.addWidget(make_label(f"Version {APP_VERSION}  ·  all processing stays on this computer", 12, 500, MUTED, True))
        lay.addSpacing(6)

        prof = QFrame(); prof.setObjectName("Tile")
        pl = QHBoxLayout(prof)
        pl.setContentsMargins(12, 10, 12, 10)
        pl.setSpacing(10)
        pl.addWidget(Avatar("G", 36))
        pc = QVBoxLayout(); pc.setSpacing(0)
        pc.addWidget(make_label("Guest Designer", 13, 600))
        pc.addWidget(make_label("Local profile", 11, 400, MUTED))
        pl.addLayout(pc, 1)
        lay.addWidget(prof)

    def set_active(self, key):
        key = self.PARENT.get(key, key)
        for k, item in self.items.items():
            item.set_active(k == key)

    def paintEvent(self, e):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(SIDEBAR))
        p.setPen(QPen(QColor(BORDER), 1))
        p.drawLine(self.width() - 1, 0, self.width() - 1, self.height())