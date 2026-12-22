"""Left sidebar.

The menu is drawn as a tracked hand: a thin line with one point per page, like the bones and joints MediaPipe finds in
a hand. The marker 'pinches' the point of the page you are on and glides along the line when you go somewhere else.
In the 3D workspace the sidebar shrinks to icons, so the room gets the space."""
from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import QFrame, QPushButton, QVBoxLayout, QWidget

from core.app_info import APP_NAME
from core.settings import settings
from ui.components import HoverGrow, KeyActivate, display_font, draw_focus_ring
from ui.icons import draw_icon
from ui.theme import ACCENT, BORDER_LIGHT, MUTED, SIDEBAR, SIDEBAR_COMPACT, SIDEBAR_WIDTH, TEXT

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
GROUP_STARTS = ("tutorial", "settings")     # a little air before these: design | learn and test | settings
LINE_X = 30                                 # where the tracking line runs
LABEL_X = 54


def fit(f, text, width):
    """Make the font smaller until the text fits (large-text mode, long names)."""
    while QFontMetrics(f).horizontalAdvance(text) > width and f.pixelSize() > 12:
        f.setPixelSize(f.pixelSize() - 1)
    return f


class LogoMark(QWidget):
    """Two fingers closing on a point: the pinch, drawn with the same joints and bones as the tracked hand."""
    JOINTS = [(0.10, 0.52), (0.30, 0.22), (0.60, 0.20), (0.84, 0.42),       # index finger
              (0.28, 0.88), (0.58, 0.84)]                                   # thumb
    BONES = [(0, 1), (1, 2), (2, 3), (0, 4), (4, 5), (5, 3)]

    def __init__(self, size=42, parent=None):
        super().__init__(parent)
        self.setFixedSize(size, size)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        s = self.width()
        pts = [QPointF(x * s, y * s) for x, y in self.JOINTS]
        p.setPen(QPen(QColor(TEXT), s * 0.055, Qt.SolidLine, Qt.RoundCap))
        for a, b in self.BONES:
            p.drawLine(pts[a], pts[b])
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(TEXT))
        for q in pts:
            p.drawEllipse(q, s * 0.062, s * 0.062)
        p.setBrush(QColor(ACCENT))                     # where the fingertips meet
        p.drawEllipse(pts[3], s * 0.13, s * 0.13)


