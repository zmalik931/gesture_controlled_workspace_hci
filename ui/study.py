"""Usability Study page: a controlled experiment you can run with real participants.

Each participant does four timed tasks (move / rotate / resize / combined) on a target-matching pad, once with
hand gestures and once with the mouse. Completion time and errors are logged to study_logs/tasks.csv and the
System Usability Scale (SUS) answers to study_logs/sus.csv - ready for the evaluation chapter of the report."""
import math
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QKeySequence, QPainter, QPen, QPixmap, QShortcut
from PySide6.QtWidgets import (QApplication, QButtonGroup, QCheckBox, QComboBox, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
                               QRadioButton, QVBoxLayout, QWidget)

from core.settings import settings
from core.study_log import DIR, SUS_QUESTIONS, StudyLog, sus_label, sus_score
from tracking.hand_worker import HandWorker
from ui.components import Card, GradientButton, ScrollPage, make_label
from ui.gesture_tutorial import PracticePad, _clamp
from ui.theme import MUTED

GREEN = "#34D399"
STRIP = 40                    # bottom strip of the pad reserved for hints

# name, what must match, target (x, y, angle, scale)
TASKS = [
    ("Move", {"pos"}, (0.78, 0.30, 0.0, 1.0), "Move the square onto the dashed outline."),
    ("Rotate", {"rot"}, (0.5, 0.5, 90.0, 1.0), "Turn the square until its white arrow points like the outline's."),
    ("Resize", {"scale"}, (0.5, 0.5, 0.0, 1.8), "Make the square the same size as the dashed outline."),
    ("Combined", {"pos", "rot", "scale"}, (0.25, 0.62, 45.0, 0.7), "Move, rotate and resize to match the outline."),
]
DWELL = 0.7                   # seconds the square must stay on target
STICKY = 0.35                 # assistance: a pinch that slips for less than this many seconds is forgiven
MAGNET_ZONE = 0.16            # assistance: the magnet starts this close to the target (fraction of the pad size)
MAGNET_PULL = 0.07            # how strongly it pulls on each 40 ms step
ASSIST_GRAB = 2.2             # with assistance on, the grab area around the square is this much bigger


