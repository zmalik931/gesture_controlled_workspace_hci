"""Gesture Tutorial page: live camera, a practice square you control with your hand, and a checklist
that ticks off each of the four gestures as you perform it."""
import math
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import QApplication, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget

from core.gestures import GESTURES
from tracking.fallback import FrameWatchdog, NO_IMAGE_TEXT, friendly, is_failure
from tracking.hand_worker import HandWorker
from ui.calibration import run_calibration
from tracking.tutorial_progress import STEPS, TutorialProgress
from ui.components import Card, FlowGrid, GradientButton, IconBadge, ScrollPage, make_label
from core.settings import settings
from ui.icons import draw_icon
from ui.theme import ACCENT, BORDER, MAGENTA, MUTED, VIOLET, font

GREEN = "#34D399"
TIPS = [
    "Sit about an arm's length from the camera and keep your hand fully in view.",
    "Use even lighting and avoid strong light behind you.",
    "Move slowly and deliberately while you learn the gestures.",
    "Rest your arm between attempts - raised arms get tired quickly.",
    "Hold a closed fist for one second to pause gestures (and again to resume) - handy when you talk or scratch your nose.",
]


HANDLE_R = 24                 # size of the rotate handle on the practice square
TURN_WIDTH = 420.0            # moving the hand across the whole pad turns the square this many degrees


def _clamp(v, lo, hi):
    return max(lo, min(hi, v))


