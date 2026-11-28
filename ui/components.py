"""Reusable UI building blocks (cards, buttons, search bar, header, grids...)."""
from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import QEvent, QPoint, QPropertyAnimation, QRectF, QPointF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import (QFrame, QGraphicsDropShadowEffect, QGridLayout, QHBoxLayout,
                               QLabel, QLineEdit, QMenu, QPushButton, QScrollArea,
                               QSizePolicy, QVBoxLayout, QWidget)

from core.settings import settings
from ui.art import file_factory, kind_for_room, scene_factory
from ui.icons import draw_icon
from ui.theme import (BG, BG_2, BLUE, BORDER, BORDER_LIGHT, ELECTRIC, FAINT, FOCUS, INPUT_BORDER, MUTED, PANEL,
                      PANEL_2, TEXT, UI_SCALE, VIOLET)

MIN_TEXT = 12      # smallest text size used anywhere (px)
MIN_TARGET = 40    # smallest clickable height (px)


def make_label(text, size=13, weight=400, color=TEXT, wrap=False, rich=False):
    lbl = QLabel(text)
    if rich:
        lbl.setTextFormat(Qt.RichText)
    lbl.setWordWrap(wrap)
    size = round(max(size, MIN_TEXT) * UI_SCALE)
    lbl.setStyleSheet(f"color:{color};font-size:{size}px;font-weight:{weight};background:transparent;")
    return lbl


def format_modified(dt: datetime) -> str:
    today, d = datetime.now().date(), dt.date()
    if d == today:
        return f"Today, {dt:%H:%M}"
    if (today - d).days == 1:
        return f"Yesterday, {dt:%H:%M}"
    return f"{dt:%d %b %Y}"


class HoverRepaint:
    def enterEvent(self, e):
        self.update()
        super().enterEvent(e)

    def leaveEvent(self, e):
        self.update()
        super().leaveEvent(e)


def draw_focus_ring(p, rect, radius):
    """Yellow ring drawn around a control that has keyboard focus."""
    p.save()
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(QColor(FOCUS), 2.4))
    p.drawRoundedRect(QRectF(rect).adjusted(-1, -1, 1, 1), radius, radius)
    p.restore()


class KeyActivate:
    """Mixin: Enter / Return presses a button (Space already does)."""
    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter):
            self.click()
            return
        super().keyPressEvent(e)


class Backdrop(QWidget):
    """Window background: navy gradient with soft violet/blue glows."""
    def paintEvent(self, e):
        p = QPainter(self)
        r = QRectF(self.rect())
        g = QLinearGradient(0, 0, 0, r.height())
        g.setColorAt(0, QColor(BG_2)); g.setColorAt(1, QColor(BG))
        p.fillRect(r, g)
        for cx, cy, col in ((r.width() * 0.88, 0, QColor(139, 92, 246, 48)),
                            (r.width() * 0.25, r.height(), QColor(59, 130, 246, 34))):
            glow = QRadialGradient(QPointF(cx, cy), max(r.width(), 400) * 0.5)
            glow.setColorAt(0, col)
            glow.setColorAt(1, QColor(col.red(), col.green(), col.blue(), 0))
            p.fillRect(r, glow)


class Card(QFrame):
    """Rounded panel with shadow; if clickable it glows on hover and emits clicked."""
    clicked = Signal()

    def __init__(self, clickable=False, radius=18, fill=(PANEL, PANEL_2), hover_glow=True, parent=None):
        super().__init__(parent)
        self._clickable, self._radius, self._fill = clickable, radius, fill
        self._glow = hover_glow and clickable
        self._hover = False
        self._shadow = QGraphicsDropShadowEffect(self)
        self._shadow.setBlurRadius(22)
        self._shadow.setOffset(0, 6)
        self._shadow.setColor(QColor(0, 0, 0, 110))
        self.setGraphicsEffect(self._shadow)
        self._anim = QPropertyAnimation(self._shadow, b"blurRadius", self)
        self._anim.setDuration(180)
        if clickable:
            self.setCursor(Qt.PointingHandCursor)
            self.setFocusPolicy(Qt.TabFocus)            # reachable with the Tab key, no ring after a mouse click

    def keyPressEvent(self, e):
        if self._clickable and e.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.clicked.emit()
            return
        super().keyPressEvent(e)

    def _set_hover(self, hover):
        self._hover = hover
        if self._glow:
            self._anim.setDuration(0 if settings.reduce_motion else 180)
            self._shadow.setColor(QColor(79, 140, 255, 150) if hover else QColor(0, 0, 0, 110))
            self._anim.stop()
            self._anim.setStartValue(self._shadow.blurRadius())
            self._anim.setEndValue(38.0 if hover else 22.0)
            self._anim.start()
        self.update()

    def enterEvent(self, e):
        self._set_hover(True)
        super().enterEvent(e)

    def leaveEvent(self, e):
        self._set_hover(False)
        super().leaveEvent(e)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        g = QLinearGradient(r.topLeft(), r.bottomRight())
        g.setColorAt(0, QColor(self._fill[0])); g.setColorAt(1, QColor(self._fill[1]))
        p.setBrush(g)
        p.setPen(QPen(QColor(ELECTRIC if (self._hover and self._glow) else BORDER), 1.2))
        p.drawRoundedRect(r, self._radius, self._radius)
        if self._clickable and self.hasFocus():
            draw_focus_ring(p, r, self._radius)

    def mousePressEvent(self, e):
        if self._clickable:
            e.accept()
        else:
            super().mousePressEvent(e)

    def mouseReleaseEvent(self, e):
        if self._clickable and e.button() == Qt.LeftButton and self.rect().contains(e.position().toPoint()):
            self.clicked.emit()
        super().mouseReleaseEvent(e)