class Brand(QWidget):
    """The name, as large as the sidebar allows; only the mark when the sidebar is compact."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(72)
        self.setAccessibleName(APP_NAME)
        self.compact = False
        self.mark = LogoMark(40, self)

    def set_compact(self, value):
        self.compact = value
        self.mark.setVisible(value)
        self.update()

    def resizeEvent(self, e):
        self.mark.move((self.width() - self.mark.width()) // 2, 12)
        super().resizeEvent(e)

    def paintEvent(self, e):
        if self.compact:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setFont(fit(display_font(36, 800), APP_NAME, self.width() - 40))
        p.setPen(QColor(TEXT))
        p.drawText(QRectF(20, 0, self.width() - 20, self.height()), Qt.AlignVCenter | Qt.AlignLeft, APP_NAME)


class NavItem(KeyActivate, HoverGrow, QPushButton):
    """One page. Wide: a point on the line and its name. Compact: an icon. Pointing at it moves the name outwards."""
    def __init__(self, key, label, icon, shortcut="", parent=None, small=False):
        super().__init__(parent)
        self.key, self.label, self.icon_name, self.active = key, label, icon, False
        self.compact, self.small = False, small
        self.setFixedHeight(44 if small else 50)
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
        lit = self.active or self.underMouse()
        color = QColor(ACCENT if self.active and self.compact else (TEXT if lit else MUTED))
        if self.compact or self.small:
            k = (22 if self.small else 24) + 3 * self.grow
            x = self.width() / 2 if self.compact else LINE_X
            draw_icon(p, self.icon_name, QRectF(x - k / 2, self.height() / 2 - k / 2, k, k), color, 1.9)
        if not self.compact:
            f = display_font(16 if self.small else (19 if self.active else 18), 700 if self.active else 600)
            p.setFont(fit(f, self.label, self.width() - LABEL_X - 14))
            p.setPen(color)
            p.drawText(QRectF(LABEL_X + 7 * self.grow, 0, self.width() - LABEL_X, self.height()),
                       Qt.AlignVCenter | Qt.AlignLeft, self.label)
        if self.hasFocus():
            draw_focus_ring(p, QRectF(self.rect()).adjusted(8, 4, -8, -4), 10)


class Sidebar(QFrame):
    navigate = Signal(str)
    help_requested = Signal()
    PARENT = {"room_selection": "dashboard", "workspace": "dashboard"}   # pages not in the menu highlight their parent

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedWidth(SIDEBAR_WIDTH)
        self.compact, self._current, self._marker = False, None, None
        self._glide = QVariantAnimation(self)
        self._glide.setDuration(320)
        self._glide.setEasingCurve(QEasingCurve.InOutCubic)
        self._glide.valueChanged.connect(self._move_marker)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 18, 0, 14)
        lay.setSpacing(0)
        self.brand = Brand()
        lay.addWidget(self.brand)
        lay.addSpacing(10)

        self.items = {}
        for n, (key, label, icon) in enumerate(NAV_ITEMS, 1):
            if key in GROUP_STARTS:
                lay.addSpacing(14)
            item = NavItem(key, label, icon, f"Alt+{n}")
            item.clicked.connect(lambda _=False, k=key: self.navigate.emit(k))
            lay.addWidget(item)
            self.items[key] = item
        lay.addStretch(1)

        help_btn = NavItem("help", "Help & gestures", "help", "F1", small=True)
        help_btn.clicked.connect(self.help_requested)
        lay.addWidget(help_btn)
        welcome = NavItem("welcome", "Welcome tour", "play", "", small=True)
        welcome.setToolTip("Show the welcome screen again")
        welcome.clicked.connect(lambda: self.navigate.emit("welcome"))
        lay.addWidget(welcome)
        self._all = list(self.items.values()) + [help_btn, welcome]
        self.brand.set_compact(False)

    def set_compact(self, value):
        self.compact = value
        self.setFixedWidth(SIDEBAR_COMPACT if value else SIDEBAR_WIDTH)
        self.brand.set_compact(value)
        for item in self._all:
            item.set_compact(value)
        self.update()

    def set_active(self, key):
        key = self.PARENT.get(key, key)
        for k, item in self.items.items():
            item.set_active(k == key)
        before, self._current = self._current, key if key in self.items else None
        if self._current is None or before is None or before == self._current or settings.reduce_motion:
            self._glide.stop()
            self._marker = None                        # sits on the current point
        else:
            start = self._marker if self._marker is not None else self._point(before)
            self._glide.stop()
            self._glide.setStartValue(float(start))
            self._glide.setEndValue(float(self._point(self._current)))
            self._glide.start()
        self.update()

    def _point(self, key):
        return self.items[key].geometry().center().y() + 0.5

    def _move_marker(self, y):
        self._marker = float(y)
        self.update()

    def resizeEvent(self, e):
        self._glide.stop()
        self._marker = None
        super().resizeEvent(e)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor(SIDEBAR))
        here = None
        if self._current is not None:
            here = self._marker if self._marker is not None else self._point(self._current)
        if self.compact:
            if here is not None:                       # icons: a short bar at the edge shows the current page
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(ACCENT))
                p.drawRoundedRect(QRectF(0, here - 15, 4, 30), 2, 2)
            return
        ys = [self._point(k) for k in self.items]
        p.setPen(QPen(QColor(BORDER_LIGHT), 1.6))      # the bone
        p.drawLine(QPointF(LINE_X, ys[0]), QPointF(LINE_X, ys[-1]))
        p.setPen(QPen(QColor(BORDER_LIGHT), 1.6))      # the joints
        p.setBrush(QColor(SIDEBAR))
        for y in ys:
            p.drawEllipse(QPointF(LINE_X, y), 4.5, 4.5)
        if here is not None:                           # the pinch
            p.setPen(QPen(QColor(ACCENT), 2))
            p.drawEllipse(QPointF(LINE_X, here), 11, 11)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(TEXT))
            p.drawEllipse(QPointF(LINE_X, here), 5, 5)