class PracticePad(QWidget):
    """A small 2D playground: one square that responds to the same gestures as the 3D workspace."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(280, 300)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.hint = "Start the camera to practise on this square."
        self.reset()

    def reset(self):
        self.center = (0.5, 0.5)
        self.angle = 0.0
        self.factor = 1.0
        self._cursor = None
        self._pinched = False
        self._grab = None
        self._resize_base = None
        self._turn = None                 # last sideways position while the rotate handle is held
        self.turned = 0.0                 # degrees turned with the handle by the last input
        self.paused, self.fist = False, 0.0
        self.update()

    def clear_cursor(self):
        self._cursor, self._pinched, self._grab, self._turn = None, False, None, None
        self.update()

    # ---- rotate handle: pinch (or press) it, then move left or right -----------------------------------
    def _handle(self):
        """Centre of the handle in pixels: above the square, or below it when there is no room."""
        w, h = self.width(), self.height() - 40
        half = min(w, h) * 0.14 * self.factor
        x, y = self.center[0] * w, self.center[1] * h - half * 1.45 - HANDLE_R - 6
        if y < HANDLE_R + 4:
            y = self.center[1] * h + half * 1.45 + HANDLE_R + 6
        return QPointF(_clamp(x, HANDLE_R + 4, w - HANDLE_R - 4), _clamp(y, HANDLE_R + 4, h - HANDLE_R))

    def _on_handle(self, m):
        c = self._handle()
        return math.hypot(m[0] * self.width() - c.x(), m[1] * (self.height() - 40) - c.y()) <= HANDLE_R + 12

    def _turn_to(self, x):
        step = (x - self._turn) * TURN_WIDTH * settings.rotate_gain * settings.rotation_sign
        self._turn, self.turned = x, step
        self.angle = (self.angle + step) % 360

    def _radius(self):
        return min(self.width(), self.height() - 40) * 0.14 * self.factor * 1.42

    def apply_gesture(self, gf):
        mapped = None
        m = settings.cursor_margin
        if gf.cursor is not None:
            mapped = (_clamp((gf.cursor[0] - m) / (1 - 2 * m), 0, 1),
                      _clamp((gf.cursor[1] - m) / (1 - 2 * m), 0, 1))
        self._cursor = mapped
        self.turned = 0.0
        if gf.mode != "pinch" or gf.paused or gf.pinch_ended:
            self._turn = None
        self.paused = gf.paused
        self.fist = gf.fist_progress
        if gf.paused or gf.fist_progress > 0:
            self._grab = None
            self.update()
            return
        self._pinched = gf.mode in ("pinch", "resize")

        if gf.pinch_ended or gf.resize_started:
            self._grab = None
        if gf.resize_started:
            self._resize_base = self.factor
        if gf.mode == "resize" and self._resize_base and gf.scale_ratio:
            self.factor = _clamp(self._resize_base * gf.scale_ratio, 0.5, 2.5)
        if gf.resize_ended:
            self._resize_base = None
        if gf.mode == "pinch" and mapped is not None:
            if gf.pinch_started and self._on_handle(mapped):
                self._turn = mapped[0]
            elif self._turn is not None:
                self._turn_to(mapped[0])
            elif gf.pinch_started:
                dx, dy = (mapped[0] - self.center[0]) * self.width(), (mapped[1] - self.center[1]) * (self.height() - 40)
                if (dx * dx + dy * dy) ** 0.5 <= self._radius():
                    self._grab = (self.center[0] - mapped[0], self.center[1] - mapped[1])
            elif self._grab:
                half = min(self.width(), self.height() - 40) * 0.14 * self.factor * 1.3    # keep the square inside the pad
                mx = min(0.45, half / max(1, self.width()))
                my = min(0.45, half / max(1, self.height() - 40))
                self.center = (_clamp(mapped[0] + self._grab[0], mx, 1 - mx),
                               _clamp(mapped[1] + self._grab[1], my, 1 - my))
        if gf.mode == "rotate" and gf.rotate_delta:
            self.angle = (self.angle + gf.rotate_delta * settings.rotate_gain * settings.rotation_sign) % 360
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        area = QRectF(0.5, 0.5, w - 1, h - 1)
        bg = QLinearGradient(0, 0, 0, h)
        bg.setColorAt(0, QColor("#160C25")); bg.setColorAt(1, QColor("#0B0614"))
        p.setBrush(bg); p.setPen(QPen(QColor(BORDER), 1.2))
        p.drawRoundedRect(area, 16, 16)
        p.setPen(Qt.NoPen); p.setBrush(QColor(199, 125, 255, 40))
        for gx in range(24, w - 12, 32):
            for gy in range(24, h - 12, 32):
                p.drawEllipse(QPointF(gx, gy), 1.4, 1.4)

        half = min(w, h - 40) * 0.14 * self.factor
        p.save()
        p.translate(self.center[0] * w, self.center[1] * (h - 40))
        p.rotate(self.angle)
        grabbed = self._grab is not None
        if grabbed:
            p.setBrush(QColor(182, 92, 255, 70)); p.setPen(Qt.NoPen)
            p.drawRoundedRect(QRectF(-half * 1.25, -half * 1.25, half * 2.5, half * 2.5), 22, 22)
        g = QLinearGradient(-half, -half, half, half)
        g.setColorAt(0, QColor(MAGENTA)); g.setColorAt(1, QColor(VIOLET))
        p.setBrush(g); p.setPen(QPen(QColor("#EBD3FF"), 2 if grabbed else 1.2))
        p.drawRoundedRect(QRectF(-half, -half, half * 2, half * 2), 14, 14)
        p.setBrush(QColor(255, 255, 255, 230)); p.setPen(Qt.NoPen)        # marker so rotation is visible
        p.drawPolygon(QPolygonF([QPointF(0, -half * 0.78), QPointF(-half * 0.22, -half * 0.35),
                                 QPointF(half * 0.22, -half * 0.35)]))
        p.restore()

        if self._grab is None and self._resize_base is None:        # the rotate handle
            c, held = self._handle(), self._turn is not None
            g = QLinearGradient(c.x() - HANDLE_R, 0, c.x() + HANDLE_R, 0)
            g.setColorAt(0, QColor(MAGENTA)); g.setColorAt(1, QColor(VIOLET))
            r = HANDLE_R + (3 if held else 0)
            p.setBrush(g); p.setPen(QPen(QColor("#F7F2FC" if held else "#DDB3FF"), 2.4 if held else 1.6))
            p.drawEllipse(c, r, r)
            draw_icon(p, "rotate", QRectF(c.x() - 12, c.y() - 12, 24, 24), "#FFFFFF", 2.2)
            if held:
                for side, icon in ((-1, "left"), (1, "right")):
                    draw_icon(p, icon, QRectF(c.x() + side * 46 - 11, c.y() - 11, 22, 22), "#DDB3FF", 2.4)

        if self._cursor is not None:
            c = QPointF(self._cursor[0] * w, self._cursor[1] * (h - 40))
            p.setPen(QPen(QColor(ACCENT), 3))
            p.setBrush(QColor(182, 92, 255, 200) if self._pinched else QColor(199, 125, 255, 45))
            r = 10 if self._pinched else 16
            p.drawEllipse(c, r, r)

        if self.paused or self.fist > 0:
            p.setPen(QColor("#F59E0B"))
            p.setFont(font(15, 700))
            p.drawText(QRectF(12, 10, w - 24, 26), Qt.AlignCenter,
                       "PAUSED - hold a fist for 1 s to resume" if self.paused else
                       f"Hold the fist... {int(self.fist * 100)}%")
        if self.hint:
            p.setFont(font(14, 500)); p.setPen(QColor(MUTED))
            p.drawText(QRectF(12, h - 38, w - 24, 28), Qt.AlignCenter, self.hint)


class ProgressBar(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(10)
        self.value = 0.0

    def set_value(self, v):
        self.value = v
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect())
        p.setPen(Qt.NoPen); p.setBrush(QColor(255, 255, 255, 22))
        p.drawRoundedRect(r, 5, 5)
        if self.value > 0:
            g = QLinearGradient(r.topLeft(), r.topRight())
            g.setColorAt(0, QColor(MAGENTA)); g.setColorAt(1, QColor(VIOLET))
            p.setBrush(g)
            p.drawRoundedRect(QRectF(0, 0, max(10.0, r.width() * self.value), r.height()), 5, 5)


class StepCard(Card):
    def __init__(self, number, gesture, parent=None):
        super().__init__(radius=16, hover_glow=False, parent=parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(14)
        lay.addWidget(IconBadge(gesture["icon"], 52), 0, Qt.AlignTop)
        col = QVBoxLayout()
        col.setSpacing(3)
        col.addWidget(make_label(f"{number}. {gesture['title']}", 14, 700))
        col.addWidget(make_label(gesture["short"], 12, 600, "#DDB3FF"))
        col.addWidget(make_label(gesture["detail"], 12, 400, MUTED, True))
        self.status = make_label("Not yet", 12, 700, MUTED)
        col.addSpacing(2)
        col.addWidget(self.status)
        lay.addLayout(col, 1)

    def set_state(self, done, current):
        if done:
            self.status.setText("✓ Done")
            self.status.setStyleSheet(f"color:{GREEN};font-size:14px;font-weight:700;background:transparent;")
        elif current:
            self.status.setText("→ Try this next")
            self.status.setStyleSheet(f"color:{ACCENT};font-size:14px;font-weight:700;background:transparent;")
        else:
            self.status.setText("Not yet")
            self.status.setStyleSheet(f"color:{MUTED};font-size:14px;font-weight:700;background:transparent;")


class DemoWidget(QWidget):
    """Small looping pictogram of the current gesture (static when 'Reduce motion' is on)."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(210, 150)
        self.key = "pinch"
        self._t0 = time.monotonic()
        self._timer = QTimer(self)
        self._timer.setInterval(40)
        self._timer.timeout.connect(self.update)

    def set_key(self, key):
        self.key = key
        self._t0 = time.monotonic()
        self.update()

    def showEvent(self, e):
        if not settings.reduce_motion:
            self._timer.start()
        super().showEvent(e)

    def hideEvent(self, e):
        self._timer.stop()
        super().hideEvent(e)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        p.setPen(QPen(QColor(BORDER), 1.2)); p.setBrush(QColor("#160C25"))
        p.drawRoundedRect(QRectF(0.5, 0.5, w - 1, h - 1), 14, 14)
        ph = 0.5 if settings.reduce_motion else (math.sin((time.monotonic() - self._t0) * 2.2) + 1) / 2   # 0..1..0
        c = QPointF(w / 2, h / 2)

        def square(cx, cy, half, ang=0.0, hot=False):
            p.save(); p.translate(cx, cy); p.rotate(ang)
            p.setBrush(QColor(182, 92, 255, 90) if hot else QColor(168, 67, 217, 200))
            p.setPen(QPen(QColor("#EBD3FF"), 1.6))
            p.drawRoundedRect(QRectF(-half, -half, 2 * half, 2 * half), 8, 8)
            p.setBrush(QColor("white")); p.setPen(Qt.NoPen)
            p.drawPolygon(QPolygonF([QPointF(0, -half * 0.7), QPointF(-half * 0.2, -half * 0.3), QPointF(half * 0.2, -half * 0.3)]))
            p.restore()

        def finger(pt, solid=False):
            p.setPen(QPen(QColor("white"), 2.4)); p.setBrush(QColor(182, 92, 255, 230) if solid else QColor(255, 255, 255, 40))
            p.drawEllipse(pt, 9, 9)

        if self.key == "pinch":
            square(c.x(), c.y() + 18, 22, hot=ph > 0.85)
            gap = 34 * (1 - ph)
            finger(QPointF(c.x() - gap / 2 - 4, c.y() - 24), ph > 0.85)
            finger(QPointF(c.x() + gap / 2 + 4, c.y() - 24), ph > 0.85)
        elif self.key == "move":
            x = c.x() - 46 + 92 * ph
            square(x, c.y() + 6, 22, hot=True)
            finger(QPointF(x, c.y() - 28), True)
            p.setPen(QPen(QColor(MUTED), 1.6, Qt.DashLine)); p.drawLine(QPointF(c.x() - 46, c.y() + 50), QPointF(c.x() + 46, c.y() + 50))
        elif self.key == "rotate":
            square(c.x(), c.y() + 22, 24, ang=-45 + 90 * ph, hot=True)
            x, y = c.x() - 44 + 88 * ph, c.y() - 42
            p.setPen(QPen(QColor(MUTED), 1.6, Qt.DashLine)); p.drawLine(QPointF(c.x() - 44, y), QPointF(c.x() + 44, y))
            p.setPen(QPen(QColor("#F7F2FC"), 1.6)); p.setBrush(QColor(MAGENTA)); p.drawEllipse(QPointF(x, y), 15, 15)
            draw_icon(p, "rotate", QRectF(x - 8, y - 8, 16, 16), "#FFFFFF", 2.4)
        else:
            gap = 30 + 60 * ph
            finger(QPointF(c.x() - gap, c.y() - 36), True); finger(QPointF(c.x() + gap, c.y() - 36), True)
            square(c.x(), c.y() + 14, 14 + 18 * ph, hot=True)


