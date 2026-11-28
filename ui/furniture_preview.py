"""Little 2D renderings used by the Furniture Library (isometric item) and Room Templates (top-down plan)."""
import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF

from core.furniture_catalog import CATALOG, half_extents, tinted

COS30, SIN30 = 0.866, 0.5


def _shade(rgb, k):
    return QColor.fromRgbF(*[max(0.0, min(1.0, c * k)) for c in rgb])


def _project(x, y, z):
    return (x - z) * COS30, (x + z) * SIN30 - y


def draw_item(p: QPainter, rect: QRectF, kind: str, color=None):
    """Isometric picture of a catalog item, fitted into rect."""
    parts = CATALOG[kind]["parts"]
    pts = []
    for part in parts:
        cx, cy, cz, sx, sy, sz = part[:6]
        for dx in (-.5, .5):
            for dy in (-.5, .5):
                for dz in (-.5, .5):
                    pts.append(_project(cx + dx * sx, cy + dy * sy, cz + dz * sz))
    minx, maxx = min(q[0] for q in pts), max(q[0] for q in pts)
    miny, maxy = min(q[1] for q in pts), max(q[1] for q in pts)
    k = min(rect.width() * 0.86 / max(maxx - minx, 1e-3), rect.height() * 0.86 / max(maxy - miny, 1e-3))
    ox = rect.center().x() - (minx + maxx) / 2 * k
    oy = rect.center().y() - (miny + maxy) / 2 * k

    def pt(x, y, z):
        a, b = _project(x, y, z)
        return QPointF(ox + a * k, oy + b * k)

    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QPen(QColor(0, 0, 0, 70), 0.8))
    for part in sorted(parts, key=lambda q: (q[0] + q[2], q[1])):
        cx, cy, cz, sx, sy, sz = part[:6]
        rgb = tinted(part, color)
        x0, x1, y0, y1, z0, z1 = cx - sx / 2, cx + sx / 2, cy - sy / 2, cy + sy / 2, cz - sz / 2, cz + sz / 2
        faces = [(1.0, [(x0, y1, z0), (x1, y1, z0), (x1, y1, z1), (x0, y1, z1)]),        # top
                 (0.80, [(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]),        # front (+z)
                 (0.62, [(x1, y0, z0), (x1, y0, z1), (x1, y1, z1), (x1, y1, z0)])]        # side (+x)
        for shade, verts in faces:
            p.setBrush(_shade(rgb, shade))
            p.drawPolygon(QPolygonF([pt(*v) for v in verts]))
    p.restore()


def draw_topdown(p: QPainter, rect: QRectF, items, room=(8.0, 6.0)):
    """Plan view of a room layout: floor, furniture footprints (with a notch showing which way they face)."""
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    k = min(rect.width() / room[0], rect.height() / room[1]) * 0.94
    w, h = room[0] * k, room[1] * k
    floor = QRectF(rect.center().x() - w / 2, rect.center().y() - h / 2, w, h)
    p.setPen(QPen(QColor("#34416A"), 1.6))
    p.setBrush(QColor(150, 105, 70, 120))
    p.drawRoundedRect(floor, 6, 6)
    for it in items:
        hx, _h, hz = half_extents(it.kind)
        parts = CATALOG[it.kind]["parts"]
        main = max(parts, key=lambda q: q[3] * q[5])
        p.save()
        p.translate(floor.center().x() + it.x * k, floor.center().y() + it.z * k)
        p.rotate(it.rotation)
        p.setPen(QPen(QColor(0, 0, 0, 120), 1))
        p.setBrush(_shade(tinted(main, it.color), 1.0))
        p.drawRoundedRect(QRectF(-hx * it.scale * k, -hz * it.scale * k, 2 * hx * it.scale * k,
                                 2 * hz * it.scale * k), 3, 3)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 220))
        p.drawEllipse(QPointF(0, hz * it.scale * k * 0.72), 2.6, 2.6)                      # front marker
        p.restore()
    p.restore()