class GradientButton(KeyActivate, HoverRepaint, QPushButton):
    def __init__(self, text, primary=True, height=46, parent=None, danger=False):
        super().__init__(text, parent)
        self.primary = primary
        self.danger = danger            # destructive action: red outline and text
        self.setFixedHeight(max(height, MIN_TARGET))
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAccessibleName(text.strip("+←→ ").strip() or text)
        self.setMinimumWidth(len(text) * 8 + 40)
        f = QFont(self.font()); f.setPixelSize(13); f.setWeight(QFont.Weight.DemiBold)
        self.setFont(f)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        hover, down = self.underMouse(), self.isDown()
        if self.primary:
            c1, c2 = QColor(BLUE), QColor(VIOLET)
            if hover:
                c1, c2 = c1.lighter(114), c2.lighter(114)
            if down:
                c1, c2 = c1.darker(118), c2.darker(118)
            g = QLinearGradient(r.topLeft(), r.topRight())
            g.setColorAt(0, c1); g.setColorAt(1, c2)
            p.setPen(Qt.NoPen); p.setBrush(g)
        else:
            p.setBrush(QColor(255, 255, 255, 34 if down else (20 if hover else 8)))
            p.setPen(QPen(QColor("#EF4444" if self.danger else (ELECTRIC if hover else INPUT_BORDER)), 1.4))
        p.drawRoundedRect(r, 12, 12)
        p.setPen(QColor("#FCA5A5" if self.danger and self.isEnabled() else (TEXT if self.isEnabled() else FAINT)))
        p.setFont(self.font())
        p.drawText(r, Qt.AlignCenter, self.text())
        if self.hasFocus():
            draw_focus_ring(p, r, 12)


class IconLabel(QWidget):
    def __init__(self, name, size=20, color=MUTED, parent=None):
        super().__init__(parent)
        self.name, self.color = name, color
        self.setFixedSize(size, size)

    def paintEvent(self, e):
        p = QPainter(self)
        draw_icon(p, self.name, QRectF(self.rect()), self.color)


class IconBadge(QWidget):
    def __init__(self, name, size=44, parent=None):
        super().__init__(parent)
        self.name = name
        self.setFixedSize(size, size)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        g = QLinearGradient(r.topLeft(), r.bottomRight())
        g.setColorAt(0, QColor(59, 130, 246, 90)); g.setColorAt(1, QColor(139, 92, 246, 90))
        p.setBrush(g); p.setPen(QPen(QColor(79, 140, 255, 110), 1))
        p.drawRoundedRect(r, r.width() * 0.3, r.width() * 0.3)
        k = r.width() * 0.52
        draw_icon(p, self.name, QRectF(r.center().x() - k / 2, r.center().y() - k / 2, k, k), "#C7D8FF")


class IconButton(KeyActivate, HoverRepaint, QPushButton):
    def __init__(self, name, tooltip="", size=40, parent=None):
        super().__init__(parent)
        self.name = name
        size = max(size, 44)
        self.setFixedSize(size, size)
        self.setToolTip(tooltip)
        self.setAccessibleName(tooltip or name)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        hover = self.underMouse()
        p.setBrush(QColor(79, 140, 255, 45 if self.isDown() else (26 if hover else 0)) if hover else QColor(PANEL))
        p.setPen(QPen(QColor(ELECTRIC if hover else INPUT_BORDER), 1.2))
        p.drawEllipse(r)
        c = r.center()
        if self.name == "help":
            f = QFont(self.font()); f.setPixelSize(19); f.setWeight(QFont.Weight.Bold)
            p.setFont(f); p.setPen(QColor(TEXT if hover else MUTED))
            p.drawText(r, Qt.AlignCenter, "?")
        else:
            draw_icon(p, self.name, QRectF(c.x() - 10, c.y() - 10, 20, 20), TEXT if hover else MUTED)
        if self.hasFocus():
            draw_focus_ring(p, r.adjusted(1, 1, -1, -1), r.width() / 2)


