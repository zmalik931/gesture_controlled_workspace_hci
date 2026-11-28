"""Welcome page: the first thing a new user sees (shown at start-up unless switched off).

HCI reasons for each part:
  * one clear primary action ("Get started") - Hick's law, no choices to wade through;
  * an animated demo of the interaction (open hand -> pinch -> move -> release) so people SEE the gesture model
    before they have to use it (recognition over recall);
  * three short facts that remove the usual fears: needs no special hardware, camera stays private,
    mouse and keyboard always work (trust, user control, accessibility);
  * respects 'Reduce motion' and can be skipped for good."""
from __future__ import annotations

import math
import time

from PySide6.QtCore import QPointF, QPropertyAnimation, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (QCheckBox, QFrame, QGraphicsOpacityEffect, QHBoxLayout, QLabel, QScrollArea,
                               QVBoxLayout, QWidget)

from core.app_info import APP_NAME, APP_VERSION
from core.settings import settings
from ui.art import scene_factory
from ui.components import GradientButton, IconBadge, RoundedImage, make_label
from ui.navigation import LogoMark
from ui.theme import ELECTRIC, FOCUS, MUTED, TEXT, VIOLET

STEPS = [
    ("1", "Show your hand", "Hold it up to the webcam."),
    ("2", "Pinch to grab", "Thumb and index finger together."),
    ("3", "Move and release", "Drag, then open your hand."),
]

FACTS = [
    ("Private.", "Video stays on this computer and is never saved."),
    ("Any webcam.", "No special hardware needed."),
    ("Mouse and keyboard always work.", "A camera is optional."),
]

CHECK_STYLE = """
QCheckBox{color:#E2E8F0;spacing:10px;font-size:13px;}
QCheckBox::indicator{width:20px;height:20px;border-radius:6px;border:1px solid #5B6B99;background:#0E1428;}
QCheckBox::indicator:checked{background:#2563EB;border-color:#2563EB;}
QCheckBox:focus{color:#FACC15;}
"""


