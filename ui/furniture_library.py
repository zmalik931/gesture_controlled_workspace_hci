"""Furniture Library: cards for every item in the built-in catalog, with a live preview and an Add button."""
from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from core.furniture_catalog import CATALOG, half_extents
from ui.components import Card, FlowGrid, GradientButton, ScrollPage, make_label
from ui.furniture_preview import draw_item
from ui.theme import MUTED


class PreviewBox(QWidget):
    def __init__(self, kind, parent=None):
        super().__init__(parent)
        self.kind = kind
        self.setFixedHeight(140)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 12))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 12, 12)
        draw_item(p, QRectF(self.rect()).adjusted(8, 8, -8, -8), self.kind)


class FurnitureLibraryPage(ScrollPage):
    add_requested = Signal(str)

    def __init__(self, parent=None):
        super().__init__("Furniture Library", show_search=True, parent=parent,
                         search_placeholder="Search furniture...")
        self.category = "All"
        self.header.search.textChanged.connect(lambda _t: self._rebuild())
        self.status = make_label("", 13, 600, "#34D399", True)
        self.status.hide()
        self.body.addWidget(self.status)
        self.chip_row = QHBoxLayout()
        self.chip_row.setSpacing(8)
        self.chips = {}
        for cat in ["All"] + sorted({i["category"] for i in CATALOG.values()}):
            b = GradientButton(cat, primary=False, height=42)
            b.setAccessibleName(f"Show {cat} furniture")
            b.clicked.connect(lambda _=False, c=cat: self._set_category(c))
            self.chips[cat] = b
            self.chip_row.addWidget(b)
        self.chip_row.addStretch(1)
        self.body.addLayout(self.chip_row)
        self.grid = FlowGrid(min_item=230, spacing=20)
        self.body.addWidget(self.grid)
        self.empty = make_label("Nothing matches your search.", 14, 400, MUTED)
        self.body.addWidget(self.empty)
        self.body.addStretch(1)
        self._rebuild()

    def refresh(self):
        self.status.setText("")
        self.status.hide()
        self._rebuild()

    def flash(self, text):
        self.status.setText(text)
        self.status.setVisible(bool(text))

    def _set_category(self, cat):
        self.category = cat
        self._rebuild()

    def _rebuild(self):
        for c, b in self.chips.items():
            b.primary = c == self.category
            b.update()
        query = self.header.search.edit.text().strip().lower()
        cards = []
        for kind, info in CATALOG.items():
            if self.category != "All" and info["category"] != self.category:
                continue
            if query and query not in info["label"].lower() and query not in info["category"].lower():
                continue
            cards.append(self._card(kind, info))
        self.grid.set_widgets(cards)
        self.empty.setVisible(not cards)

    def _card(self, kind, info):
        hx, h, hz = half_extents(kind)
        card = Card(radius=16, hover_glow=False)
        lay = QVBoxLayout(card)
        lay.setContentsMargins(16, 16, 16, 14)
        lay.setSpacing(6)
        lay.addWidget(PreviewBox(kind))
        lay.addWidget(make_label(info["label"], 16, 700))
        size = make_label(f"W {2 * hx:.1f}   D {2 * hz:.1f}   H {h:.1f}", 13, 500, MUTED)
        size.setToolTip("Width, depth and height in room units")
        lay.addWidget(size)
        card.setToolTip(f"{info['blurb']}  ({info['category']})")
        btn = GradientButton("Add to room", height=42)
        btn.setAccessibleDescription(f"{info['label']}: {info['blurb']}")
        btn.clicked.connect(lambda _=False, k=kind: self.add_requested.emit(k))
        lay.addWidget(btn)
        return card