class GuideCard(Card):
    """One gesture at a time: picture, hand position, what to do, what you will see, and a done marker."""
    def __init__(self, gestures, parent=None):
        super().__init__(radius=16, hover_glow=False, parent=parent)
        self.gestures, self.done, self.current = gestures, set(), STEPS[0]
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 16, 20, 18)
        lay.setSpacing(12)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.tabs = {}
        for i, key in enumerate(STEPS):
            b = GradientButton(f"{i + 1}  {gestures[key]['title']}", primary=False, height=42)
            b.clicked.connect(lambda _=False, k=key: self.show_step(k))
            self.tabs[key] = b
            row.addWidget(b)
        row.addStretch(1)
        lay.addLayout(row)
        body = QHBoxLayout()
        body.setSpacing(22)
        self.demo = DemoWidget()
        body.addWidget(self.demo, 0, Qt.AlignTop)
        col = QVBoxLayout()
        col.setSpacing(6)
        self.title = make_label("", 18, 700)
        self.pose = make_label("", 13, 400, MUTED, True)
        self.do = make_label("", 13, 400, MUTED, True)
        self.result = make_label("", 13, 400, MUTED, True)
        self.badge = make_label("", 13, 700)
        for wdg in (self.title, self.pose, self.do, self.result, self.badge):
            col.addWidget(wdg)
        body.addLayout(col, 1)
        lay.addLayout(body)
        self.show_step(self.current)

    def show_step(self, key):
        self.current = key
        g = self.gestures[key]
        self.demo.set_key(key)
        self.title.setText(f"{g['title']}  -  {g['short'].lower()}")
        self.pose.setText(f"<b style='color:#EDE4F7'>Hand position:</b> {g['pose']}")
        self.do.setText(f"<b style='color:#EDE4F7'>Do this:</b> {g['do']}")
        self.result.setText(f"<b style='color:#EDE4F7'>You will see:</b> {g['result']}")
        for lbl in (self.pose, self.do, self.result):
            lbl.setTextFormat(Qt.RichText)
        self._badge()
        for k, b in self.tabs.items():
            b.primary = (k == key)
            b.update()

    def _badge(self):
        if self.current in self.done:
            self.badge.setText("✓ Done")
            self.badge.setStyleSheet(f"color:{GREEN};font-size:15px;font-weight:700;background:transparent;")
        else:
            self.badge.setText("Try it in front of the camera")
            self.badge.setStyleSheet(f"color:{ACCENT};font-size:15px;font-weight:700;background:transparent;")

    def set_state(self, done, nxt):
        self.done = set(done)
        for i, key in enumerate(STEPS):
            self.tabs[key].setText(("✓  " if key in self.done else f"{i + 1}  ") + self.gestures[key]["title"])
        if nxt is not None and self.current in self.done:
            self.show_step(nxt)                       # move on to the next gesture automatically
        else:
            self._badge()


