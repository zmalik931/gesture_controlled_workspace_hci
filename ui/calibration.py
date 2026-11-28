"""First-run calibration dialog (about 20 seconds): measures how you pinch and how far you comfortably reach."""
import time

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QVBoxLayout

from core.calibration import Calibrator
from core.settings import settings
from tracking.fallback import FrameWatchdog, NO_IMAGE_TEXT, friendly, is_failure
from tracking.hand_worker import HandWorker
from ui.components import GradientButton, make_label
from ui.theme import MUTED

TEXTS = {"pinch": ("Step 1 of 2: pinch", "Pinch your thumb and index finger together, then open them. Repeat a few "
                    "times, a little slower than normal."),
         "reach": ("Step 2 of 2: reach", "Slowly move your hand to the left, right, top and bottom edges of what "
                   "feels comfortable. Do not stretch.")}


class CalibrationDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Quick calibration")
        self.setModal(True)
        self.setMinimumWidth(460)
        self.setStyleSheet("QDialog{background:#101938;}")
        self.cal, self.worker, self.applied = Calibrator(), None, False
        self.watchdog = FrameWatchdog(10, self)
        self.watchdog.timed_out.connect(lambda: self._fail(NO_IMAGE_TEXT))

        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 20, 22, 20)
        lay.setSpacing(12)
        lay.addWidget(make_label("Quick calibration (about 20 seconds)", 18, 700))
        self.intro = make_label("Sit where you will work, with your hand in view of the camera. GESTURA measures your "
                                "pinch and your comfortable reach and sets the sliders for you.", 12, 400, MUTED, True)
        lay.addWidget(self.intro)
        self.preview = QLabel("Camera is starting...")
        self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setFixedSize(340, 255)
        self.preview.setStyleSheet("background:#070B18;border-radius:10px;color:#A8B5C9;")
        lay.addWidget(self.preview, 0, Qt.AlignHCenter)
        self.title = make_label("", 15, 700, "#8FB4FF")
        self.text = make_label("", 13, 400, wrap=True)
        from ui.gesture_tutorial import ProgressBar          # imported here to avoid a circular import
        self.bar = ProgressBar()
        lay.addWidget(self.title)
        lay.addWidget(self.text)
        lay.addWidget(self.bar)
        row = QHBoxLayout()
        self.cancel = GradientButton("Cancel", primary=False, height=38)
        self.cancel.clicked.connect(self.reject)
        self.retry = GradientButton("Try again", primary=False, height=38)
        self.retry.clicked.connect(self._start)
        self.apply = GradientButton("Apply", height=38)
        self.apply.clicked.connect(self._apply)
        for b in (self.cancel, self.retry, self.apply):
            row.addWidget(b)
        lay.addLayout(row)
        self.timer = QTimer(self)
        self.timer.setInterval(100)
        self.timer.timeout.connect(self._tick)
        self._start()

    # ---- run ---------------------------------------------------------------------------------------------
    def _start(self):
        self._stop_worker()
        self.cal = Calibrator()
        self.retry.hide()
        self.apply.hide()
        self.bar.set_value(0)
        self.worker = HandWorker(self)
        self.worker.frame_ready.connect(self._frame)
        self.worker.gestures.connect(self._gesture)
        self.worker.status.connect(self._status)
        self.worker.start()
        self.watchdog.start()
        self.timer.start()
        self._show_step()

    def _stop_worker(self):
        w, self.worker = self.worker, None
        self.watchdog.stop()
        if w is not None:
            w.stop()
            w.wait(4000)
            w.deleteLater()

    def _status(self, text):
        if self.worker is not None and is_failure(text):
            self._fail(text)

    def _fail(self, text):
        self._stop_worker()
        self.timer.stop()
        self.title.setText("Calibration unavailable")
        self.text.setText(friendly(text) if is_failure(text) else text + ". The mouse and keyboard still work.")
        self.retry.show()

    def _frame(self, img):
        self.watchdog.frame_seen()
        self.preview.setPixmap(QPixmap.fromImage(img).scaled(self.preview.size(), Qt.KeepAspectRatio,
                                                             Qt.SmoothTransformation))

    def _gesture(self, gf):
        if self.worker is not None and not self.cal.done():
            self.cal.feed(gf.pinch_ratio, gf.cursor, time.monotonic())

    def _show_step(self):
        if self.cal.current:
            self.title.setText(TEXTS[self.cal.current][0])
            self.text.setText(TEXTS[self.cal.current][1])

    def _tick(self):
        if self.cal.done():
            self.timer.stop()
            self._stop_worker()
            res = self.cal.result()
            self.bar.set_value(1.0)
            self.title.setText("Done" if res.ok else "Could not calibrate")
            self.text.setText(res.message + (" Apply to use these values (you can still fine-tune them in Settings)."
                                             if res.ok else " Check lighting and keep your hand in view, then try again."))
            self.retry.show()
            self.apply.setVisible(res.ok)
            self._result = res
            return
        self._show_step()
        step_done = self.cal.step / 2
        self.bar.set_value(step_done + self.cal.progress(time.monotonic()) / 2)

    def _apply(self):
        r = self._result
        if r.pinch_on is not None:
            settings.set("pinch_on", r.pinch_on)
        if r.cursor_margin is not None:
            settings.set("cursor_margin", r.cursor_margin)
        settings.set("calibrated", True)
        self.applied = True
        self.accept()

    def done(self, code):
        self.timer.stop()
        self._stop_worker()
        super().done(code)


def run_calibration(parent=None) -> bool:
    """Opens the dialog. Returns True when the user applied the result. Stop any running camera first."""
    dlg = CalibrationDialog(parent)
    dlg.exec()
    return dlg.applied
