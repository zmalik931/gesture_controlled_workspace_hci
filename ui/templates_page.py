"""Room Templates: ready-made layouts shown as plan views; one click opens them in the 3D workspace."""
from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QVBoxLayout, QWidget

from core.templates import TEMPLATES, build
from ui.components import Card, FlowGrid, GradientButton, ScrollPage, make_label
from ui.furniture_preview import draw_topdown
from ui.theme import MUTED


class PlanBox(QWidget):
    def __init__(self, template, parent=None):
        super().__init__(parent)
        self.items = build(template).items
        self.setFixedHeight(190)
        self.setToolTip("Plan view. The white dot on each piece shows which way it faces.")

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 12))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 12, 12)
        draw_topdown(p, QRectF(self.rect()).adjusted(10, 10, -10, -10), self.items)


class TemplatesPage(ScrollPage):
    template_chosen = Signal(object)

    def __init__(self, parent=None):
        super().__init__("Room Templates", parent=parent)
        grid = FlowGrid(min_item=300, spacing=20)
        grid.set_widgets([self._card(t) for t in TEMPLATES])
        self.body.addWidget(grid)
        self.body.addStretch(1)

    def _card(self, t):
        card = Card(radius=16, hover_glow=False)
        lay = QVBoxLayout(card)
        lay.setContentsMargins(16, 16, 16, 14)
        lay.setSpacing(8)
        lay.addWidget(PlanBox(t))
        lay.addWidget(make_label(t["name"], 16, 700))
        chip = make_label(f"{t['room']}  ·  {len(t['items'])} items", 13, 500, MUTED)
        lay.addWidget(chip)
        card.setToolTip(t["blurb"])
        btn = GradientButton("Use this template", height=42)
        btn.setAccessibleDescription(f"{t['name']}: {t['blurb']}")
        btn.clicked.connect(lambda _=False, tt=t: self.template_chosen.emit(tt))
        lay.addWidget(btn)
        return card
