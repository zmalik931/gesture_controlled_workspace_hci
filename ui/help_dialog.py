"""Help dialog (F1 or the ? button on every page): gestures, keyboard shortcuts, fixes for common problems.

Heuristic 10 (help and documentation): short, task-based, searchable by scanning, always one key away."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QFrame, QHBoxLayout, QScrollArea, QVBoxLayout, QWidget

from core.app_info import APP_NAME, APP_VERSION
from core.gestures import GESTURES
from ui.components import GradientButton, IconBadge, make_label
from ui.theme import MUTED

SHORTCUTS = [
    ("Alt + 1 … 7", "Go to Dashboard, My Projects, Templates, Library, Tutorial, Study, Settings"),
    ("F1", "Open this help"),
    ("Ctrl + F  or  /", "Jump to the search box"),
    ("Tab / Shift + Tab", "Move between buttons (a yellow outline shows where you are)"),
    ("Enter or Space", "Press the highlighted button"),
    ("Ctrl + S", "Save the design (in the workspace)"),
    ("Ctrl + Z / Ctrl + Y", "Undo / redo"),
    ("N  /  Shift + N", "Select the next / previous piece of furniture"),
    ("Shift + arrow keys", "Move the selected furniture"),
    ("R  /  Shift + R", "Rotate the selected furniture 15° right / left"),
    ("[   and   ]", "Make the selected furniture smaller / bigger"),
    ("Delete", "Remove the selected furniture (Ctrl + Z brings it back)"),
    ("Arrow keys, + and −", "Turn the camera around the room, zoom in and out"),
    ("Esc", "Deselect, or close a pop-up panel"),
]

MOUSE = [
    ("Click", "Select a piece of furniture, or press a button"),
    ("Drag a piece", "Move it across the floor (it stops at walls and other furniture)"),
    ("Mouse wheel", "Resize the selected piece (or zoom when nothing is selected)"),
    ("Round handle", "Drag it left or right to rotate the selected piece, or click the 15° buttons beside it"),
    ("Right-drag", "Rotate the selected piece"),
    ("Drag empty space", "Turn the camera around the room"),
]

CAMERA_FIXES = [
    ("Hand is not detected", "Face a window or lamp, not a bright window behind you. Keep your hand 40-80 cm from "
                             "the camera with your palm facing it."),
    ("The camera does not start", "Close other apps that use the webcam (Teams, Zoom). The mouse and keyboard "
                                  "still do everything."),
    ("Tracking cuts out", "Check the lighting and keep your whole hand inside the picture. Brief drop-outs are "
                          "ignored, so a held piece will not fall."),
]

INTERACTION_FIXES = [
    ("Pinching is hard (or happens by accident)", "GESTURA adjusts this for you as you work. You can also run "
                                                  "Settings → Calibration, or change Pinch sensitivity."),
    ("A card says GESTURA adapted to me", "The assistant changed a setting and says why. Press Undo if you prefer "
                                          "the old value - it will not change that setting again this session."),
    ("The cursor shakes", "Lower Cursor smoothing in Settings, or turn on Snap to grid."),
    ("My arm gets tired", "Rest your elbow on the desk, use dwell-click, or switch to the mouse at any time. "
                          "Break reminders are in Settings."),
    ("A piece will not move", "Something (a wall or other furniture) is in the way. Move it away first, or turn "
                              "off the overlap protection in Settings."),
]


class HelpDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Help - GESTURA")
        self.setModal(True)
        self.resize(900, 700)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(32, 26, 32, 24)
        outer.setSpacing(12)
        outer.addWidget(make_label("Help", 24, 700))
        outer.addWidget(make_label("Everything you can do with your hands can also be done with the mouse and "
                                   "keyboard.", 13, 400, MUTED, True))
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        inner = QWidget()
        inner.setObjectName("Inner")
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(0, 0, 8, 0)
        lay.setSpacing(10)

        lay.addWidget(self._heading("Gesture controls"))
        for g in GESTURES:
            row = QHBoxLayout()
            row.setSpacing(14)
            row.addWidget(IconBadge(g["icon"], 48), 0, Qt.AlignTop)
            col = QVBoxLayout()
            col.setSpacing(1)
            col.addWidget(make_label(f"{g['title']} - {g['short'].lower()}", 14, 600))
            col.addWidget(make_label(g["detail"], 13, 400, MUTED, True))
            row.addLayout(col, 1)
            lay.addLayout(row)
        extra = QHBoxLayout()
        extra.setSpacing(14)
        extra.addWidget(IconBadge("hand", 44), 0, Qt.AlignTop)
        col = QVBoxLayout()
        col.setSpacing(1)
        col.addWidget(make_label("Closed fist, held for 1 second - pause or resume", 14, 600))
        col.addWidget(make_label("Pauses gestures so you can rest or move without changing anything. "
                                 "Hold the fist again to resume.", 13, 400, MUTED, True))
        extra.addLayout(col, 1)
        lay.addLayout(extra)

        lay.addWidget(self._heading("Mouse controls"))
        for keys, what in MOUSE:
            row = QHBoxLayout()
            row.setSpacing(14)
            k = make_label(keys, 13, 700, "#F0B8FF")
            k.setFixedWidth(230)
            row.addWidget(k, 0, Qt.AlignTop)
            row.addWidget(make_label(what, 13, 400, MUTED, True), 1)
            lay.addLayout(row)

        lay.addWidget(self._heading("Keyboard shortcuts"))
        for keys, what in SHORTCUTS:
            row = QHBoxLayout()
            row.setSpacing(14)
            k = make_label(keys, 13, 700, "#F0B8FF")
            k.setFixedWidth(230)
            row.addWidget(k, 0, Qt.AlignTop)
            row.addWidget(make_label(what, 13, 400, MUTED, True), 1)
            lay.addLayout(row)

        lay.addWidget(self._heading("Camera troubleshooting"))
        for title, fix in CAMERA_FIXES:
            lay.addWidget(make_label(title, 14, 600))
            lay.addWidget(make_label(fix, 13, 400, MUTED, True))
        lay.addWidget(self._heading("Common interaction problems"))
        for title, fix in INTERACTION_FIXES:
            lay.addWidget(make_label(title, 14, 600))
            lay.addWidget(make_label(fix, 13, 400, MUTED, True))

        lay.addWidget(self._heading("Privacy"))
        lay.addWidget(make_label("The camera is used only while hand tracking is on. Frames are processed on this "
                                 "computer, are never saved and never leave it. Study results are saved only in the "
                                 "study_logs folder next to the app. The adaptive assistant keeps only numbers and counts in profile.json "
                                 "(see Settings → Intelligent assistance → See what GESTURA has learned), and you can "
                                 "erase them at any time.", 13, 400, MUTED, True))
        lay.addWidget(make_label(f"{APP_NAME} version {APP_VERSION}", 13, 400, MUTED))
        lay.addStretch(1)
        scroll.setWidget(inner)
        outer.addWidget(scroll, 1)

        close = GradientButton("Close", height=42)
        close.clicked.connect(self.accept)
        outer.addWidget(close, 0, Qt.AlignRight)
        close.setFocus()

    @staticmethod
    def _heading(text):
        lbl = make_label(text, 17, 700, "#EBD3FF")
        lbl.setContentsMargins(0, 10, 0, 2)
        return lbl
