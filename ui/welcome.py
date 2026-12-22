"""Welcome page: the first thing a new user sees (can be switched off in Settings > Workspace).

A quiet evening lounge fills the window. A tracked hand - the same 21 points MediaPipe finds in the webcam picture -
pinches the chair, sets it down on the ring and later lifts it again, so people SEE the interaction before they use it.

How it is made: the room and the chair are pre-rendered pictures (assets/welcome: room.jpg and 36 chair frames), the
hand is drawn live on top, so it stays sharp at every window size. All positions are fractions of the room picture.

HCI reasons: one clear action (Hick's law), a demonstration instead of instructions (recognition over recall), and
with 'Reduce motion' on the scene stands still."""
from __future__ import annotations

import json
import math
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from core.app_info import APP_NAME
from core.settings import settings
from ui.components import GradientButton, make_label
from ui.theme import ASSETS, BG, TEXT, font

FOLDER = ASSETS / "welcome"
ROOM_W, ROOM_H = 1920, 1080                         # size of room.jpg
CHAIR_BOX = QRectF(1200, 430, 400, 420)             # the part of the room the chair frames cover
ANCHOR_X = 0.6                                      # when the window is narrower than the picture, crop more on the left

# The 21 hand landmarks in a pinch; (0, 0) is the point between thumb and index fingertip. Unit: hand sizes.
HAND = [(1.2, 1.3), (.8, 1.12), (.44, .86), (.16, .5), (0, .07),                 # wrist, thumb
        (.9, .48), (.66, .06), (.36, -.1), (.06, -.03),                          # index finger
        (1.1, .38), (1.0, -.1), (.8, -.36), (.58, -.5),                          # middle finger
        (1.28, .38), (1.26, -.12), (1.1, -.44), (.9, -.62),                      # ring finger
        (1.44, .46), (1.52, .08), (1.44, -.18), (1.3, -.36)]                     # little finger
BONES = [(0, 1), (1, 2), (2, 3), (3, 4), (0, 5), (5, 6), (6, 7), (7, 8), (5, 9), (9, 10), (10, 11), (11, 12),
         (9, 13), (13, 14), (14, 15), (15, 16), (13, 17), (17, 18), (18, 19), (19, 20), (0, 17)]
HAND_ANGLE = math.radians(-40)
HAND_SIZE = 185                                     # pixels of room.jpg per hand unit

# One round of the demo: (seconds, what happens)
LOWER, OPEN, REST, CLOSE, LIFT, HOLD = 3.2, 0.7, 2.0, 0.9, 3.2, 2.4
PERIOD = LOWER + OPEN + REST + CLOSE + LIFT + HOLD