class Avatar(QWidget):
    def __init__(self, letter="G", size=40, parent=None):
        super().__init__(parent)
        self.letter = letter
        self.setFixedSize(size, size)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        g = QLinearGradient(r.topLeft(), r.bottomRight())
        g.setColorAt(0, QColor(BLUE)); g.setColorAt(1, QColor(VIOLET))
        p.setPen(Qt.NoPen); p.setBrush(g); p.drawEllipse(r)
        f = QFont(self.font()); f.setPixelSize(int(r.height() * 0.42)); f.setBold(True)
        p.setFont(f); p.setPen(QColor("white"))
        p.drawText(r, Qt.AlignCenter, self.letter)


class RoundedImage(QWidget):
    """Draws a pixmap produced by factory(w, h) clipped to rounded corners (HiDPI aware)."""
    def __init__(self, factory, radius=16, parent=None):
        super().__init__(parent)
        self._factory, self._radius = factory, radius
        self._cache, self._key = None, None
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        path = QPainterPath()
        path.addRoundedRect(QRectF(self.rect()), self._radius, self._radius)
        p.setClipPath(path)
        dpr = self.devicePixelRatioF()
        key = (self.width(), self.height(), dpr)
        if key != self._key:
            pm = self._factory(int(self.width() * dpr), int(self.height() * dpr))
            pm.setDevicePixelRatio(dpr)
            self._cache, self._key = pm, key
        p.drawPixmap(0, 0, self._cache)


class SearchBar(QFrame):
    textChanged = Signal(str)

    def __init__(self, placeholder="Search your projects...", parent=None):
        super().__init__(parent)
        self.setFixedHeight(42)
        self.setMinimumWidth(240)
        self._focus = False
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 0, 12, 0)
        lay.setSpacing(10)
        lay.addWidget(IconLabel("search", 18, MUTED))
        self.edit = QLineEdit()
        self.edit.setPlaceholderText(placeholder)
        self.edit.setAccessibleName(placeholder.rstrip("."))
        self.edit.setClearButtonEnabled(True)
        self.edit.setStyleSheet("QLineEdit{background:transparent;border:none;color:#F1F5F9;"
                                "font-size:14px;selection-background-color:#2563EB;}")
        self.edit.textChanged.connect(self.textChanged)
        self.edit.installEventFilter(self)
        lay.addWidget(self.edit, 1)

    def eventFilter(self, obj, ev):
        if obj is self.edit and ev.type() in (QEvent.FocusIn, QEvent.FocusOut):
            self._focus = ev.type() == QEvent.FocusIn
            self.update()
        return super().eventFilter(obj, ev)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.setBrush(QColor(PANEL))
        p.setPen(QPen(QColor(FOCUS) if self._focus else QColor(INPUT_BORDER), 2.0 if self._focus else 1.4))
        p.drawRoundedRect(r, r.height() / 2, r.height() / 2)


class Header(QWidget):
    def __init__(self, title, show_search=False, search_placeholder="Search your projects...", subtitle="", parent=None):
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(32, 22, 32, 14)
        lay.setSpacing(12)
        col = QVBoxLayout()
        col.setSpacing(2)
        self.title = make_label(title, 26, 700)
        col.addWidget(self.title)
        self.subtitle = make_label(subtitle, 13, 400, MUTED)
        self.subtitle.setVisible(bool(subtitle))
        col.addWidget(self.subtitle)
        lay.addLayout(col)
        lay.addStretch(1)
        self.search = None
        if show_search:
            self.search = SearchBar(search_placeholder)
            self.search.setMaximumWidth(380)
            lay.addWidget(self.search, 1)
        self.help = IconButton("help", "Help and gesture guide (F1)")
        self.help.clicked.connect(self._help)
        lay.addWidget(self.help)
        lay.addWidget(Avatar("G", 40))

    def _help(self):
        from ui.help_dialog import HelpDialog
        HelpDialog(self.window()).exec()


