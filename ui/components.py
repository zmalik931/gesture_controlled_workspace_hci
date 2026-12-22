"""Reusable UI building blocks (cards, buttons, search bar, header, grids...)."""
from __future__ import annotations

import math
from datetime import datetime

from PySide6.QtCore import QEasingCurve, QEvent, QPropertyAnimation, QRectF, QPointF, QSize, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (QFrame, QGraphicsDropShadowEffect, QGridLayout, QHBoxLayout,
                               QLabel, QLineEdit, QPushButton, QScrollArea,
                               QSizePolicy, QVBoxLayout, QWidget)

from core.settings import settings
from ui.art import file_factory, kind_for_room, scene_factory
from ui.icons import draw_icon
from ui.theme import (ACCENT, BG, BG_2, BORDER, FAINT, FOCUS, INPUT_BORDER, LAVENDER, MAGENTA, MUTED, PANEL, PANEL_2, TEXT,
                      UI_SCALE, VIOLET, font)

MIN_TEXT = 14      # smallest text size used anywhere (px)
TEXT_GROW = 1.12   # every label size in the app is multiplied by this
MIN_TARGET = 46    # smallest button height (px)
GROW = 4           # a hovered button grows by this many pixels on every side


def display_font(px, weight=700):
    """Syne (bundled in assets/fonts): the characterful font for the sidebar and the buttons."""
    f = font(px, weight)
    f.setFamilies(["Syne", "Montserrat", "Segoe UI"])
    if hasattr(f, "setFeature"):                      # full-height digits (Qt 6.7 and newer)
        f.setFeature(QFont.Tag("lnum"), 1)
    return f


def make_label(text, size=13, weight=400, color=TEXT, wrap=False, rich=False):
    lbl = QLabel(text)
    if rich:
        lbl.setTextFormat(Qt.RichText)
    lbl.setWordWrap(wrap)
    size = round(max(size * TEXT_GROW, MIN_TEXT) * UI_SCALE)
    lbl.setStyleSheet(f"color:{color};font-size:{size}px;font-weight:{weight};background:transparent;")
    return lbl


def format_modified(dt: datetime) -> str:
    today, d = datetime.now().date(), dt.date()
    if d == today:
        return f"Today, {dt:%H:%M}"
    if (today - d).days == 1:
        return f"Yesterday, {dt:%H:%M}"
    return f"{dt:%d %b %Y}"