class StudyPad(PracticePad):
    completed = Signal()
    error_made = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.hint = ""
        self.target, self.need = None, set()
        self.input_mode = "mouse"           # "mouse" | "gesture"
        self._rot_last = None
        self._match_since = None
        self._was_grabbing = False
        self.assist = False                  # target assistance (easier grabbing)
        self._release_at = None              # sticky grab: when the pinch was released (None = holding / settled)
        self._rotating, self._last_wheel = False, 0.0
        self._hover = None                   # mouse position inside the pad (0..1), for the assistance ring
        self.setMouseTracking(True)
        self.timer = QTimer(self)
        self.timer.setInterval(40)
        self.timer.timeout.connect(self._tick)
        self.timer.start()

    # ---- geometry helpers ----------------------------------------------------------
    def _area(self):
        return self.width(), self.height() - STRIP

    def _radius(self):
        """How close to the centre of the square a pinch or click still grabs it."""
        return super()._radius() * (ASSIST_GRAB if self.assist else 1.0)

    def matches(self):
        if self.target is None:
            return False
        w, h = self._area()
        tx, ty, ta, ts = self.target
        ok = True
        if "pos" in self.need:
            ok &= math.hypot((self.center[0] - tx) * w, (self.center[1] - ty) * h) < 0.06 * min(w, h)
        if "rot" in self.need:
            ok &= abs((self.angle - ta + 180) % 360 - 180) < 10
        if "scale" in self.need:
            ok &= abs(self.factor - ts) / ts < 0.12
        return bool(ok)

    def start_task(self, target, need):
        self.reset()
        self.target, self.need = target, need
        self._match_since, self._was_grabbing = None, False
        self._release_at = None

    def stop_task(self):
        self.target, self._match_since = None, None
        self.update()

    def _magnet(self):
        """Assistance (magnet): close to the target, the square is gently pulled the rest of the way."""
        w, h = self._area()
        tx, ty, ta, ts = self.target
        if "pos" in self.need and self._grab is not None:
            dx, dy = tx - self.center[0], ty - self.center[1]
            if 0.06 * min(w, h) < math.hypot(dx * w, dy * h) < MAGNET_ZONE * min(w, h):
                self._grab = (self._grab[0] + dx * MAGNET_PULL, self._grab[1] + dy * MAGNET_PULL)
                self.center = (self.center[0] + dx * MAGNET_PULL, self.center[1] + dy * MAGNET_PULL)
        if "rot" in self.need and (self._rot_last is not None or self._rotating):
            diff = (ta - self.angle + 180) % 360 - 180
            if 10 < abs(diff) < 30:
                self.angle = (self.angle + diff * MAGNET_PULL) % 360
        if "scale" in self.need and (self._resize_base is not None or time.monotonic() - self._last_wheel < 0.5):
            rel = ts / self.factor - 1
            if 0.12 < abs(rel) < 0.35:
                m = 1 + rel * MAGNET_PULL
                if self._resize_base is not None:
                    self._resize_base *= m
                self.factor = _clamp(self.factor * m, 0.5, 2.5)

    def _tick(self):
        if self.target is None:
            return
        if self.assist:
            self._magnet()
        if self._release_at is not None and time.monotonic() - self._release_at > STICKY:
            self._release_at = None                        # the slip lasted too long: it counts as letting go
            if not self.matches():
                self.error_made.emit()
        if self.matches():
            self._match_since = self._match_since or time.monotonic()
            if time.monotonic() - self._match_since >= DWELL:
                self.target = None
                self.completed.emit()
        else:
            self._match_since = None
        self.update()

    def _after_input(self):
        grabbing = self._grab is not None
        if grabbing:
            self._release_at = None
        if self._was_grabbing and not grabbing and self.target is not None and not self.matches():
            if self.assist and self.input_mode == "gesture":
                self._release_at = time.monotonic()    # sticky grab: wait a moment before calling it a mistake
            else:
                self.error_made.emit()                 # let go of the square before reaching the target
        self._was_grabbing = grabbing

    # ---- input -----------------------------------------------------------------------------
    def apply_gesture(self, gf):
        if self.input_mode != "gesture":
            return
        super().apply_gesture(gf)
        self._rotating = gf.mode == "rotate" or self._turn is not None
        if gf.resize_started:
            self._was_grabbing = False       # switching to two-hand resize is not a mistake
        self._after_input()

    def _mapped(self, pos):
        w, h = self._area()
        return pos.x() / max(1, w), pos.y() / max(1, h)

    def mousePressEvent(self, e):
        if self.input_mode != "mouse" or self.target is None:
            return
        if e.button() == Qt.LeftButton:
            m = self._mapped(e.position())
            w, h = self._area()
            if self._on_handle(m):
                self._turn, self._rotating = m[0], True
            elif math.hypot((m[0] - self.center[0]) * w, (m[1] - self.center[1]) * h) <= self._radius():
                self._grab = (self.center[0] - m[0], self.center[1] - m[1])
        elif e.button() == Qt.RightButton:
            self._rot_last = e.position().x()
        self._after_input()
        self.update()

    def mouseMoveEvent(self, e):
        if self.input_mode != "mouse":
            return
        self._hover = self._mapped(e.position())
        if self._turn is not None:
            self._turn_to(self._hover[0])
        elif self._grab:
            m = self._mapped(e.position())
            w, h = self._area()
            half = min(w, h) * 0.14 * self.factor * 1.3
            mx, my = min(0.45, half / w), min(0.45, half / h)
            self.center = (_clamp(m[0] + self._grab[0], mx, 1 - mx), _clamp(m[1] + self._grab[1], my, 1 - my))
        elif self._rot_last is not None:
            self.angle = (self.angle + (e.position().x() - self._rot_last) * 0.6 * settings.rotation_sign) % 360
            self._rot_last = e.position().x()
        self.update()

    def mouseReleaseEvent(self, e):
        self._grab = None
        self._rot_last = None
        self._turn, self._rotating = None, False
        self._after_input()
        self.update()

    def wheelEvent(self, e):
        if self.input_mode == "mouse" and self.target is not None:
            self._last_wheel = time.monotonic()
            self.factor = _clamp(self.factor * (1 + e.angleDelta().y() * 0.001), 0.5, 2.5)
            self.update()

    # ---- drawing ---------------------------------------------------------------------------------
    def paintEvent(self, e):
        super().paintEvent(e)
        if self.target is None:
            return
        w, h = self._area()
        tx, ty, ta, ts = self.target
        half = min(w, h) * 0.14 * ts
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if self.assist and self._grab is None:          # show the bigger grab area; it turns green when you are inside
            pointer = self._cursor if self.input_mode == "gesture" else self._hover
            r = self._radius()
            inside = pointer is not None and math.hypot((pointer[0] - self.center[0]) * w,
                                                        (pointer[1] - self.center[1]) * h) <= r
            p.setPen(QPen(QColor(GREEN) if inside else QColor(182, 92, 255, 170), 2.2, Qt.SolidLine if inside else Qt.DotLine))
            p.setBrush(QColor(52, 211, 153, 28) if inside else Qt.NoBrush)
            p.drawEllipse(QPointF(self.center[0] * w, self.center[1] * h), r, r)
            if inside:                                       # nearest-piece highlight: the square glows when it is the one you would grab
                p.save()
                p.translate(self.center[0] * w, self.center[1] * h)
                p.rotate(self.angle)
                g = min(w, h) * 0.14 * self.factor * 1.18
                p.setPen(QPen(QColor(GREEN), 3))
                p.setBrush(Qt.NoBrush)
                p.drawRoundedRect(QRectF(-g, -g, g * 2, g * 2), 16, 16)
                p.restore()
        p.translate(tx * w, ty * h)
        p.rotate(ta)
        hit = self._match_since is not None
        pen = QPen(QColor(GREEN if hit else "#F8FAFC"), 2.4, Qt.DashLine)
        p.setPen(pen)
        p.setBrush(QColor(52, 211, 153, 40) if hit else Qt.NoBrush)
        p.drawRoundedRect(QRectF(-half, -half, half * 2, half * 2), 14, 14)
        p.setPen(QPen(QColor(GREEN if hit else "#F8FAFC"), 2))
        p.drawLine(QPointF(0, -half * 0.78), QPointF(0, -half * 0.35))   # arrow stem shows the target angle


