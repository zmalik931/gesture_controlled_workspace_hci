"""'New Design' flow: choose a room type. Starting the 3D workspace is a hook (see core/workspace.py)."""
from PySide6.QtCore import Signal
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QVBoxLayout

from ui.art import scene_factory
from ui.components import Card, GradientButton, RoundedImage, ScrollPage, make_label

ROOMS = [
    ("Living Room", "living", "Furnish a spacious lounge."),
    ("Bedroom", "bedroom", "Design a calm, comfortable bedroom."),
    ("Office", "office", "Arrange a focused workspace."),
    ("Blank Room", "blueprint", "Start from an empty room."),
]


class RoomSelectionPage(ScrollPage):
    room_chosen = Signal(str)

    def __init__(self, parent=None):
        super().__init__("Choose a Room", parent=parent)
        back = GradientButton("Dashboard", primary=False, height=42, icon="left")
        back.clicked.connect(lambda: self.navigate.emit("dashboard"))
        row = QHBoxLayout()
        row.addWidget(back)
        row.addStretch(1)
        self.body.addLayout(row)
        grid = QGridLayout()
        grid.setSpacing(20)
        for i, (name, scene, desc) in enumerate(ROOMS):
            card = Card(clickable=True, radius=18)
            lay = QVBoxLayout(card)
            lay.setContentsMargins(18, 18, 18, 18)
            lay.setSpacing(12)
            img = RoundedImage(scene_factory(scene), 12)
            img.setFixedHeight(178)
            lay.addWidget(img)
            t = make_label(name, 17, 700); t.setContentsMargins(4, 0, 4, 0)
            lay.addWidget(t)
            card.setToolTip(desc)
            card.setAccessibleName(f"{name}. {desc}")
            card.clicked.connect(lambda n=name: self.room_chosen.emit(n))
            grid.addWidget(card, i // 2, i % 2)
        self.body.addLayout(grid)
        self.body.addStretch(1)
