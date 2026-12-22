"""Left sidebar: logo and navigation. In the 3D workspace it shrinks to icons, so the room gets the space."""
from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QFrame, QHBoxLayout, QPushButton, QVBoxLayout, QWidget

from core.app_info import APP_NAME
from ui.components import HoverGrow, KeyActivate, draw_focus_ring, make_label
from ui.icons import draw_icon
from ui.theme import BORDER, MAGENTA, MUTED, SIDEBAR, SIDEBAR_COMPACT, SIDEBAR_WIDTH, TEXT, VIOLET, font

NAV_ITEMS = [
    ("dashboard", "Dashboard", "dashboard"),
    ("projects", "My Projects", "folder"),
    ("templates", "Room Templates", "house"),
    ("furniture", "Furniture Library", "armchair"),
    ("tutorial", "Gesture Tutorial", "hand"),
    ("study", "Usability Study", "clipboard"),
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
        g.setColorAt(0, QColor(MAGENTA)); g.setColorAt(1, QColor(VIOLET))
        p.setPen(Qt.NoPen); p.setBrush(g)
        p.drawRoundedRect(r, 13, 13)
        k = r.width() * 0.58
        draw_icon(p, "hand", QRectF(r.center().x() - k / 2, r.center().y() - k / 2, k, k), "white", 2.0)


class NavItem(KeyActivate, HoverGrow, QPushButton):
    def __init__(self, key, label, icon, shortcut="", parent=None):
        super().__init__(parent)
        self.key, self.label, self.icon_name, self.active = key, label, icon, False
        self.compact = False
        self.setFixedHeight(50)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAccessibleName(label)
        self.setToolTip(f"{label}  ({shortcut})" if shortcut else label)

    def set_active(self, value):
        self.active = value
        self.update()

    def set_compact(self, value):
        self.compact = value
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = self.grown(self.rect(), 2)
        hover, down = self.underMouse(), self.isDown()
        if self.active:
            g = QLinearGradient(r.topLeft(), r.topRight())
            g.setColorAt(0, QColor(MAGENTA)); g.setColorAt(1, QColor(VIOLET))
            p.setPen(Qt.NoPen); p.setBrush(g); p.drawRoundedRect(r, 14, 14)
        elif hover:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(199, 125, 255, 60 if down else 34)); p.drawRoundedRect(r, 14, 14)
        color = TEXT if (self.active or hover) else MUTED
        k = 22 + 2 * self.grow
        x = r.center().x() if self.compact else 28
        draw_icon(p, self.icon_name, QRectF(x - k / 2, r.center().y() - k / 2, k, k), color, 2.0)
        if not self.compact:
            p.setFont(font(15, 600 if self.active else 500)); p.setPen(QColor(color))
            p.drawText(QRectF(52 + 2 * self.grow, 0, self.width() - 54, self.height()),
                       Qt.AlignVCenter | Qt.AlignLeft, self.label)
        if self.hasFocus():
            draw_focus_ring(p, r.adjusted(1, 1, -1, -1), 14)


class Sidebar(QFrame):
    navigate = Signal(str)
    help_requested = Signal()
    PARENT = {"room_selection": "dashboard", "workspace": "dashboard"}   # pages not in the menu highlight their parent

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedWidth(SIDEBAR_WIDTH)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 24, 14, 16)
        lay.setSpacing(4)

        logo = QHBoxLayout()
        logo.setContentsMargins(6, 0, 0, 0)
        logo.setSpacing(12)
        logo.addWidget(LogoMark(44))
        self.title = make_label(APP_NAME, 18, 800)
        logo.addWidget(self.title, 1)
        lay.addLayout(logo)
        lay.addSpacing(22)

        self.items = {}
        for n, (key, label, icon) in enumerate(NAV_ITEMS, 1):
            item = NavItem(key, label, icon, f"Alt+{n}")
            item.clicked.connect(lambda _=False, k=key: self.navigate.emit(k))
            lay.addWidget(item)
            self.items[key] = item
        lay.addStretch(1)

        help_btn = NavItem("help", "Help & gestures", "help", "F1")
        help_btn.clicked.connect(self.help_requested)
        lay.addWidget(help_btn)
        welcome = NavItem("welcome", "Welcome tour", "play", "")
        welcome.setToolTip("Show the welcome screen again")
        welcome.clicked.connect(lambda: self.navigate.emit("welcome"))
        lay.addWidget(welcome)
        self._all = list(self.items.values()) + [help_btn, welcome]

    def set_compact(self, value):
        self.setFixedWidth(SIDEBAR_COMPACT if value else SIDEBAR_WIDTH)
        self.title.setVisible(not value)
        for item in self._all:
            item.set_compact(value)

    def set_active(self, key):
        key = self.PARENT.get(key, key)
        for k, item in self.items.items():
            item.set_active(k == key)

    def paintEvent(self, e):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(SIDEBAR))
        p.setPen(QPen(QColor(BORDER), 1))
        p.drawLine(self.width() - 1, 0, self.width() - 1, self.height())