class StudyPage(ScrollPage):
    def __init__(self, parent=None):
        super().__init__("Usability Study", parent=parent)
        self.worker = None
        self.log = StudyLog()
        self.task_index = -1
        self.running = False
        self.sus_groups = []

        self.intro = make_label("Enter a participant ID: GESTURA picks which input goes first. Results are saved "
                                "in the study_logs folder.", 13, 400, MUTED, True)
        self.intro.setToolTip("Run this with real participants (aim for 8-12). Odd numbers start with hand gestures, "
                              "even numbers with the mouse (counterbalancing), so practice does not bias the result.")
        self.practice = False
        self._done = {}                              # participant -> conditions already finished
        self.body.addWidget(self.intro)
        self.session_line = make_label("", 13, 600, "#DDB3FF", True)   # replaces the setup box while a session runs
        self.session_line.hide()
        self.body.addWidget(self.session_line)

        top = QHBoxLayout()
        top.setSpacing(20)
        left = self.left_column = QWidget()
        left.setFixedWidth(340)
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 0, 0)
        ll.setSpacing(16)
        self.setup_card = self._setup_card()
        ll.addWidget(self.setup_card)
        ll.addWidget(self._camera_card())
        ll.addStretch(1)
        top.addWidget(left, 0)
        top.addWidget(self._task_card(), 1)
        self.body.addLayout(top)

        self.sus_card = self._sus_card()
        self.sus_card.hide()
        self.body.addWidget(self.sus_card)
        self.body.addStretch(1)

        self.clock = QTimer(self)
        self.clock.setInterval(100)
        self.clock.timeout.connect(self._update_clock)
        self.pad.completed.connect(self._task_completed)
        self.pad.error_made.connect(self._error)
        QShortcut(QKeySequence("Ctrl+Shift+O"), self, activated=self._open_folder)   # researcher only
        self._set_condition()
        QApplication.instance().aboutToQuit.connect(self.shutdown)

    # ---- cards -----------------------------------------------------------------------------------------
    def _setup_card(self):
        card = Card(radius=16, hover_glow=False)
        lay = QVBoxLayout(card)
        lay.setContentsMargins(16, 14, 16, 16)
        lay.setSpacing(10)
        lay.addWidget(make_label("Session setup", 15, 700))
        self.pid = QLineEdit()
        self.pid.setPlaceholderText("Participant ID (e.g. P01)")
        self.condition = QComboBox()
        self.condition.addItem("Hand gestures", "gesture")
        self.condition.addItem("Mouse (baseline)", "mouse")
        self.condition.currentIndexChanged.connect(self._set_condition)
        self.assist_box = QComboBox()
        self.assist_box.addItem("Assistance off", False)
        self.assist_box.addItem("Assistance on", True)
        self.assist_box.currentIndexChanged.connect(self._set_assist)
        self.order_label = make_label("", 13, 600, "#DDB3FF", True)
        self.pid.textChanged.connect(self._suggest_order)
        self.condition.activated.connect(lambda _i: setattr(self, "_manual_condition", True))
        lay.addWidget(self.pid)
        lay.addWidget(self.order_label)
        lay.addWidget(self.condition)
        lay.addWidget(self.assist_box)
        self.consent = QCheckBox("I agree to take part")
        note = make_label("Your results are saved on this computer under an ID, not your name. "
                          "Camera video is not recorded. You can stop at any time.", 12, 400, MUTED, True)
        self.pid.textChanged.connect(lambda _t: self.consent.setChecked(False))   # new person, new consent
        lay.addWidget(note)
        lay.addWidget(self.consent)
        return card

    def _camera_card(self):
        card = Card(radius=16, hover_glow=False)
        lay = QVBoxLayout(card)
        lay.setContentsMargins(16, 14, 16, 16)
        lay.setSpacing(10)
        lay.addWidget(make_label("Camera", 15, 700))
        self.preview = QLabel("")
        self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setFixedSize(300, 190)
        self.preview.setStyleSheet("background:#07040C;border-radius:12px;color:#BDAED0;")
        self.preview.hide()                                    # shown only while the camera is on
        lay.addWidget(self.preview, 0, Qt.AlignHCenter)
        self.cam_status = make_label("Off", 13, 400, MUTED, True)
        self.cam_btn = GradientButton("Start camera", height=44, icon="camera")
        self.cam_btn.clicked.connect(self._toggle_camera)
        lay.addWidget(self.cam_status)
        lay.addWidget(self.cam_btn)
        self.camera_card = card
        return card

    def _task_card(self):
        card = Card(radius=16, hover_glow=False)
        lay = QVBoxLayout(card)
        lay.setContentsMargins(16, 14, 16, 16)
        lay.setSpacing(10)
        self.task_title = make_label("Task 1 of 4", 15, 700)
        self.task_text = make_label("", 13, 600, "#DDB3FF", True)
        self.clock_label = make_label("", 12, 400, MUTED)
        self.pad = StudyPad()
        self.pad.setMinimumHeight(340)
        row = QHBoxLayout()
        row.setSpacing(10)
        self.start_btn = GradientButton("Start task 1", height=42)
        self.start_btn.clicked.connect(self._start_task)
        self.skip_btn = GradientButton("Give up on this task", primary=False, height=42)
        self.skip_btn.clicked.connect(self._skip)
        self.skip_btn.hide()
        self.practice_btn = GradientButton("Practice first (not recorded)", primary=False, height=42)
        self.practice_btn.setToolTip("A short warm-up with the combined task. Nothing is saved, so first-try "
                                     "learning does not count against the input being tested.")
        self.practice_btn.clicked.connect(lambda: self._start_task(practice=True))
        row.addWidget(self.start_btn)
        row.addWidget(self.practice_btn)
        row.addWidget(self.skip_btn)
        lay.addWidget(self.task_title)
        lay.addWidget(self.task_text)
        self.results = make_label("", 13, 600, "#FBBF24", True)      # messages sit at the top, where they are seen
        lay.addWidget(self.results)
        lay.addWidget(self.clock_label)
        lay.addWidget(self.pad, 1)
        lay.addLayout(row)
        self._show_task_text()
        return card

    def _sus_card(self):
        card = Card(radius=16, hover_glow=False)
        lay = QVBoxLayout(card)
        lay.setContentsMargins(22, 18, 22, 20)
        lay.setSpacing(10)
        lay.addWidget(make_label("Questionnaire (System Usability Scale)", 16, 700))
        lay.addWidget(make_label("Rate each statement about the method you just used: 1 = strongly disagree, "
                                 "5 = strongly agree.", 12, 400, MUTED, True))
        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(8)
        for i, q in enumerate(SUS_QUESTIONS):
            grid.addWidget(make_label(f"{i + 1}. {q}", 13, 400, "#EDE4F7", True), i, 0)
            group = QButtonGroup(self)
            for v in range(1, 6):
                rb = QRadioButton(str(v))
                group.addButton(rb, v)
                grid.addWidget(rb, i, v)
            self.sus_groups.append(group)
        grid.setColumnStretch(0, 1)
        lay.addLayout(grid)
        self.fatigue = QComboBox()
        for v, t in enumerate(["1 - no arm fatigue", "2", "3", "4", "5 - very tired arm"], start=1):
            self.fatigue.addItem(t, v)
        frow = QHBoxLayout()
        frow.addWidget(make_label("How tired did your arm feel?", 12, 600))
        frow.addWidget(self.fatigue)
        frow.addStretch(1)
        lay.addLayout(frow)
        self.sus_btn = GradientButton("Save answers", height=42)
        self.sus_btn.clicked.connect(self._save_sus)
        self.sus_result = make_label("", 13, 600, GREEN, True)
        lay.addWidget(self.sus_btn)
        lay.addWidget(self.sus_result)
        return card

    # ---- flow ---------------------------------------------------------------------------------------------
    def _mode(self):
        return self.condition.currentData()

    # ---- counterbalancing -------------------------------------------------------------------------
    @staticmethod
    def _number(pid):
        digits = "".join(ch for ch in pid if ch.isdigit())
        return int(digits) if digits else None

    def _order(self, pid):
        n = self._number(pid)
        if n is None:
            return None
        return ("gesture", "mouse") if n % 2 else ("mouse", "gesture")

    def _suggest_order(self, _text=""):
        pid = self.pid.text().strip()
        order = self._order(pid)
        if order is None:
            self.order_label.setText("")
            return
        done = self._done.get(pid, set())
        nxt = next((c for c in order if c not in done), None)
        names = {"gesture": "Hand gestures", "mouse": "Mouse"}
        if nxt is None:
            self.order_label.setText(f"{pid} has finished both inputs.")
            return
        step = "first" if not done else "next"
        self.order_label.setText(f"Order for {pid}: {names[order[0]]}, then {names[order[1]]}. "
                                 f"Now: {names[nxt]} ({step}).")
        if not getattr(self, "_manual_condition", False):
            self.condition.setCurrentIndex(self.condition.findData(nxt))

    def _set_condition(self):
        self.pad.input_mode = self._mode()
        self.camera_card.setVisible(self._mode() == "gesture")

    def _assist_label(self):
        return "on" if self.assist_box.currentData() else "off"

    def _set_assist(self):
        self.pad.assist = self.assist_box.currentData()
        self.pad.update()

    def _show_task_text(self):
        i = max(0, self.task_index + 1) if not self.running else self.task_index
        i = min(i, len(TASKS) - 1)
        name, _need, _t, text = TASKS[i]
        self.task_title.setText(f"Task {i + 1} of {len(TASKS)}: {name}")
        self.task_text.setText(text)
        self.start_btn.setText(f"Start task {i + 1}")

    def _start_task(self, practice=False):
        if not self.pid.text().strip():
            self.results.setText("Enter a participant ID first.")
            return
        if not self.consent.isChecked():
            self.results.setText("Tick the consent box before starting a task.")
            return
        if self._mode() == "gesture" and self.worker is None:
            self.results.setText("Start the camera first (gesture condition).")
            return
        self.results.setText("")
        self.practice = practice
        if practice:
            name, need, target, text = TASKS[-1]
        else:
            self.task_index += 1
            name, need, target, text = TASKS[self.task_index]
        self.running = True
        self.pid.setEnabled(False)
        self.condition.setEnabled(False)
        self.assist_box.setEnabled(False)
        self.consent.setEnabled(False)
        self.sus_card.hide()
        self.left_column.setVisible(self._mode() == "gesture")     # nothing to show there with the mouse
        self.setup_card.hide()                      # task and camera fit on one screen, no scrolling
        self.intro.hide()
        self.session_line.setText(f"Participant {self.pid.text().strip()}  ·  "
                                  f"{'Hand gestures' if self._mode() == 'gesture' else 'Mouse'}")
        self.session_line.show()
        self.scroll.verticalScrollBar().setValue(0)
        self.start_btn.hide()
        self.practice_btn.hide()
        self.skip_btn.setText("End practice" if practice else "Give up on this task")
        self.skip_btn.show()
        self._show_task_text()
        if practice:
            self.task_title.setText("Practice (not recorded)")
            self.task_text.setText(text + "  Take your time - nothing is saved.")
        self.pad.start_task(target, need)
        self.log.start()
        self.clock.start()

    def _update_clock(self):
        self.clock_label.setText(f"Time: {self.log.elapsed():.1f} s    ·    errors: {self.log.errors}")

    def _error(self):
        self.log.add_error()

    def _task_completed(self):
        self._finish(True)

    def _skip(self):
        self.pad.stop_task()
        self._finish(False)

    def _finish(self, completed):
        if not self.running:
            return
        self.clock.stop()
        self.running = False
        if self.practice:                            # warm-up: nothing is saved
            self.practice = False
            self.clock_label.setText("")
            self.results.setText("Practice finished. Start task 1 when the participant is ready.")
            self.skip_btn.hide()
            self.start_btn.show()
            self.practice_btn.setVisible(self.task_index < 0)
            self._show_task_text()
            return
        self.practice_btn.hide()
        name = TASKS[self.task_index][0]
        r = self.log.finish(self.pid.text().strip(), self._mode(), name, completed, self._assist_label())
        try:
            self.log.save_trial(r)
        except OSError as exc:
            self.results.setText(f"Could not write results: {exc}")
        self.clock_label.setText("")
        self.results.setText(f"{name}: {'done' if completed else 'skipped'} in {r.seconds:.1f} s with {r.errors} "
                             f"error(s).")
        self.skip_btn.hide()
        if self.task_index + 1 < len(TASKS):
            self.start_btn.show()
            self._show_task_text()
        else:
            self.sus_card.show()
            QTimer.singleShot(50, lambda: self.scroll.ensureWidgetVisible(self.sus_card))
            self.task_title.setText("All tasks finished")
            self.task_text.setText("Now ask the participant to fill in the questionnaire below.")

    def _save_sus(self):
        answers = [g.checkedId() for g in self.sus_groups]
        if any(a < 1 for a in answers):
            self.sus_result.setStyleSheet("color:#F59E0B;")
            self.sus_result.setText("Please answer all ten statements.")
            return
        score = sus_score(answers)
        try:
            self.log.save_sus(self.pid.text().strip(), self._mode(), answers, self.fatigue.currentData(),
                              self._assist_label())
        except OSError as exc:
            self.sus_result.setText(f"Could not write results: {exc}")
            return
        self.sus_result.setStyleSheet(f"color:{GREEN};")
        print(f"[study] {self.pid.text().strip()} {self._mode()} SUS = {score:.1f} ({sus_label(score)})")   # researcher only
        self.sus_result.setText("Thank you! Your answers have been saved.")
        pid = self.pid.text().strip()
        self._done.setdefault(pid, set()).add(self._mode())
        self._manual_condition = False
        self.setup_card.show()
        self.left_column.show()
        self.intro.show()
        self.session_line.hide()
        self.scroll.verticalScrollBar().setValue(0)
        for g in self.sus_groups:
            g.setExclusive(False)
            for b in g.buttons():
                b.setChecked(False)
            g.setExclusive(True)
        self.task_index = -1
        self.pid.setEnabled(True)
        self.condition.setEnabled(True)
        self.assist_box.setEnabled(True)
        self.consent.setEnabled(True)
        self.start_btn.show()
        self.practice_btn.show()
        self._show_task_text()
        self._suggest_order()
        self.sus_btn.setText("Save answers")

    def _open_folder(self):
        DIR.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(DIR)))

    # ---- camera ----------------------------------------------------------------------------------------------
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
        self.cam_status.setText("Starting camera...")
        self.worker.start()

    def _on_status(self, text):
        if self.worker is not None:
            self.cam_status.setText(text)

    def _on_frame(self, img):
        if self.worker is not None:
            self.preview.setPixmap(QPixmap.fromImage(img).scaled(
                self.preview.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation))

    def _on_gesture(self, gf):
        if self.worker is not None:
            self.pad.apply_gesture(gf)

    def _on_worker_finished(self):
        if self.worker is not None and self.sender() is self.worker:
            self._stop_camera()

    def _stop_camera(self):
        w, self.worker = self.worker, None
        if w is not None:
            w.stop()
            w.wait(4000)
            w.deleteLater()
        try:
            self.cam_btn.setText("Start camera")
            self.preview.clear()
            self.preview.hide()
            self.cam_status.setText("Off")
            self.pad.clear_cursor()
        except RuntimeError:
            pass

    def shutdown(self):
        self._stop_camera()

    def hideEvent(self, e):
        if not e.spontaneous() and self.worker is not None:
            self._stop_camera()
        super().hideEvent(e)
