"""Settings page: every value here changes the gesture engine / 3D view immediately (live)."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QHBoxLayout, QSlider, QVBoxLayout, QWidget)

from core.settings import LIMITS, settings
from ui.calibration import run_calibration
from ui.learned_dialog import LearnedDialog
from ui import sound
from ui.components import Card, GradientButton, ScrollPage, make_label
from ui.theme import MUTED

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
        lay.setSpacing(6)
        head = QHBoxLayout()
        head.addWidget(make_label(title, 14, 600))
        head.addStretch(1)
        self.value = make_label("", 14, 600, "#DDB3FF")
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
        self.setToolTip(help_text)                   # the ends of the slider explain it; details on hover
        self.slider.setAccessibleDescription(help_text)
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
        super().__init__("Settings", parent=parent, subtitle="Changes are saved instantly. Hover over a setting for details.")
        self.rows = []
        self.checks = {}

        gestures = self._card("Gestures", [
            SliderRow("pinch_on", "Pinch sensitivity", "How close thumb and finger must be to count as a pinch. "
                      "Raise it if pinching is hard to trigger; lower it if it triggers by accident.",
                      "{:.2f}", "low", "high"),
            SliderRow("cursor_smooth", "Cursor smoothing", "Low = steady but slower cursor. High = fast but shakier.",
                      "{:.2f}", "smooth", "responsive"),
            SliderRow("cursor_margin", "Reach margin", "Lets you reach the screen edges without stretching your arm "
                      "to the edge of the camera image.", "{:.2f}", "full range", "short reach"),
            self._combo("dominant_hand", "Dominant hand", [("Right hand", "right"), ("Left hand", "left")],
                        "Used when both hands are visible. Left-handed users can switch here."),
        ])
        rotation = self._card("Rotation", [
            SliderRow("rotate_gain", "Rotation speed", "How far the furniture turns for a given hand turn.",
                      "{:.1f}×", "slow", "fast"),
            SliderRow("rotate_deadzone", "Steadiness filter", "Ignores tiny hand wobble below this many degrees.",
                      "{:.1f}°", "off", "strong"),
            self._check("rotate_reverse", "Reverse direction"),
            self._check("snap_rotation", "Snap to 15° steps"),
        ])
        vision = self._card("Display", [
            self._check("reduce_motion", "Reduce motion", "No fades, growing buttons or animated demos"),
            self._check("large_ui", "Larger text (after restart)", "Applies the next time you start GESTURA"),
            self._check("high_contrast", "High contrast (after restart)", "Applies the next time you start GESTURA"),
        ])
        comfort = self._card("Comfort", [
            self._check("dwell_click", "Press buttons by holding the cursor",
                        "Hold the hand cursor on a button to press it - no pinch needed"),
            SliderRow("dwell_seconds", "Hold time", "How long to hold the cursor on a button before it "
                      "is pressed. Longer is safer, shorter is faster.", "{:.1f} s", "quick", "careful"),
            self._combo("break_minutes", "Break reminder", [("Off", 0), ("Every 5 min", 5), ("Every 10 min", 10),
                        ("Every 15 min", 15), ("Every 20 min", 20), ("Every 30 min", 30)],
                        "Holding an arm in the air gets tiring. A gentle reminder appears while hand tracking is on."),
        ])
        sounds = self._card("Sound", [
            self._check("sound_feedback", "Play sounds", "Short sounds when you grab, drop, undo, save or hit something"),
            SliderRow("sound_volume", "Volume", "How loud the sounds are.", "{:.0%}", "quiet", "loud"),
        ])
        room = self._card("3D room", [
            self._check("snap_grid", "Snap furniture to a grid"),
            SliderRow("grid_size", "Grid size", "Distance between snap points (room units).", "{:.2f}",
                      "fine", "coarse"),
            self._check("avoid_overlap", "Keep furniture from overlapping",
                        "Furniture stops at walls and at other furniture"),
        ])
        app = self._card("Application", [
            self._check("show_hints", "Show hints in the workspace"),
            self._check("show_welcome", "Show the welcome screen at start"),
            self._check("autosave", "Autosave saved projects every minute",
                        "A project you have saved once is saved again every minute while it changes"),
        ])

        # one topic at a time: tabs on top, at most two columns of cards below
        groups = [("Gestures", [gestures], [self._calibration_card(), rotation]),
                  ("Assistance", [self._assistant_card()], []),
                  ("Accessibility", [vision], [comfort]),
                  ("Sound", [sounds], []),
                  ("Workspace", [room], [app])]
        self.tabs, self.tab_pages = {}, {}
        bar = QHBoxLayout()
        bar.setSpacing(8)
        self.body.addLayout(bar)
        for name, left, right in groups:
            tab = GradientButton(name, primary=False, height=42)
            tab.clicked.connect(lambda _=False, n=name: self.show_tab(n))
            bar.addWidget(tab)
            page = QWidget()
            row = QHBoxLayout(page)
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(20)
            for cards in (left, right):
                col = QVBoxLayout()
                col.setSpacing(20)
                for card in cards:
                    col.addWidget(card)
                col.addStretch(1)
                row.addLayout(col, 1)
            self.tabs[name], self.tab_pages[name] = tab, page
            self.body.addWidget(page)
        bar.addStretch(1)
        reset = GradientButton("Reset all", primary=False, height=42)
        reset.setToolTip("Reset every setting to its default")
        reset.clicked.connect(self._reset)
        bar.addWidget(reset)
        self.show_tab("Gestures")
        self.body.addStretch(1)

    def show_tab(self, name):
        for key, page in self.tab_pages.items():
            page.setVisible(key == name)
            self.tabs[key].primary = key == name
            self.tabs[key].update()
        self.scroll.verticalScrollBar().setValue(0)

    def _calibration_card(self):
        card = Card(radius=16, hover_glow=False)
        lay = QVBoxLayout(card)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(10)
        lay.addWidget(make_label("Calibration", 16, 700))
        lay.addWidget(make_label("Fit pinch and reach to your hand in 20 seconds.", 13, 400, MUTED, True))
        self.cal_status = make_label("", 13, 600, "#DDB3FF")
        btn = GradientButton("Calibrate now", height=42)
        btn.clicked.connect(self._calibrate)
        lay.addWidget(self.cal_status)
        lay.addWidget(btn, 0, Qt.AlignLeft)
        return card

    def _assistant_card(self):
        card = self._card("Adaptive assistant", [
            make_label("GESTURA adapts to your hand while tracking is on. It never changes your design, and you can "
                       "undo every change.", 13, 400, MUTED, True),
            self._check("adaptive_pinch", "Tune pinch to my hand"),
            self._check("adaptive_smoothing", "Steady the cursor when my arm is tired"),
            self._check("wellbeing_tips", "Suggest breaks and help"),
            self._check("calm_mode", "Ease up when I seem stuck",
                        "After repeated misses or blocked moves, grabbing is made easier for one minute. "
                        "Decided from how you use gestures - never from your face."),
            self._check("adaptive_hints", "Hide hints for gestures I know"),
        ])
        btn = GradientButton("See what GESTURA has learned", primary=False, height=42)
        btn.clicked.connect(lambda: LearnedDialog(self).exec())
        card.layout().addWidget(btn, 0, Qt.AlignLeft)
        return card

    def _calibrate(self):
        if run_calibration(self):
            self.refresh()

    def _card(self, title, widgets):
        card = Card(radius=16, hover_glow=False)
        lay = QVBoxLayout(card)
        lay.setContentsMargins(24, 20, 24, 22)
        lay.setSpacing(18)
        lay.addWidget(make_label(title, 16, 700))
        for w in widgets:
            lay.addWidget(w)
            if isinstance(w, SliderRow):
                self.rows.append(w)
        return card

    def _check(self, name, text, details=""):
        box = QCheckBox(text)
        box.setToolTip(details)
        box.setAccessibleDescription(details)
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
        row.addWidget(make_label(title, 14, 600))
        row.addStretch(1)
        combo = QComboBox()
        combo.setAccessibleName(title)
        for label, value in options:
            combo.addItem(label, value)
        combo.setCurrentIndex(max(0, combo.findData(getattr(settings, name))))
        combo.currentIndexChanged.connect(lambda _i, n=name, c=combo: settings.set(n, c.currentData()))
        row.addWidget(combo)
        lay.addLayout(row)
        w.setToolTip(help_text)
        combo.setAccessibleDescription(help_text)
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