class ScrollPage(QWidget):
    """Header + scrollable body. Subclasses add content to self.body."""
    navigate = Signal(str)

    def __init__(self, title, show_search=False, parent=None, subtitle="", search_placeholder="Search your projects..."):
        super().__init__(parent)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self.header = Header(title, show_search, search_placeholder, subtitle)
        outer.addWidget(self.header)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.viewport().setAutoFillBackground(False)
        inner = QWidget()
        inner.setObjectName("Inner")
        self.body = QVBoxLayout(inner)
        self.body.setContentsMargins(32, 8, 32, 32)
        self.body.setSpacing(28)
        self.scroll.setWidget(inner)
        outer.addWidget(self.scroll, 1)


class FlowGrid(QWidget):
    """Lays widgets in as many equal columns as fit; reflows when resized."""
    def __init__(self, min_item=260, spacing=18, parent=None):
        super().__init__(parent)
        self._min, self._sp, self._items, self._cols = min_item, spacing, [], 0
        self._grid = QGridLayout(self)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setSpacing(spacing)
        self.setMinimumWidth(0)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)   # never push the page wider than the window

    def set_widgets(self, widgets):
        for w in self._items:
            self._grid.removeWidget(w)
            w.hide()
            w.deleteLater()
        self._items, self._cols = list(widgets), 0
        self._reflow()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._reflow()

    def _reflow(self):
        if not self._items:
            return
        cols = min(len(self._items), max(1, (self.width() + self._sp) // (self._min + self._sp)))
        if cols == self._cols:
            return
        self._cols = cols
        for w in self._items:
            self._grid.removeWidget(w)
        for i, w in enumerate(self._items):
            self._grid.addWidget(w, i // cols, i % cols)
            w.show()
        for c in range(12):
            self._grid.setColumnStretch(c, 1 if c < cols else 0)


class ActionCard(Card):
    def __init__(self, icon, title, desc, scene, parent=None):
        super().__init__(clickable=True, radius=18, parent=parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 12, 12, 14)
        lay.setSpacing(12)
        img = RoundedImage(scene_factory(scene), 12)
        img.setFixedHeight(84)
        lay.addWidget(img)
        row = QHBoxLayout()
        row.setContentsMargins(6, 0, 6, 0)
        row.setSpacing(12)
        row.addWidget(IconBadge(icon, 42), 0, Qt.AlignTop)
        col = QVBoxLayout()
        col.setSpacing(2)
        col.addWidget(make_label(title, 15, 600))
        col.addWidget(make_label(desc, 12, 400, MUTED, True))
        row.addLayout(col, 1)
        row.addWidget(make_label("→", 18, 400, ELECTRIC), 0, Qt.AlignVCenter)
        lay.addLayout(row)


class ProjectCard(Card):
    open_requested = Signal(object)
    delete_requested = Signal(object)

    def __init__(self, project, parent=None):
        super().__init__(clickable=True, radius=16, parent=parent)
        self.project = project
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 10, 10, 12)
        lay.setSpacing(6)
        factory = file_factory(project.thumbnail) if project.thumbnail else scene_factory(kind_for_room(project.room_type))
        img = RoundedImage(factory, 12)
        img.setFixedHeight(130)
        lay.addWidget(img)
        name = make_label(project.name, 15, 600)
        name.setContentsMargins(4, 6, 4, 0)
        lay.addWidget(name)
        meta = make_label(f"{project.room_type}  ·  {format_modified(project.modified)}", 12, 400, MUTED)
        meta.setContentsMargins(4, 0, 4, 4)
        lay.addWidget(meta)
        row = QHBoxLayout()
        row.setSpacing(8)
        btn = GradientButton("Open project", primary=False, height=40)
        btn.clicked.connect(lambda: self.open_requested.emit(self.project))
        row.addWidget(btn, 1)
        rm = GradientButton("Delete", primary=False, height=40, danger=True)
        rm.setToolTip("Delete this project (you will be asked to confirm)")
        rm.setAccessibleName(f"Delete {project.name}")
        rm.clicked.connect(lambda: self.delete_requested.emit(self.project))
        row.addWidget(rm)
        lay.addLayout(row)
        self.clicked.connect(lambda: self.open_requested.emit(self.project))


class EmptyState(Card):
    create_clicked = Signal()

    def __init__(self, parent=None):
        super().__init__(radius=20, hover_glow=False, parent=parent)
        self.setMinimumHeight(220)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 24, 24, 24)
        lay.setSpacing(10)
        lay.setAlignment(Qt.AlignCenter)
        self.badge = IconBadge("folder", 48)
        self.title = make_label("", 18, 700)
        self.title.setAlignment(Qt.AlignCenter)
        self.text = make_label("", 13, 400, MUTED, True)
        self.text.setAlignment(Qt.AlignCenter)
        self.text.setFixedWidth(420)
        self.text.setMinimumHeight(60)
        self.button = GradientButton("+ Create Your First Project")
        self.button.clicked.connect(self.create_clicked)
        lay.addWidget(self.badge, 0, Qt.AlignHCenter)
        lay.addWidget(self.title, 0, Qt.AlignHCenter)
        lay.addWidget(self.text, 0, Qt.AlignHCenter)
        lay.addSpacing(6)
        lay.addWidget(self.button, 0, Qt.AlignHCenter)

    def set_default_mode(self):
        self.title.setText("No projects yet")
        self.text.setText("Your saved interior designs will appear here. "
                          "Start with a room and furnish it using hand gestures.")
        self.button.show()

    def set_search_mode(self, query):
        self.title.setText("No matching projects")
        self.text.setText(f"Nothing matches \u201c{query.strip()}\u201d. Try a different name or room type.")
        self.button.hide()


class ProjectsView(QWidget):
    """Project grid, or the empty state when there is nothing to show."""
    open_requested = Signal(object)
    delete_requested = Signal(object)
    create_clicked = Signal()

    def __init__(self, min_card=260, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.grid = FlowGrid(min_card)
        self.empty = EmptyState()
        self.empty.create_clicked.connect(self.create_clicked)
        lay.addWidget(self.grid)
        lay.addWidget(self.empty)

    def show_projects(self, projects, query=""):
        if projects:
            cards = []
            for pr in projects:
                c = ProjectCard(pr)
                c.open_requested.connect(self.open_requested)
                c.delete_requested.connect(self.delete_requested)
                cards.append(c)
            self.grid.set_widgets(cards)
            self.grid.show()
            self.empty.hide()
        else:
            self.grid.set_widgets([])
            self.grid.hide()
            if query.strip():
                self.empty.set_search_mode(query)
            else:
                self.empty.set_default_mode()
            self.empty.show()


class GestureTile(QFrame):
    def __init__(self, icon, title, desc, parent=None):
        super().__init__(parent)
        self.setObjectName("Tile")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 14, 14, 14)
        lay.setSpacing(12)
        lay.addWidget(IconBadge(icon, 44), 0, Qt.AlignVCenter)
        col = QVBoxLayout()
        col.setSpacing(2)
        col.addWidget(make_label(title, 13, 600))
        col.addWidget(make_label(desc, 12, 400, MUTED, True))
        lay.addLayout(col, 1)


class PlaceholderPage(ScrollPage):
    """Clearly-labelled page for features that are not built yet."""
    def __init__(self, title, description, icon, action=None, parent=None):
        super().__init__(title, parent=parent)
        card = Card(radius=22, hover_glow=False)
        card.setMinimumHeight(440)
        lay = QVBoxLayout(card)
        lay.setContentsMargins(40, 40, 40, 40)
        lay.setSpacing(12)
        lay.setAlignment(Qt.AlignCenter)
        chip = QLabel("NOT IMPLEMENTED YET")
        chip.setObjectName("Chip")
        desc = make_label(description, 13, 400, MUTED, True)
        desc.setAlignment(Qt.AlignCenter)
        desc.setMaximumWidth(460)
        t = make_label(title, 20, 700)
        t.setAlignment(Qt.AlignCenter)
        lay.addWidget(IconBadge(icon, 68), 0, Qt.AlignHCenter)
        lay.addWidget(chip, 0, Qt.AlignHCenter)
        lay.addWidget(t, 0, Qt.AlignHCenter)
        lay.addWidget(desc, 0, Qt.AlignHCenter)
        if action:
            text, route = action
            btn = GradientButton(text, primary=False)
            btn.clicked.connect(lambda: self.navigate.emit(route))
            lay.addSpacing(8)
            lay.addWidget(btn, 0, Qt.AlignHCenter)
        self.body.addWidget(card)
        self.body.addStretch(1)


def confirm_delete(parent, project) -> bool:
    """Ask before deleting. The safe choice (Keep) is the default button."""
    from PySide6.QtWidgets import QMessageBox
    box = QMessageBox(parent)
    box.setIcon(QMessageBox.Warning)
    box.setWindowTitle("Delete project?")
    box.setText(f"Delete \u201c{project.name}\u201d?")
    box.setInformativeText("This removes the saved design from this computer and cannot be undone.")
    delete = box.addButton("Delete project", QMessageBox.DestructiveRole)
    keep = box.addButton("Keep it", QMessageBox.RejectRole)
    box.setDefaultButton(keep)
    box.setEscapeButton(keep)
    box.exec()
    return box.clickedButton() is delete