def _smooth(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def demo_state(t):
    """(chair: 0 = lifted .. 1 = on the floor, hand: 0 = pinching .. 1 = open and away) at t seconds."""
    t %= PERIOD
    for length, chair, hand in ((HOLD, (0, 0), (0, 0)), (LOWER, (0, 1), (0, 0)), (OPEN, (1, 1), (0, 1)),
                                (REST, (1, 1), (1, 1)), (CLOSE, (1, 1), (1, 0)), (LIFT, (1, 0), (0, 0))):
        if t < length:
            k = t / length
            return chair[0] + (chair[1] - chair[0]) * k, hand[0] + (hand[1] - hand[0]) * _smooth(k)
        t -= length
    return 0.0, 0.0


class WelcomePage(QWidget):
    navigate = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_OpaquePaintEvent)
        self._room, self._frames, self._path = None, [], [[0.775, 0.435]]
        self._scaled, self._key = None, None
        self._t0 = time.monotonic()
        self._timer = QTimer(self)
        self._timer.setInterval(25)
        self._timer.timeout.connect(self._tick)

        root = QVBoxLayout(self)
        root.setContentsMargins(64, 44, 64, 52)
        self._brand_font = font(20, 600)
        self._brand_font.setLetterSpacing(QFont.AbsoluteSpacing, 7)
        root.addStretch(1)

        row = QHBoxLayout()
        row.setSpacing(32)
        self.headline = make_label("Design your room with your hands.", 34, 500, TEXT, True)
        row.addWidget(self.headline, 1, Qt.AlignVCenter)
        self.start = GradientButton("Get started", height=54)
        self.start.setMinimumWidth(190)
        self.start.clicked.connect(lambda: self.navigate.emit("dashboard"))
        row.addWidget(self.start, 0, Qt.AlignVCenter)
        root.addLayout(row)

    # ---- pictures -----------------------------------------------------------------
    def _load(self):
        """Read the pictures the first time the page is shown."""
        if self._room is not None:
            return
        self._room = QPixmap(str(FOLDER / "room.jpg"))
        self._frames = [QPixmap(str(p)) for p in sorted(FOLDER.glob("chair_*.jpg"))]
        try:
            self._path = json.loads((FOLDER / "path.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass

    def _place(self):
        """Rectangle the room picture covers: it always fills the window, cropping what does not fit."""
        k = max(self.width() / ROOM_W, self.height() / ROOM_H)
        w, h = ROOM_W * k, ROOM_H * k
        return QRectF((self.width() - w) * ANCHOR_X, (self.height() - h) * 0.5, w, h), k

    def _background(self, place):
        dpr = self.devicePixelRatioF()
        key = (self.width(), self.height(), dpr)
        if key != self._key:
            pm = QPixmap(round(self.width() * dpr), round(self.height() * dpr))
            pm.setDevicePixelRatio(dpr)
            pm.fill(QColor(BG))
            p = QPainter(pm)
            p.setRenderHint(QPainter.SmoothPixmapTransform)
            if not self._room.isNull():
                p.drawPixmap(place, self._room, QRectF(self._room.rect()))
            p.end()
            self._scaled, self._key = pm, key
        return self._scaled

    # ---- animation ------------------------------------------------------------------
    def _state(self):
        return (0.0, 0.0) if settings.reduce_motion else demo_state(time.monotonic() - self._t0)

    def _demo_rect(self):
        """The part of the window that moves (chair and hand); the rest is not redrawn."""
        place, k = self._place()
        return QRectF(place.x() + 1190 * k, place.y() + 190 * k, 740 * k, 670 * k).toAlignedRect()

    def _tick(self):
        self.update(self._demo_rect())

    def _draw_chair(self, p, place, k, chair):
        if not self._frames:
            return
        box = QRectF(place.x() + CHAIR_BOX.x() * k, place.y() + CHAIR_BOX.y() * k, CHAIR_BOX.width() * k,
                     CHAIR_BOX.height() * k)
        pos = chair * (len(self._frames) - 1)
        i = int(pos)
        p.drawPixmap(box, self._frames[i], QRectF(self._frames[i].rect()))
        if pos > i:                                  # blend towards the next frame, so the movement has no steps
            p.setOpacity(pos - i)
            p.drawPixmap(box, self._frames[i + 1], QRectF(self._frames[i + 1].rect()))
            p.setOpacity(1.0)

    def _draw_hand(self, p, place, k, chair, openness):
        pos = chair * (len(self._path) - 1)
        i = min(int(pos), len(self._path) - 1)
        a, b = self._path[i], self._path[min(i + 1, len(self._path) - 1)]
        u = pos - i
        tip = QPointF(place.x() + (a[0] + (b[0] - a[0]) * u) * place.width(),
                      place.y() + (a[1] + (b[1] - a[1]) * u) * place.height())
        size = HAND_SIZE * k
        tip += QPointF(0.16, -0.34) * (openness * size)                        # an open hand moves up and away
        ca, sa = math.cos(HAND_ANGLE), math.sin(HAND_ANGLE)
        pts = []
        for n, (x, y) in enumerate(HAND):
            spread = {2: .25, 3: .6, 4: 1.0}.get(n, 0), {6: .2, 7: .6, 8: 1.0}.get(n, 0)
            x += openness * (-0.12 * spread[0] - 0.02 * spread[1])
            y += openness * (0.10 * spread[0] - 0.34 * spread[1])
            pts.append(tip + QPointF(x * ca - y * sa, x * sa + y * ca) * size)
        color = QColor(TEXT)
        p.setPen(QPen(color, max(1.4, 3.0 * k), Qt.SolidLine, Qt.RoundCap))
        for m, n in BONES:
            p.drawLine(pts[m], pts[n])
        p.setPen(Qt.NoPen)
        p.setBrush(color)
        for n, q in enumerate(pts):
            r = (6.6 if n in (4, 8) else 4.6) * k
            p.drawEllipse(q, max(r, 2.2), max(r, 2.2))

    def paintEvent(self, e):
        self._load()
        place, k = self._place()
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        p.drawPixmap(0, 0, self._background(place))
        chair, openness = self._state()
        self._draw_chair(p, place, k, chair)
        self._draw_hand(p, place, k, chair, openness)
        h = self.height()                             # the floor gets darker towards the headline and button
        shade = QLinearGradient(0, h * 0.70, 0, h)
        dark = QColor(BG)
        dark.setAlpha(0); shade.setColorAt(0, dark)
        dark.setAlpha(225); shade.setColorAt(1, dark)
        p.fillRect(QRectF(0, h * 0.70, self.width(), h * 0.30 + 1), shade)
        p.setFont(self._brand_font)
        p.setPen(QColor(TEXT))
        p.drawText(QPointF(66, 44 + p.fontMetrics().ascent()), APP_NAME)

    # ---- behaviour -----------------------------------------------------------------------
    def showEvent(self, e):
        super().showEvent(e)
        self._t0 = time.monotonic()
        self.start.setFocus()
        if not settings.reduce_motion:
            self._timer.start()

    def hideEvent(self, e):
        self._timer.stop()
        super().hideEvent(e)

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter):
            self.navigate.emit("dashboard")
            return
        super().keyPressEvent(e)
