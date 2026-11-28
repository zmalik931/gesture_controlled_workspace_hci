"""'New Design' flow: choose a room type. Starting the 3D workspace is a hook (see core/workspace.py)."""
from PySide6.QtCore import Signal
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QVBoxLayout

from ui.art import scene_factory
from ui.components import Card, GradientButton, RoundedImage, ScrollPage, make_label
from ui.theme import ELECTRIC, MUTED

ROOMS = [
    ("Living Room", "living", "Furnish a spacious lounge."),
    ("Bedroom", "bedroom", "Design a calm, comfortable bedroom."),
    ("Office", "office", "Arrange a focused workspace."),
    ("Blank Room", "blueprint", "Start from an empty room."),
]


class RoomSelectionPage(ScrollPage):
    room_chosen = Signal(str)

    def __init__(self, parent=None):
        super().__init__("Choose a Room", parent=parent, subtitle="Step 1 of 2 - pick a room, then arrange furniture in 3D.")
        back = GradientButton("← Back to Dashboard", primary=False, height=36)
        back.clicked.connect(lambda: self.navigate.emit("dashboard"))
        row = QHBoxLayout()
        row.addWidget(back)
        row.addStretch(1)
        self.body.addLayout(row)
        self.body.addWidget(make_label("Pick the type of room you want to design.", 14, 400, MUTED))
        grid = QGridLayout()
        grid.setSpacing(20)
        for i, (name, scene, desc) in enumerate(ROOMS):
            card = Card(clickable=True, radius=18)
            lay = QVBoxLayout(card)
            lay.setContentsMargins(12, 12, 12, 16)
            lay.setSpacing(8)
            img = RoundedImage(scene_factory(scene), 12)
            img.setFixedHeight(170)
            lay.addWidget(img)
            t = make_label(name, 16, 700); t.setContentsMargins(6, 4, 6, 0)
            d = make_label(desc, 12, 400, MUTED, True); d.setContentsMargins(6, 0, 6, 0)
            lay.addWidget(t)
            lay.addWidget(d)
            card.clicked.connect(lambda n=name: self.room_chosen.emit(n))
            grid.addWidget(card, i // 2, i % 2)
        self.body.addLayout(grid)
        self.body.addStretch(1)