class GestureTutorialPage(ScrollPage):
    OFF_TEXT = "Off. Video stays on this computer."

    def __init__(self, parent=None):
        super().__init__("Gesture Tutorial", parent=parent)
        self.worker = None
        self.progress = TutorialProgress()
        self.gestures = {g["icon"]: g for g in GESTURES}

        self.guide = GuideCard(self.gestures)
        self.body.addWidget(self.guide)
        top = QHBoxLayout()
        top.setSpacing(20)
        left = QWidget()
        left.setFixedWidth(340)
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 0, 0)
        ll.setSpacing(16)
        ll.addWidget(self._camera_card())
        ll.addWidget(self._progress_card())
        ll.addStretch(1)
        top.addWidget(left, 0)
        top.addWidget(self._pad_card(), 1)
        self.body.addLayout(top)

        self.step_cards = []
        self.body.addStretch(1)

        self._refresh()
        QApplication.instance().aboutToQuit.connect(self.shutdown)

    # ---- cards ---------------------------------------------------------------
    def _camera_card(self):
        card = Card(radius=16, hover_glow=False)
        lay = QVBoxLayout(card)
        lay.setContentsMargins(16, 14, 16, 16)
        lay.setSpacing(10)
        lay.addWidget(make_label("Camera", 15, 700))
        self.preview = QLabel("")
        self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setFixedSize(300, 225)
        self.preview.setStyleSheet("background:#07040C;border-radius:10px;color:#BDAED0;")
        self.preview.hide()                                    # shown only while the camera is on
        lay.addWidget(self.preview, 0, Qt.AlignHCenter)
        self.status = make_label(self.OFF_TEXT, 13, 400, MUTED, True)
        self.mode_label = make_label("Gesture: -", 13, 600, "#DDB3FF")
        self.mode_label.hide()                                  # says something only while the camera is on
        self.cam_btn = GradientButton("Start camera", height=44, icon="camera")
        self.cam_btn.clicked.connect(self._toggle_camera)
        self.cal_btn = GradientButton("Calibrate (20 s)", primary=False, height=42)
        self.cal_btn.clicked.connect(self._calibrate)
        self.watchdog = FrameWatchdog(10, self)
        self.watchdog.timed_out.connect(lambda: self._fail(NO_IMAGE_TEXT + "."))
        lay.addWidget(self.status)
        lay.addWidget(self.mode_label)
        lay.addWidget(self.cam_btn)
        lay.addWidget(self.cal_btn)
        return card

    def _progress_card(self):
        card = Card(radius=16, hover_glow=False)
        lay = QVBoxLayout(card)
        lay.setContentsMargins(16, 14, 16, 16)
        lay.setSpacing(10)
        lay.addWidget(make_label("Your progress", 15, 700))
        self.bar = ProgressBar()
        self.count_label = make_label("", 13, 600)
        self.message = make_label("", 12, 400, MUTED, True)
        row = QHBoxLayout()
        row.setSpacing(10)
        self.reset_btn = GradientButton("Reset", primary=False, height=42)
        self.reset_btn.clicked.connect(self.reset_progress)
        self.go_btn = GradientButton("Start designing", height=42)
        self.go_btn.clicked.connect(lambda: self.navigate.emit("room_selection"))
        row.addWidget(self.reset_btn)
        row.addWidget(self.go_btn)
        lay.addWidget(self.bar)
        lay.addWidget(self.count_label)
        lay.addWidget(self.message)
        lay.addLayout(row)
        return card

    def _pad_card(self):
        card = Card(radius=16, hover_glow=False)
        lay = QVBoxLayout(card)
        lay.setContentsMargins(16, 14, 16, 16)
        lay.setSpacing(10)
        lay.addWidget(make_label("Practice pad", 15, 700))
        self.goal = make_label("", 13, 600, "#DDB3FF", True)
        lay.addWidget(self.goal)
        self.pad = PracticePad()
        lay.addWidget(self.pad, 1)
        return card

    def _tips_card(self):
        card = Card(radius=16, hover_glow=False)
        lay = QVBoxLayout(card)
        lay.setContentsMargins(22, 16, 22, 16)
        lay.setSpacing(6)
        lay.addWidget(make_label("Tips for reliable tracking", 15, 700))
        for t in TIPS:
            lay.addWidget(make_label("•  " + t, 13, 400, MUTED, True))
        return card

    # ---- progress -------------------------------------------------------------
    def _refresh(self):
        done = self.progress.done
        nxt = self.progress.next_step
        self.guide.set_state(done, nxt)
        self.bar.set_value(len(done) / len(STEPS))
        self.count_label.setText(f"{len(done)} of {len(STEPS)} gestures learned")
        if self.progress.complete:
            self.goal.setText("All four gestures learned.")
            self.message.setText("Now try the same gestures on real furniture.")
        else:
            g = self.gestures[nxt]
            self.goal.setText(f"Next: {g['title'].lower()}")
            self.message.setText("")
        self.message.setVisible(self.progress.complete)
        self.go_btn.setVisible(self.progress.complete)

    def reset_progress(self):
        self.progress.reset()
        self.pad.reset()
        self._refresh()

    def handle_gesture(self, gf):
        self.pad.apply_gesture(gf)
        self.mode_label.setText(f"Gesture: {gf.mode}   ·   hands: {gf.hands}")
        if self.progress.update(gf, on_handle=self.pad._turn is not None, handle_turn=self.pad.turned):
            self._refresh()

    # ---- camera -----------------------------------------------------------------
    def _toggle_camera(self):
        if self.worker is not None:
            self._stop_camera()
            return
        self.worker = HandWorker(self)
        self.worker.frame_ready.connect(self._on_frame)
        self.worker.gestures.connect(self._on_gesture)
        self.worker.status.connect(self._on_status)
        self.worker.finished.connect(self._on_worker_finished)
        self.cam_btn.setText("Stop camera")
        self.preview.show()
        self.mode_label.show()
        self.status.setText("Starting camera...")
        self.pad.hint = "Pinch the square to grab it, then move your hand."
        self.status.setStyleSheet("")
        self.worker.start()
        self.watchdog.start()

    def _on_status(self, text):
        if self.worker is not None:
            if is_failure(text):
                self._fail(text)
            else:
                self.status.setText(text)

    def _fail(self, text):
        if self.worker is None:
            return
        self._stop_camera()
        self.status.setStyleSheet("color:#F59E0B;")
        self.status.setText(friendly(text))

    def _calibrate(self):
        self._stop_camera()
        run_calibration(self)

    def _on_frame(self, img):
        self.watchdog.frame_seen()
        if self.worker is not None:
            self.preview.setPixmap(QPixmap.fromImage(img).scaled(
                self.preview.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation))

    def _on_gesture(self, gf):
        if self.worker is not None:
            self.handle_gesture(gf)

    def _on_worker_finished(self):
        if self.worker is not None and self.sender() is self.worker:
            self._stop_camera()

    def _stop_camera(self):
        self.watchdog.stop()
        w, self.worker = self.worker, None
        if w is not None:
            w.stop()
            w.wait(4000)
            w.deleteLater()
        try:
            self.cam_btn.setText("Start camera")
            self.preview.clear()
            self.preview.hide()
            self.mode_label.setText("Gesture: -")
            self.mode_label.hide()
            self.status.setText(self.OFF_TEXT)
            self.pad.hint = "Start the camera to practise on this square."
            self.pad.clear_cursor()
        except RuntimeError:        # widgets already destroyed while the app is closing
            pass

    def shutdown(self):
        self._stop_camera()

    def hideEvent(self, e):
        if not e.spontaneous() and self.worker is not None:
            self._stop_camera()
        super().hideEvent(e)