class HoverGrow:
    """Mixin for painted controls: self.grow animates 0 -> 1 while the mouse is over the control, and the paint code
    uses it to enlarge the control. Room for the bigger size is reserved (GROW), so neighbours never move.
    With 'Reduce motion' on, the control changes colour only."""
    grow = 0.0

    def _grow_to(self, target):
        if settings.reduce_motion:
            self.grow = 0.0
            self.update()
            return
        anim = getattr(self, "_grow_anim", None)
        if anim is None:
            anim = self._grow_anim = QVariantAnimation(self)
            anim.setDuration(140)
            anim.setEasingCurve(QEasingCurve.OutCubic)
            anim.valueChanged.connect(self._set_grow)
        anim.stop()
        anim.setStartValue(float(self.grow))
        anim.setEndValue(float(target))
        anim.start()

    def _set_grow(self, value):
        self.grow = float(value)
        self.update()

    def grown(self, rect, inset=GROW):
        """The rectangle to paint: inset at rest, the full widget when hovered."""
        k = inset * (1 - self.grow) + 1
        return QRectF(rect).adjusted(k, k, -k, -k)

    def enterEvent(self, e):
        if self.isEnabled():
            self._grow_to(1.0)
        super().enterEvent(e)

    def leaveEvent(self, e):
        self._grow_to(0.0)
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
    """Window background: near-black purple with soft flowing ribbons. The ribbons are bright on the welcome screen and
    faint behind the other pages, so they never compete with the content. Drawn once per window size."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.strength, self._cache, self._key = 1.0, None, None

    def set_strength(self, value):
        self.strength = value
        self.update()

    @staticmethod
    def _ribbon(p, w, h, base, amp, phase, freq, depth, alpha):
        """A folded sheet: many thin lines sliding from one wave to another."""
        n, steps = 64, 72
        p.setBrush(Qt.NoBrush)
        for i in range(n):
            t = i / (n - 1)
            path = QPainterPath()
            for s in range(steps + 1):
                u = s / steps
                y = (base + amp * math.sin(u * freq + phase + t * 1.1) * (1 - 0.35 * t)
                     + depth * t * (0.55 + 0.45 * math.sin(u * 2.3 + phase * 0.7)))
                pt = QPointF(u * w, y * h)
                path.lineTo(pt) if s else path.moveTo(pt)
            g = QLinearGradient(0, 0, w, 0)
            a = alpha * (1 - t) ** 1.4
            for pos, col, k in ((0.0, MAGENTA, 0.35), (0.35, MAGENTA, 1.0), (0.7, VIOLET, 0.9), (1.0, VIOLET, 0.3)):
                c = QColor(col); c.setAlphaF(min(1.0, a * k)); g.setColorAt(pos, c)
            p.setPen(QPen(g, max(1.0, h * depth / n * 1.25)))
            p.drawPath(path)

    def _render(self, w, h):
        pm = QPixmap(w, h)
        pm.fill(QColor(BG))
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        g = QLinearGradient(0, 0, w, h)
        g.setColorAt(0, QColor(BG_2)); g.setColorAt(0.55, QColor(BG)); g.setColorAt(1, QColor(BG_2))
        p.fillRect(0, 0, w, h, g)
        k = self.strength
        self._ribbon(p, w, h, 0.66, 0.10, 0.4, 5.2, 0.30, 0.30 * k)
        self._ribbon(p, w, h, 0.78, 0.08, 2.6, 4.4, 0.24, 0.36 * k)
        p.end()
        return pm

    def paintEvent(self, e):
        key = (self.width(), self.height(), self.strength)
        if key != self._key:
            self._cache, self._key = self._render(max(2, self.width()), max(2, self.height())), key
        QPainter(self).drawPixmap(0, 0, self._cache)


class Card(HoverGrow, QFrame):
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
            self._shadow.setColor(QColor(199, 125, 255, 130) if hover else QColor(0, 0, 0, 110))
            self._anim.stop()
            self._anim.setStartValue(self._shadow.blurRadius())
            self._anim.setEndValue(38.0 if hover else 22.0)
            self._anim.start()
        self.update()

    def enterEvent(self, e):
        self._set_hover(True)
        if self._clickable:
            super().enterEvent(e)

    def leaveEvent(self, e):
        self._set_hover(False)
        super().leaveEvent(e)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = self.grown(self.rect()) if self._clickable else QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        g = QLinearGradient(r.topLeft(), r.bottomRight())
        g.setColorAt(0, QColor(self._fill[0])); g.setColorAt(1, QColor(self._fill[1]))
        p.setBrush(g)
        p.setPen(QPen(QColor(ACCENT if (self._hover and self._glow) else BORDER), 1.2))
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


class GradientButton(KeyActivate, HoverGrow, QPushButton):
    """The app's button. Filled gradient = main action, outlined = secondary, red outline = destructive.
    It grows a little when the mouse is over it and shrinks back when pressed."""
    def __init__(self, text, primary=True, height=46, parent=None, danger=False, icon=None):
        super().__init__(text, parent)
        self.primary = primary
        self.danger = danger            # destructive action: red outline and text
        self.icon_name = icon
        self.setFixedHeight(round(max(height + 4, MIN_TARGET) * UI_SCALE) + 2 * GROW)
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAccessibleName(text.strip("+←→ ").strip() or text)
        self._font = display_font(17, 700)

    def _content_width(self):
        return QFontMetrics(self._font).horizontalAdvance(self.text()) + (28 if self.icon_name else 0)

    def sizeHint(self):
        return QSize(self._content_width() + 48 + 2 * GROW, self.height())

    def minimumSizeHint(self):
        return QSize(round(self._content_width() * 0.85) + 20 + 2 * GROW, self.height())   # the text may shrink a little

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        hover, down, on = self.underMouse() and self.isEnabled(), self.isDown(), self.isEnabled()
        r = self.grown(self.rect())
        if down:
            r = r.adjusted(2, 2, -2, -2)
        radius = 14
        if self.primary and on:
            c1, c2 = QColor(MAGENTA), QColor(VIOLET)
            if down:
                c1, c2 = c1.darker(118), c2.darker(118)
            g = QLinearGradient(r.topLeft(), r.topRight())
            g.setColorAt(0, c1); g.setColorAt(1, c2)
            p.setPen(QPen(QColor(255, 255, 255, 150 if hover else 45), 1.2)); p.setBrush(g)
        else:
            p.setBrush(QColor(199, 125, 255, 70 if down else (48 if hover else 20)) if not self.danger
                       else QColor(239, 68, 68, 80 if down else (50 if hover else 14)))
            p.setPen(QPen(QColor("#EF4444" if self.danger else (ACCENT if hover else INPUT_BORDER)), 1.6))
        p.drawRoundedRect(r, radius, radius)
        color = QColor("#FCA5A5" if self.danger and on else (TEXT if on else FAINT))
        p.setPen(color)
        f = QFont(self._font)
        room, need = r.width() - 14, self._content_width()
        if need > room:                                   # not enough space: slightly smaller text instead of cut-off text
            f.setPixelSize(max(13, int(f.pixelSize() * room / need)))
        p.setFont(f)
        p.save()
        k = 1 + 0.05 * self.grow                          # the text grows with the button
        p.translate(r.center()); p.scale(k, k); p.translate(-r.center())
        if self.icon_name:
            gap = 10 if self.text() else 0
            w = p.fontMetrics().horizontalAdvance(self.text()) + 20 + gap
            x = r.center().x() - w / 2
            draw_icon(p, self.icon_name, QRectF(x, r.center().y() - 10, 20, 20), color, 2.0)
            p.drawText(QRectF(x + 20 + gap, r.y(), w, r.height()), Qt.AlignVCenter | Qt.AlignLeft, self.text())
        else:
            p.drawText(r, Qt.AlignCenter, self.text())
        p.restore()
        if self.hasFocus():
            draw_focus_ring(p, r, radius)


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
        g.setColorAt(0, QColor(191, 90, 220, 90)); g.setColorAt(1, QColor(182, 92, 255, 90))
        p.setBrush(g); p.setPen(QPen(QColor(199, 125, 255, 110), 1))
        p.drawRoundedRect(r, r.width() * 0.3, r.width() * 0.3)
        k = r.width() * 0.52
        draw_icon(p, self.name, QRectF(r.center().x() - k / 2, r.center().y() - k / 2, k, k), "#EBD3FF")


class IconButton(KeyActivate, HoverGrow, QPushButton):
    def __init__(self, name, tooltip="", size=46, parent=None, danger=False):
        super().__init__(parent)
        self.name, self.danger = name, danger
        size = max(size, MIN_TARGET) + 2 * GROW
        self.setFixedSize(size, size)
        self.setToolTip(tooltip)
        self.setAccessibleName(tooltip or name)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = self.grown(self.rect())
        hover = self.underMouse()
        tint = QColor(239, 68, 68) if self.danger else QColor(199, 125, 255)
        tint.setAlpha(80 if self.isDown() else (50 if hover else 18))
        p.setBrush(tint)
        p.setPen(QPen(QColor("#EF4444" if self.danger else (ACCENT if hover else INPUT_BORDER)), 1.6))
        p.drawRoundedRect(r, 14, 14)
        k = 22 + 3 * self.grow
        c = r.center()
        color = "#FCA5A5" if self.danger else (TEXT if hover else LAVENDER)
        draw_icon(p, self.name, QRectF(c.x() - k / 2, c.y() - k / 2, k, k), color, 2.0)
        if self.hasFocus():
            draw_focus_ring(p, r, 14)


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
        self.setFixedHeight(48)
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
        self.edit.setStyleSheet("QLineEdit,QLineEdit:focus,QLineEdit:hover{background:transparent;border:none;padding:0;}")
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
        lay.setContentsMargins(36, 24, 36, 12)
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
        self.body.setContentsMargins(36, 10, 36, 36)
        self.body.setSpacing(24)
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
    """Shortcut tile: icon and name. The description is the tooltip."""
    def __init__(self, icon, title, desc, scene=None, parent=None):
        super().__init__(clickable=True, radius=18, parent=parent)
        self.setToolTip(desc)
        self.setAccessibleName(title)
        self.setAccessibleDescription(desc)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 18)
        lay.setSpacing(16)
        lay.addWidget(IconBadge(icon, 48))
        lay.addWidget(make_label(title, 15, 600), 1)
        lay.addWidget(IconLabel("right", 22, ACCENT))


class ProjectCard(Card):
    open_requested = Signal(object)
    delete_requested = Signal(object)

    def __init__(self, project, parent=None):
        super().__init__(clickable=True, radius=16, parent=parent)
        self.project = project
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 16, 16, 14)
        lay.setSpacing(4)
        factory = file_factory(project.thumbnail) if project.thumbnail else scene_factory(kind_for_room(project.room_type))
        img = RoundedImage(factory, 12)
        img.setFixedHeight(150)
        lay.addWidget(img)
        name = make_label(project.name, 15, 600)
        name.setContentsMargins(4, 6, 4, 0)
        lay.addWidget(name)
        meta = make_label(f"{project.room_type}  ·  {format_modified(project.modified)}", 12, 400, MUTED)
        meta.setContentsMargins(4, 0, 4, 4)
        lay.addWidget(meta)
        row = QHBoxLayout()
        row.setSpacing(8)
        btn = GradientButton("Open project", primary=False, height=42)
        btn.clicked.connect(lambda: self.open_requested.emit(self.project))
        row.addWidget(btn, 1)
        rm = IconButton("trash", "Delete this project (you will be asked to confirm)", danger=True)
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
        self.button = GradientButton("+ Create new project")
        self.button.clicked.connect(self.create_clicked)
        lay.addWidget(self.badge, 0, Qt.AlignHCenter)
        lay.addWidget(self.title, 0, Qt.AlignHCenter)
        lay.addWidget(self.text, 0, Qt.AlignHCenter)
        lay.addSpacing(6)
        lay.addWidget(self.button, 0, Qt.AlignHCenter)

    def set_default_mode(self):
        self.title.setText("No projects yet")
        self.text.setText("Your saved designs will appear here.")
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