def _smooth(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


class HeroDemo(RoundedImage):
    """Room picture with an animated hand cursor that picks up the sofa and moves it."""
    PERIOD = 9.0
    PHASES = (("Open hand", 0.0, 2.2), ("Pinch", 2.2, 3.4), ("Move", 3.4, 6.4), ("Release", 6.4, 7.6), ("", 7.6, 9.0))

    def __init__(self, parent=None):
        super().__init__(scene_factory("living", "hero_living_room.png"), 22, parent)
        self.setMinimumSize(360, 300)
        self._t0 = time.monotonic()
        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self.update)

    def showEvent(self, e):
        self._t0 = time.monotonic()
        if not settings.reduce_motion:
            self._timer.start()
        super().showEvent(e)

    def hideEvent(self, e):
        self._timer.stop()
        super().hideEvent(e)

    # normalised positions inside the picture
    A, B = QPointF(0.33, 0.70), QPointF(0.66, 0.62)

    def _state(self):
        t = 4.8 if settings.reduce_motion else (time.monotonic() - self._t0) % self.PERIOD
        if t < 2.2:                                    # hand enters and hovers over the sofa
            k = _smooth(t / 1.6)
            pos = QPointF(self.A.x() - 0.18 * (1 - k), self.A.y() + 0.16 * (1 - k))
            return pos, 1.0, False, 0, QPointF(0, 0)
        if t < 3.4:                                    # pinch closes
            return self.A, 1.0 - 0.55 * _smooth((t - 2.2) / 0.5), t > 2.7, 1, QPointF(0, 0)
        if t < 6.4:                                    # moving while pinched
            k = _smooth((t - 3.4) / 2.6)
            pos = QPointF(self.A.x() + (self.B.x() - self.A.x()) * k, self.A.y() + (self.B.y() - self.A.y()) * k)
            return pos, 0.45, True, 2, QPointF(pos.x() - self.A.x(), pos.y() - self.A.y())
        if t < 7.6:                                    # release
            return self.B, 0.45 + 0.55 * _smooth((t - 6.4) / 0.6), False, 3, QPointF(self.B.x() - self.A.x(),
                                                                                       self.B.y() - self.A.y())
        k = _smooth((t - 7.6) / 1.4)
        return QPointF(self.B.x() + 0.1 * k, self.B.y() + 0.2 * k), 1.0, False, 4, QPointF(self.B.x() - self.A.x(),
                                                                                            self.B.y() - self.A.y())

    def paintEvent(self, e):
        super().paintEvent(e)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        pos, openness, grabbing, phase, offset = self._state()
        # the piece being moved: a soft violet outline around where the sofa sits
        box = QRectF(0, 0, w * 0.34, h * 0.26)
        box.moveCenter(QPointF((self.A.x() + offset.x()) * w, (self.A.y() + offset.y()) * h - h * 0.04))
        if phase in (1, 2, 3):
            p.setBrush(QColor(124, 58, 237, 60 if phase != 3 else 25))
            p.setPen(QPen(QColor("#C4B5FD"), 2.4))
            p.drawRoundedRect(box, 14, 14)
        # hand cursor
        c = QPointF(pos.x() * w, pos.y() * h)
        r = 8 + 20 * openness
        p.setBrush(QColor(255, 255, 255, 40))
        p.setPen(QPen(QColor("white"), 2.6))
        p.drawEllipse(c, r, r)
        p.setBrush(QColor(VIOLET) if grabbing else QColor("white"))
        p.setPen(Qt.NoPen)
        p.drawEllipse(c, 6, 6)
        # step caption
        labels = ["Open hand", "Pinch", "Move", "Release"]
        x = 14.0
        f = QFont(self.font()); f.setPixelSize(13); f.setWeight(QFont.Weight.DemiBold)
        p.setFont(f)
        total = sum(p.fontMetrics().horizontalAdvance(f"{i + 1}  {t}") + 26 + 8 for i, t in enumerate(labels))
        if total > w - 28:                                  # narrow window: shorter pills
            f.setPixelSize(12); p.setFont(f)
            labels = ["Open", "Pinch", "Move", "Release"]
        y = h - 50
        for i, text in enumerate(labels):
            active = (min(phase, 3) == i)
            tw = p.fontMetrics().horizontalAdvance(f"{i + 1}  {text}") + 26
            pill = QRectF(x, y, tw, 34)
            p.setBrush(QColor(37, 99, 235, 235) if active else QColor(8, 12, 28, 190))
            p.setPen(QPen(QColor("white") if active else QColor("#5B6B99"), 1.4))
            p.drawRoundedRect(pill, 17, 17)
            p.setPen(QColor("white") if active else QColor("#CBD5E1"))
            p.drawText(pill, Qt.AlignCenter, f"{i + 1}  {text}")
            x += tw + 8


