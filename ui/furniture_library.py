"""Furniture Library: cards for every item in the built-in catalog, with a live preview and an Add button."""
from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QVBoxLayout, QWidget

from core.furniture_catalog import CATALOG, half_extents
from ui.components import Card, FlowGrid, GradientButton, ScrollPage, make_label
from ui.furniture_preview import draw_item
from ui.theme import MUTED

CHIP = ("QPushButton{background:rgba(79,140,255,%d);border:1px solid %s;color:#E2E8F0;border-radius:14px;"
        "padding:5px 14px;font-weight:600;}QPushButton:hover{border-color:#4F8CFF;}"
        "QPushButton:focus{border:2px solid #FACC15;}")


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
                         subtitle="Browse the built-in pieces, then add one to a room.",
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
            b = QPushButton(cat)
            b.setCursor(Qt.PointingHandCursor)
            b.setFocusPolicy(Qt.TabFocus)
            b.setMinimumHeight(40)
            b.setAccessibleName(f"Show {cat} furniture")
            b.clicked.connect(lambda _=False, c=cat: self._set_category(c))
            self.chips[cat] = b
            self.chip_row.addWidget(b)
        self.chip_row.addStretch(1)
        self.body.addLayout(self.chip_row)
        self.grid = FlowGrid(min_item=230, spacing=16)
        self.body.addWidget(self.grid)
        self.empty = make_label("Nothing matches your search.", 14, 400, MUTED)
        self.body.addWidget(self.empty)
        self.body.addWidget(make_label("Importing your own 3D model files (.obj, .glb) is not implemented yet - these "
                                       "are the built-in pieces.", 12, 400, MUTED, True))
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
            b.setStyleSheet(CHIP % ((90, "#4F8CFF") if c == self.category else (22, "#5B6B99")))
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
        lay.setContentsMargins(14, 14, 14, 14)
        lay.setSpacing(6)
        lay.addWidget(PreviewBox(kind))
        lay.addWidget(make_label(info["label"], 15, 700))
        lay.addWidget(make_label(info["category"], 11, 600, "#C4B5FD"))
        lay.addWidget(make_label(info["blurb"], 12, 400, MUTED, True))
        lay.addWidget(make_label(f"{2 * hx:.1f} × {2 * hz:.1f} × {h:.1f}  (W × D × H, room units)",
                                 12, 400, MUTED, True))
        btn = GradientButton("Add to room", height=36)
        btn.clicked.connect(lambda _=False, k=kind: self.add_requested.emit(k))
        lay.addWidget(btn)
        return card
