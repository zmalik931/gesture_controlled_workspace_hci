"""'What GESTURA has learned' - transparency and control over the adaptive assistant.

Shows, in plain words, everything stored in profile.json and every change the assistant made (with the reason),
and lets the user erase it all. Nothing is learned in secret: this screen is the whole profile."""
from datetime import datetime

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QFrame, QHBoxLayout, QMessageBox, QScrollArea, QVBoxLayout, QWidget

from core.profile import GESTURE_NAMES, profile
from ui.components import GradientButton, make_label
from ui.theme import MUTED


class LearnedDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("What GESTURA has learned - GESTURA")
        self.setModal(True)
        self.resize(680, 600)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 20, 24, 20)
        outer.setSpacing(12)
        outer.addWidget(make_label("What GESTURA has learned about you", 22, 700))
        outer.addWidget(make_label(
            "This is everything the adaptive assistant keeps. It is stored only on this computer (profile.json), "
            "contains numbers and counts - never camera images - and you can erase it at any time.",
            13, 400, MUTED, True))
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        inner = QWidget()
        inner.setObjectName("Inner")
        self.lay = QVBoxLayout(inner)
        self.lay.setContentsMargins(0, 0, 8, 0)
        self.lay.setSpacing(8)
        scroll.setWidget(inner)
        outer.addWidget(scroll, 1)

        row = QHBoxLayout()
        reset = GradientButton("Erase what was learned", primary=False, height=42, danger=True)
        reset.clicked.connect(self._reset)
        close = GradientButton("Close", height=42)
        close.clicked.connect(self.accept)
        row.addWidget(reset)
        row.addStretch(1)
        row.addWidget(close)
        outer.addLayout(row)
        self._fill()
        close.setFocus()

    def _heading(self, text):
        lbl = make_label(text, 16, 700, "#C4B5FD")
        lbl.setContentsMargins(0, 10, 0, 2)
        self.lay.addWidget(lbl)

    def _fill(self):
        while self.lay.count():
            item = self.lay.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        lines = profile.summary()
        self._heading("Your profile")
        for line in lines[:2]:
            self.lay.addWidget(make_label(line, 13, 400, wrap=True))
        self._heading("Gestures (hints fade once a gesture is mastered)")
        for name, line in zip(GESTURE_NAMES, lines[2:2 + len(GESTURE_NAMES)]):
            rec = profile.data["gestures"][name]
            extra = f"   ·   confidence {round(profile.mastery(name) * 100)}%" if rec["ok"] + rec["fail"] else ""
            self.lay.addWidget(make_label(line + extra, 13, 400, wrap=True))
        self._heading("Arm fatigue")
        self.lay.addWidget(make_label(lines[-1], 13, 400, wrap=True))
        self._heading("Changes the assistant made, and why")
        log = profile.data["log"]
        if not log:
            self.lay.addWidget(make_label("None yet. Changes appear here and in the workspace, always with an "
                                          "Undo button.", 13, 400, MUTED, True))
        for entry in reversed(log[-15:]):
            when = datetime.fromtimestamp(entry.get("time", 0)).strftime("%d %b %H:%M")
            self.lay.addWidget(make_label(f"{when}   {entry['text']}", 13, 400, MUTED, True))
        self.lay.addStretch(1)

    def _reset(self):
        ans = QMessageBox.question(self, "Erase what was learned?",
                                   "GESTURA will forget your pinch, gesture progress and fatigue pattern, and start "
                                   "learning again from scratch. Your settings and designs are not affected.")
        if ans == QMessageBox.Yes:
            profile.reset()
            self._fill()
