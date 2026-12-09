"""Settings page: every value here changes the gesture engine / 3D view immediately (live)."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QHBoxLayout, QLabel, QSlider, QVBoxLayout, QWidget)

from core.settings import LIMITS, settings
from ui.calibration import run_calibration
from ui.learned_dialog import LearnedDialog
from ui import sound
from ui.components import Card, GradientButton, ScrollPage, make_label
from ui.theme import MUTED

STYLE = """
QSlider::groove:horizontal{height:6px;background:#1B2545;border-radius:3px;}
QSlider::sub-page:horizontal{background:#4F8CFF;border-radius:3px;}
QSlider::handle:horizontal{background:#F1F5F9;border:2px solid #4F8CFF;width:16px;height:16px;margin:-6px 0;border-radius:10px;}
QCheckBox{color:#E2E8F0;spacing:10px;font-size:13px;}
QCheckBox::indicator{width:20px;height:20px;border-radius:6px;border:1px solid #5B6B99;background:#0E1428;}
QCheckBox::indicator:checked{background:#4F8CFF;border-color:#4F8CFF;}
QComboBox{background:#0E1428;border:1px solid #5B6B99;border-radius:8px;padding:6px 10px;color:#F1F5F9;min-width:110px;}
QComboBox QAbstractItemView{background:#0E1428;color:#F1F5F9;selection-background-color:#2A3A78;}
"""


class SliderRow(QWidget):
    """Label + slider + current value, bound to one setting."""
    STEPS = 100

    def __init__(self, name, title, help_text, fmt="{:.2f}", low_label="", high_label=""):
        super().__init__()
        self.name, self.fmt = name, fmt
        lo, hi = LIMITS[name]
        self.lo, self.hi = lo, hi
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)
        head = QHBoxLayout()
        head.addWidget(make_label(title, 13, 600))
        head.addStretch(1)
        self.value = make_label("", 12, 600, "#8FB4FF")
        head.addWidget(self.value)
        lay.addLayout(head)
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(0, self.STEPS)
        self.slider.setAccessibleName(title)
        lay.addWidget(self.slider)
        ends = QHBoxLayout()
        ends.addWidget(make_label(low_label, 11, 400, MUTED))
        ends.addStretch(1)
        ends.addWidget(make_label(high_label, 11, 400, MUTED))
        lay.addLayout(ends)
        lay.addWidget(make_label(help_text, 12, 400, MUTED, True))
        self.slider.valueChanged.connect(self._moved)
        self.load()

    def load(self):
        v = getattr(settings, self.name)
        self.slider.blockSignals(True)
        self.slider.setValue(round((v - self.lo) / (self.hi - self.lo) * self.STEPS))
        self.slider.blockSignals(False)
        self.value.setText(self.fmt.format(v))

    def _moved(self, pos):
        settings.set(self.name, self.lo + (self.hi - self.lo) * pos / self.STEPS)
        self.value.setText(self.fmt.format(getattr(settings, self.name)))
        if self.name == "sound_volume":
            sound.play("click")                  # let people hear the new volume


class SettingsPage(ScrollPage):
    def __init__(self, parent=None):
        super().__init__("Settings", parent=parent, subtitle="Tune how the app responds to you. Changes apply instantly.")
        self.setStyleSheet(self.styleSheet() + STYLE)
        self.rows = []
        self.checks = {}

        self.body.addWidget(make_label(
            "Everyone's hands and rooms are different. Settings are saved on this computer - "
            "try them in the Gesture Tutorial or the workspace.", 13, 400, MUTED, True))

        self.body.addWidget(self._card("Gesture settings", [
            SliderRow("pinch_on", "Pinch strictness", "How close thumb and finger must be to count as a pinch. "
                      "Raise it if pinching is hard to trigger; lower it if it triggers by accident.",
                      "{:.2f}", "strict", "easy"),
            SliderRow("cursor_smooth", "Cursor smoothing", "Low = steady but slower cursor. High = fast but shakier.",
                      "{:.2f}", "smooth", "responsive"),
            SliderRow("cursor_margin", "Reach margin", "Lets you reach the screen edges without stretching your arm "
                      "to the edge of the camera image.", "{:.2f}", "full range", "short reach"),
            self._combo("dominant_hand", "Dominant hand", [("Right hand", "right"), ("Left hand", "left")],
                        "Used when both hands are visible. Left-handed users can switch here."),
        ]))
        self.body.addWidget(self._calibration_card())
        self.body.addWidget(self._assistant_card())
        self.body.addWidget(self._card("Rotation", [
            SliderRow("rotate_gain", "Rotation speed", "How far the furniture turns for a given hand turn.",
                      "{:.1f}×", "slow", "fast"),
            SliderRow("rotate_deadzone", "Steadiness filter", "Ignores tiny hand wobble below this many degrees.",
                      "{:.1f}°", "off", "strong"),
            self._check("rotate_reverse", "Reverse rotation direction"),
            self._check("snap_rotation", "Snap rotation to 15° steps"),
        ]))
        self.body.addWidget(self._card("Accessibility", [
            self._check("reduce_motion", "Reduce motion (no fades or animated demos)"),
            self._check("large_ui", "Larger interface text  (applies the next time you start GESTURA)"),
            self._check("high_contrast", "High contrast colours  (applies the next time you start GESTURA)"),
            self._check("dwell_click", "Press buttons by holding the hand cursor on them (no pinch needed)"),
            SliderRow("dwell_seconds", "Hold time for dwell-click", "How long to hold the cursor on a button before it "
                      "is pressed. Longer is safer, shorter is faster.", "{:.1f} s", "quick", "careful"),
            self._combo("break_minutes", "Break reminder", [("Off", 0), ("Every 5 min", 5), ("Every 10 min", 10),
                        ("Every 15 min", 15), ("Every 20 min", 20), ("Every 30 min", 30)],
                        "Holding an arm in the air gets tiring. A gentle reminder appears while hand tracking is on."),
            make_label("Keyboard and mouse always work: Tab and Shift+Tab move between controls, Enter or Space "
                       "presses one. Press F1 for every shortcut.", 12, 400, MUTED, True),
        ]))
        self.body.addWidget(self._card("Sound", [
            self._check("sound_feedback", "Play short sounds when you grab, drop, undo, save or hit something"),
            SliderRow("sound_volume", "Volume", "How loud the sounds are.", "{:.0%}", "quiet", "loud"),
        ]))
        self.body.addWidget(self._card("Workspace and application", [
            self._check("snap_grid", "Snap furniture to a grid while moving"),
            SliderRow("grid_size", "Grid size", "Distance between snap points (room units).", "{:.2f}",
                      "fine", "coarse"),
            self._check("avoid_overlap", "Stop furniture from overlapping other furniture or going through walls"),
            self._check("show_hints", "Show helper hints in the workspace"),
            self._check("show_welcome", "Show the welcome screen when the app starts"),
        ]))
        reset = GradientButton("Reset all to defaults", primary=False, height=38)
        reset.clicked.connect(self._reset)
        self.body.addWidget(reset, 0, Qt.AlignLeft)
        self.body.addStretch(1)

    def _calibration_card(self):
        card = Card(radius=16, hover_glow=False)
        lay = QVBoxLayout(card)
        lay.setContentsMargins(22, 18, 22, 20)
        lay.setSpacing(10)
        lay.addWidget(make_label("Calibration", 16, 700))
        lay.addWidget(make_label("A 20-second routine that measures how you pinch and how far you comfortably reach, "
                                 "then sets pinch strictness and reach margin for you.", 12, 400, MUTED, True))
        self.cal_status = make_label("", 12, 600, "#8FB4FF")
        btn = GradientButton("Calibrate now", height=38)
        btn.clicked.connect(self._calibrate)
        lay.addWidget(self.cal_status)
        lay.addWidget(btn, 0, Qt.AlignLeft)
        return card

    def _assistant_card(self):
        card = self._card("Intelligent assistance", [
            make_label("While hand tracking is on, GESTURA learns how you use gestures and adapts to you. It only "
                       "changes interaction settings, never your design. Every change is announced with the reason "
                       "and an Undo button; if you undo a change or set a value yourself, it stops adjusting that "
                       "setting.", 12, 400, MUTED, True),
            self._check("adaptive_pinch", "Tune pinch strictness to my hand while I work"),
            self._check("adaptive_smoothing", "Steady the cursor when my arm seems tired"),
            self._check("wellbeing_tips", "Suggest a break or help when I seem tired or stuck"),
            self._check("adaptive_hints", "Fade hints for gestures I have mastered"),
        ])
        btn = GradientButton("See what GESTURA has learned", primary=False, height=38)
        btn.clicked.connect(lambda: LearnedDialog(self).exec())
        card.layout().addWidget(btn, 0, Qt.AlignLeft)
        return card

    def _calibrate(self):
        if run_calibration(self):
            self.refresh()

    def _card(self, title, widgets):
        card = Card(radius=16, hover_glow=False)
        lay = QVBoxLayout(card)
        lay.setContentsMargins(22, 18, 22, 20)
        lay.setSpacing(16)
        lay.addWidget(make_label(title, 16, 700))
        for w in widgets:
            lay.addWidget(w)
            if isinstance(w, SliderRow):
                self.rows.append(w)
        return card

    def _check(self, name, text):
        box = QCheckBox(text)
        box.setChecked(getattr(settings, name))
        box.toggled.connect(lambda v, n=name: settings.set(n, v))
        self.checks[name] = box
        return box

    def _combo(self, name, title, options, help_text):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)
        row = QHBoxLayout()
        row.addWidget(make_label(title, 13, 600))
        row.addStretch(1)
        combo = QComboBox()
        combo.setAccessibleName(title)
        for label, value in options:
            combo.addItem(label, value)
        combo.setCurrentIndex(max(0, combo.findData(getattr(settings, name))))
        combo.currentIndexChanged.connect(lambda _i, n=name, c=combo: settings.set(n, c.currentData()))
        row.addWidget(combo)
        lay.addLayout(row)
        lay.addWidget(make_label(help_text, 12, 400, MUTED, True))
        w.combo, w.setting = combo, name
        self.checks[name] = combo
        return w

    def refresh(self):
        self.cal_status.setText("Calibrated" if settings.calibrated else "Not calibrated yet")
        for r in self.rows:
            r.load()
        for name, w in self.checks.items():
            w.blockSignals(True)
            if isinstance(w, QCheckBox):
                w.setChecked(getattr(settings, name))
            else:
                w.setCurrentIndex(max(0, w.findData(getattr(settings, name))))
            w.blockSignals(False)

    def _reset(self):
        from PySide6.QtWidgets import QMessageBox
        box = QMessageBox(self.window())
        box.setIcon(QMessageBox.Question)
        box.setWindowTitle("Reset settings?")
        box.setText("Reset every setting to its default?")
        box.setInformativeText("Your projects are not affected.")
        yes = box.addButton("Reset settings", QMessageBox.DestructiveRole)
        keep = box.addButton("Keep my settings", QMessageBox.RejectRole)
        box.setDefaultButton(keep)
        box.setEscapeButton(keep)
        box.exec()
        if box.clickedButton() is yes:
            settings.reset()
            self.refresh()
