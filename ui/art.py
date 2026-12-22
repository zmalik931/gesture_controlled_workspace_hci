"""Procedural interior illustrations used when no image files are supplied.

To use real renders instead, drop files into  assets/images/  :
    hero_living_room.png   (dashboard hero, ~1100x600 recommended)
They are picked up automatically; nothing else needs to change.
"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QColor, QLinearGradient, QPainter, QPen, QPixmap,
                           QPolygonF, QRadialGradient)

ASSETS = Path(__file__).resolve().parent.parent / "assets" / "images"


def _g(x0, y0, x1, y1, *stops):
    g = QLinearGradient(x0, y0, x1, y1)
    for pos, col in stops:
        g.setColorAt(pos, QColor(col))
    return g


def _glow(p, x, y, r, color=(255, 170, 225), a=120):
    g = QRadialGradient(QPointF(x, y), r)
    g.setColorAt(0, QColor(color[0], color[1], color[2], a))
    g.setColorAt(1, QColor(color[0], color[1], color[2], 0))
    p.setPen(Qt.NoPen)
    p.setBrush(g)
    p.drawEllipse(QPointF(x, y), r, r)


def _room_base(p, w, h, wall, floor, ratio=0.6):
    hy = h * ratio
    p.fillRect(QRectF(0, 0, w, hy), _g(0, 0, 0, hy, (0, wall[0]), (1, wall[1])))
    p.fillRect(QRectF(0, hy, w, h - hy), _g(0, hy, 0, h, (0, floor[0]), (1, floor[1])))
    p.setPen(QPen(QColor(0, 0, 0, 38), max(1.0, w / 700)))
    for i in range(-12, 13):
        p.drawLine(QPointF(w / 2 + i * w / 30, hy), QPointF(w / 2 + i * w / 8, h))
    for k in range(1, 6):
        y = hy + (h - hy) * (k / 6) ** 1.7
        p.drawLine(QPointF(0, y), QPointF(w, y))
    p.fillRect(QRectF(0, hy - h * 0.018, w, h * 0.018), QColor(210, 160, 255, 90))
    return hy


def _vignette(p, w, h):
    p.fillRect(QRectF(0, 0, w, h), QColor(190, 90, 255, 14))
    g = QRadialGradient(QPointF(w / 2, h / 2), max(w, h) * 0.75)
    g.setColorAt(0.55, QColor(0, 0, 0, 0))
    g.setColorAt(1, QColor(0, 0, 0, 95))
    p.setPen(Qt.NoPen)
    p.setBrush(g)
    p.drawRect(QRectF(0, 0, w, h))


def _window(p, x, y, w, h):
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#A884CF"))
    p.drawRoundedRect(QRectF(x - 6, y - 6, w + 12, h + 12), 6, 6)
    p.setBrush(_g(x, y, x, y + h, (0, "#3B1F78"), (1, "#E58AC8")))
    p.drawRect(QRectF(x, y, w, h))
    p.setPen(QPen(QColor("#A884CF"), 4))
    p.drawLine(QPointF(x + w / 2, y), QPointF(x + w / 2, y + h))
    p.drawLine(QPointF(x, y + h / 2), QPointF(x + w, y + h / 2))


def _sofa(p, x, y, w, h, col="#C3A0E6"):
    c = QColor(col)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(0, 0, 0, 70)); p.drawEllipse(QRectF(x - w * 0.03, y + h * 0.86, w * 1.06, h * 0.2))
    p.setBrush(c.darker(112)); p.drawRoundedRect(QRectF(x, y, w, h * 0.62), h * 0.16, h * 0.16)
    p.setBrush(c.darker(122))
    p.drawRoundedRect(QRectF(x - w * 0.035, y + h * 0.28, w * 0.13, h * 0.64), h * 0.1, h * 0.1)
    p.drawRoundedRect(QRectF(x + w * 0.905, y + h * 0.28, w * 0.13, h * 0.64), h * 0.1, h * 0.1)
    p.setBrush(c); p.drawRoundedRect(QRectF(x + w * 0.08, y + h * 0.5, w * 0.84, h * 0.38), h * 0.1, h * 0.1)
    p.setBrush(c.lighter(108))
    p.drawRoundedRect(QRectF(x + w * 0.1, y + h * 0.12, w * 0.4, h * 0.42), h * 0.1, h * 0.1)
    p.drawRoundedRect(QRectF(x + w * 0.5, y + h * 0.12, w * 0.4, h * 0.42), h * 0.1, h * 0.1)
    p.setBrush(QColor("#24112F"))
    p.drawRect(QRectF(x + w * 0.05, y + h * 0.9, w * 0.03, h * 0.1))
    p.drawRect(QRectF(x + w * 0.92, y + h * 0.9, w * 0.03, h * 0.1))
    p.setBrush(QColor("#E06BC0")); p.drawRoundedRect(QRectF(x + w * 0.12, y + h * 0.32, w * 0.12, h * 0.26), h * 0.05, h * 0.05)


def _table(p, cx, y, w, h):
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(0, 0, 0, 70)); p.drawEllipse(QRectF(cx - w * 0.55, y + h * 4.2, w * 1.1, h * 1.4))
    p.setBrush(QColor("#3B1C4A"))
    p.drawRect(QRectF(cx - w * 0.44, y + h, w * 0.05, h * 4.5)); p.drawRect(QRectF(cx + w * 0.39, y + h, w * 0.05, h * 4.5))
    p.setBrush(QColor("#8C4F96")); p.drawRoundedRect(QRectF(cx - w / 2, y, w, h), h * 0.4, h * 0.4)
    p.setBrush(QColor("#F1E4FF")); p.drawEllipse(QRectF(cx - w * 0.12, y - h * 0.9, w * 0.14, h * 1.0))


def _plant(p, x, yb, sz):
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(0, 0, 0, 55)); p.drawEllipse(QRectF(x - sz * 0.2, yb - sz * 0.03, sz * 0.4, sz * 0.07))
    p.setBrush(QColor("#B48AD0"))
    p.drawPolygon(QPolygonF([QPointF(x - sz * 0.14, yb - sz * 0.2), QPointF(x + sz * 0.14, yb - sz * 0.2),
                             QPointF(x + sz * 0.1, yb), QPointF(x - sz * 0.1, yb)]))
    for ang, ln, col in ((-52, 0.55, "#3C7D78"), (-26, 0.72, "#4A958C"), (0, 0.85, "#3C7D78"),
                         (26, 0.72, "#57A79B"), (52, 0.55, "#4A958C")):
        p.save()
        p.translate(x, yb - sz * 0.2)
        p.rotate(ang)
        p.setBrush(QColor(col))
        p.drawEllipse(QRectF(-sz * 0.07, -ln * sz, sz * 0.14, ln * sz))
        p.restore()


def _lamp(p, x, yb, ht):
    p.setPen(QPen(QColor("#2B2B33"), max(1.5, ht * 0.025)))
    p.drawLine(QPointF(x, yb), QPointF(x, yb - ht * 0.85))
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#2B2B33")); p.drawEllipse(QRectF(x - ht * 0.1, yb - ht * 0.02, ht * 0.2, ht * 0.05))
    p.setBrush(QColor("#FFD9F0"))
    p.drawPolygon(QPolygonF([QPointF(x - ht * 0.1, yb - ht), QPointF(x + ht * 0.1, yb - ht),
                             QPointF(x + ht * 0.17, yb - ht * 0.8), QPointF(x - ht * 0.17, yb - ht * 0.8)]))


def _living_back(p, w, h):
    s, cx = min(w / 1.9, h), w / 2
    hy = _room_base(p, w, h, ("#4A2A72", "#6B3C92"), ("#5B3067", "#2A1438"))
    _window(p, cx - 0.9 * s, hy - 0.55 * s, 0.4 * s, 0.42 * s)
    p.setPen(QPen(QColor("#A884CF"), max(1.5, s * 0.012)))
    p.setBrush(QColor("#D06AB8")); p.drawRect(QRectF(cx + 0.18 * s, hy - 0.5 * s, 0.14 * s, 0.2 * s))
    p.setBrush(QColor("#9A6BE0")); p.drawRect(QRectF(cx + 0.36 * s, hy - 0.5 * s, 0.1 * s, 0.14 * s))
    p.setPen(Qt.NoPen); p.setBrush(QColor(190, 120, 220, 90))
    p.drawEllipse(QPointF(cx, hy + 0.27 * s), 0.62 * s, 0.12 * s)


def living_sofa(p, w, h, dx=0.0):
    """The sofa of the living room, moved sideways by dx (in scene units). Returns the rectangle it covers."""
    s, cx = min(w / 1.9, h), w / 2
    box = QRectF(cx + (dx - 0.42) * s, (h * 0.6) - 0.30 * s, 0.84 * s, 0.40 * s)
    _sofa(p, box.x(), box.y(), box.width(), box.height())
    return box.adjusted(-0.035 * s, -0.015 * s, 0.035 * s, 0.015 * s)


def _living_front(p, w, h):
    s, cx = min(w / 1.9, h), w / 2
    hy = h * 0.6
    _table(p, cx, hy + 0.2 * s, 0.42 * s, 0.05 * s)
    _plant(p, cx - 0.78 * s, hy + 0.14 * s, 0.55 * s)
    _plant(p, cx + 0.84 * s, hy + 0.10 * s, 0.42 * s)
    _lamp(p, cx + 0.62 * s, hy + 0.08 * s, 0.62 * s)
    _glow(p, cx + 0.62 * s, hy - 0.45 * s, 0.9 * s, a=110)
    _vignette(p, w, h)


def _living(p, w, h):
    _living_back(p, w, h)
    living_sofa(p, w, h)
    _living_front(p, w, h)


def _bedroom(p, w, h):
    s, cx = min(w / 1.9, h), w / 2
    hy = _room_base(p, w, h, ("#3D2566", "#61388A"), ("#5B3067", "#2A1438"))
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#5A2F8A")); p.drawRoundedRect(QRectF(cx - 0.5 * s, hy - 0.5 * s, 1.0 * s, 0.5 * s), 0.06 * s, 0.06 * s)
    p.setBrush(QColor(0, 0, 0, 70)); p.drawEllipse(QRectF(cx - 0.56 * s, hy + 0.2 * s, 1.12 * s, 0.12 * s))
    p.setBrush(QColor("#EDE9F5")); p.drawRoundedRect(QRectF(cx - 0.52 * s, hy - 0.1 * s, 1.04 * s, 0.34 * s), 0.06 * s, 0.06 * s)
    p.setBrush(QColor("#B04BC4")); p.drawRoundedRect(QRectF(cx - 0.52 * s, hy + 0.05 * s, 1.04 * s, 0.2 * s), 0.05 * s, 0.05 * s)
    p.setBrush(QColor("#FFFFFF"))
    p.drawRoundedRect(QRectF(cx - 0.42 * s, hy - 0.17 * s, 0.36 * s, 0.14 * s), 0.05 * s, 0.05 * s)
    p.drawRoundedRect(QRectF(cx + 0.06 * s, hy - 0.17 * s, 0.36 * s, 0.14 * s), 0.05 * s, 0.05 * s)
    for sx in (-1, 1):
        x = cx + sx * 0.74 * s
        p.setPen(Qt.NoPen); p.setBrush(QColor("#75407F"))
        p.drawRoundedRect(QRectF(x - 0.1 * s, hy + 0.02 * s, 0.2 * s, 0.2 * s), 0.02 * s, 0.02 * s)
        _lamp(p, x, hy + 0.02 * s, 0.3 * s)
        _glow(p, x, hy - 0.22 * s, 0.4 * s, a=95)
    _vignette(p, w, h)


def _office(p, w, h):
    s, cx = min(w / 1.9, h), w / 2
    hy = _room_base(p, w, h, ("#432869", "#673C8F"), ("#5B3067", "#2A1438"))
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#75407F")); p.drawRect(QRectF(cx - 0.88 * s, hy - 0.42 * s, 0.5 * s, 0.03 * s))
    for i, col in enumerate(("#D06AB8", "#C77DFF", "#9A6BE0", "#7E57C2", "#E06BC0")):
        p.setBrush(QColor(col)); p.drawRect(QRectF(cx - 0.85 * s + i * 0.09 * s, hy - 0.55 * s, 0.07 * s, 0.13 * s))
    p.setBrush(QColor("#2A1640")); p.drawRoundedRect(QRectF(cx - 0.14 * s, hy - 0.04 * s, 0.28 * s, 0.32 * s), 0.05 * s, 0.05 * s)
    p.setBrush(QColor(0, 0, 0, 70)); p.drawEllipse(QRectF(cx - 0.5 * s, hy + 0.3 * s, 1.0 * s, 0.1 * s))
    p.setBrush(QColor("#3B1C4A"))
    p.drawRect(QRectF(cx - 0.43 * s, hy + 0.1 * s, 0.04 * s, 0.22 * s)); p.drawRect(QRectF(cx + 0.39 * s, hy + 0.1 * s, 0.04 * s, 0.22 * s))
    p.setBrush(QColor("#8C4F96")); p.drawRoundedRect(QRectF(cx - 0.46 * s, hy + 0.04 * s, 0.92 * s, 0.06 * s), 0.02 * s, 0.02 * s)
    p.setBrush(QColor("#1B0D2B")); p.drawRect(QRectF(cx - 0.015 * s, hy - 0.06 * s, 0.03 * s, 0.1 * s))
    p.drawRoundedRect(QRectF(cx - 0.19 * s, hy - 0.3 * s, 0.38 * s, 0.25 * s), 0.02 * s, 0.02 * s)
    p.setBrush(_g(cx - 0.17 * s, hy - 0.28 * s, cx + 0.17 * s, hy - 0.07 * s, (0, "#D14BB8"), (1, "#8B3DF0")))
    p.drawRect(QRectF(cx - 0.17 * s, hy - 0.28 * s, 0.34 * s, 0.21 * s))
    _plant(p, cx + 0.78 * s, hy + 0.12 * s, 0.5 * s)
    _lamp(p, cx - 0.72 * s, hy + 0.1 * s, 0.5 * s)
    _glow(p, cx - 0.72 * s, hy - 0.3 * s, 0.6 * s, a=90)
    _vignette(p, w, h)


def _blueprint(p, w, h):
    s, cx = min(w / 1.9, h), w / 2
    p.fillRect(QRectF(0, 0, w, h), _g(0, 0, w, h, (0, "#170A26"), (1, "#3A1560")))
    step = max(8.0, s * 0.1)
    p.setPen(QPen(QColor(199, 125, 255, 45), 1))
    x = 0.0
    while x < w:
        p.drawLine(QPointF(x, 0), QPointF(x, h)); x += step
    y = 0.0
    while y < h:
        p.drawLine(QPointF(0, y), QPointF(w, y)); y += step
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(QColor("#C77DFF"), max(2.0, s * 0.015), Qt.DashLine))
    p.drawRoundedRect(QRectF(cx - 0.5 * s, h / 2 - 0.3 * s, 1.0 * s, 0.6 * s), 0.03 * s, 0.03 * s)
    _glow(p, cx, h / 2, 0.35 * s, (139, 92, 246), 150)
    p.setPen(QPen(QColor("#FFFFFF"), max(2.0, s * 0.02), Qt.SolidLine, Qt.RoundCap))
    p.drawLine(QPointF(cx - 0.08 * s, h / 2), QPointF(cx + 0.08 * s, h / 2))
    p.drawLine(QPointF(cx, h / 2 - 0.08 * s), QPointF(cx, h / 2 + 0.08 * s))


def _furniture(p, w, h):
    s, cx = min(w / 1.9, h), w / 2
    hy = _room_base(p, w, h, ("#432869", "#673C8F"), ("#5B3067", "#2A1438"))
    _sofa(p, cx - 0.26 * s, hy - 0.2 * s, 0.52 * s, 0.42 * s, "#A070DC")
    _plant(p, cx - 0.62 * s, hy + 0.2 * s, 0.5 * s)
    _lamp(p, cx + 0.55 * s, hy + 0.16 * s, 0.6 * s)
    _glow(p, cx + 0.55 * s, hy - 0.35 * s, 0.8 * s, a=100)
    _vignette(p, w, h)


_SCENES = {"living": _living, "living_back": _living_back, "living_front": _living_front, "bedroom": _bedroom, "office": _office,
           "blueprint": _blueprint, "furniture": _furniture}


def render_scene(kind: str, w: int, h: int) -> QPixmap:
    w, h = max(int(w), 2), max(int(h), 2)
    pm = QPixmap(w, h)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    _SCENES.get(kind, _living)(p, w, h)
    p.end()
    return pm


def _cover(src: QPixmap, w: int, h: int) -> QPixmap:
    w, h = max(int(w), 2), max(int(h), 2)
    scaled = src.scaled(w, h, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
    return scaled.copy((scaled.width() - w) // 2, (scaled.height() - h) // 2, w, h)


def scene_factory(kind: str, asset: str | None = None):
    """Returns make(w, h) -> QPixmap. Uses assets/images/<asset> if it exists."""
    def make(w, h):
        if asset and (ASSETS / asset).exists():
            pm = QPixmap(str(ASSETS / asset))
            if not pm.isNull():
                return _cover(pm, w, h)
        return render_scene(kind, w, h)
    return make


def file_factory(path):
    def make(w, h):
        pm = QPixmap(str(path))
        return _cover(pm, w, h) if not pm.isNull() else render_scene("living", w, h)
    return make


def kind_for_room(room_type: str) -> str:
    t = (room_type or "").lower()
    if "bed" in t:
        return "bedroom"
    if "office" in t or "study" in t:
        return "office"
    return "living"