class WelcomePage(QWidget):
    navigate = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet(CHECK_STYLE)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()                       # scrolls instead of clipping when the window is short
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.viewport().setAutoFillBackground(False)
        inner = QWidget()
        inner.setObjectName("Inner")
        scroll.setWidget(inner)
        outer.addWidget(scroll)
        root = QHBoxLayout(inner)
        root.setContentsMargins(64, 36, 56, 36)
        root.setSpacing(48)

        left = QVBoxLayout()
        left.setSpacing(0)
        left.addStretch(1)

        brand = QHBoxLayout()
        brand.setSpacing(12)
        brand.addWidget(LogoMark(44))
        name = make_label(APP_NAME, 20, 800)
        font = name.font(); font.setLetterSpacing(QFont.AbsoluteSpacing, 3); name.setFont(font)
        brand.addWidget(name)
        brand.addStretch(1)
        self.brand = self._wrap(brand)
        left.addWidget(self.brand)
        left.addSpacing(22)

        self.headline = make_label("Design your room<br><span style='color:#8FB4FF;'>with your hands.</span>",
                                   40, 800, wrap=True, rich=True)
        left.addWidget(self.headline)
        left.addSpacing(14)
        self.lead = make_label("Pick up furniture with a pinch, carry it across the room and set it down. "
                               "GESTURA turns your webcam into a 3D design tool - and your mouse and keyboard "
                               "still work whenever you want them.", 15, 400, MUTED, True)
        self.lead.setMaximumWidth(520)
        left.addWidget(self.lead)
        left.addSpacing(18)

        steps = QHBoxLayout()
        steps.setSpacing(12)
        for num, title, text in STEPS:
            steps.addWidget(self._step(num, title, text), 1)
        self.steps = self._wrap(steps)
        left.addWidget(self.steps)
        left.addSpacing(20)

        row = QHBoxLayout()
        row.setSpacing(12)
        self.start = GradientButton("Get started", height=52)
        self.start.setMinimumWidth(170)
        self.start.clicked.connect(lambda: self._go("dashboard"))
        self.camera = GradientButton("Set up my camera (20 s)", primary=False, height=52)
        self.camera.clicked.connect(lambda: self._go("tutorial"))
        row.addWidget(self.start)
        row.addWidget(self.camera)
        row.addStretch(1)
        self.actions = self._wrap(row)
        left.addWidget(self.actions)
        left.addSpacing(14)

        self.skip = QCheckBox("Don't show this screen when the app starts")
        self.skip.setChecked(not settings.show_welcome)
        left.addWidget(self.skip)
        left.addSpacing(16)

        facts = QVBoxLayout()
        facts.setSpacing(8)
        for title, text in FACTS:
            line = QLabel(f"<span style='color:#8FB4FF;font-weight:700;'>{title}</span> "
                          f"<span style='color:#A8B5C9;'>{text}</span>")
            line.setTextFormat(Qt.RichText)
            line.setWordWrap(True)
            line.setStyleSheet("font-size:13px;background:transparent;")
            facts.addWidget(line)
        self.facts = self._wrap(facts)
        left.addWidget(self.facts)
        left.addSpacing(14)
        left.addWidget(make_label(f"Version {APP_VERSION}  ·  Press Enter to get started, Tab to move between buttons",
                                  12, 400, MUTED))

        left.addStretch(1)
        left_box = QWidget()
        left_box.setLayout(left)
        left_box.setMaximumWidth(600)
        root.addWidget(left_box, 5)

        right = QVBoxLayout()
        right.addStretch(1)
        self.hero = HeroDemo()
        right.addWidget(self.hero, 8)
        right.addWidget(make_label("The same four steps work in every design: open hand to point, pinch to grab, "
                                   "move, release to drop.", 13, 400, MUTED, True))
        right.addStretch(1)
        root.addLayout(right, 6)

        self._parts = [self.brand, self.headline, self.lead, self.steps, self.actions, self.facts]
        self._anims = []

    # ---- helpers --------------------------------------------------------------
    @staticmethod
    def _wrap(layout):
        box = QWidget()
        layout.setContentsMargins(0, 0, 0, 0)
        box.setLayout(layout)
        return box

    @staticmethod
    def _step(num, title, text):
        card = QWidget()
        card.setObjectName("WelcomeStep")
        card.setMinimumHeight(122)
        card.setStyleSheet("QWidget#WelcomeStep{background:rgba(255,255,255,12);border:1px solid #4A5A8C;"
                           "border-radius:14px;}")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(14, 12, 14, 14)
        lay.setSpacing(3)
        head = QHBoxLayout()
        badge = QLabel(num)
        badge.setFixedSize(26, 26)
        badge.setAlignment(Qt.AlignCenter)
        badge.setStyleSheet("background:#2563EB;color:white;border-radius:13px;font-weight:700;font-size:13px;")
        head.addWidget(badge)
        head.addStretch(1)
        lay.addLayout(head)
        lay.addWidget(make_label(title, 14, 700))
        lay.addWidget(make_label(text, 12, 400, MUTED, True))
        return card

    def _go(self, route):
        settings.set("show_welcome", not self.skip.isChecked())
        self.navigate.emit(route)

    # ---- entrance animation -----------------------------------------------------------
    def showEvent(self, e):
        super().showEvent(e)
        self.skip.setChecked(not settings.show_welcome)
        self.start.setFocus()
        self._anims.clear()
        for w in self._parts:
            w.setGraphicsEffect(None)
        if settings.reduce_motion:
            return
        for i, w in enumerate(self._parts):
            effect = QGraphicsOpacityEffect(w)
            effect.setOpacity(0.0)
            w.setGraphicsEffect(effect)
            anim = QPropertyAnimation(effect, b"opacity", self)
            anim.setDuration(420)
            anim.setStartValue(0.0)
            anim.setEndValue(1.0)
            anim.finished.connect(lambda w=w: w.setGraphicsEffect(None))
            self._anims.append(anim)
            QTimer.singleShot(90 * i, anim.start)

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter) and not self.camera.hasFocus():
            self._go("dashboard")
            return
        super().keyPressEvent(e)
