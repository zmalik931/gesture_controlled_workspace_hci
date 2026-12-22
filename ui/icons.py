"""Vector icons drawn with QPainter (no image files needed). 24x24 design grid."""
import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QPolygonF


def _poly(p, pts):
    p.drawPolyline(QPolygonF([QPointF(x, y) for x, y in pts]))


def _line(p, x1, y1, x2, y2):
    p.drawLine(QPointF(x1, y1), QPointF(x2, y2))


def _dashboard(p):
    for x, y, w, h in ((3, 3, 7, 9), (14, 3, 7, 5), (14, 12, 7, 9), (3, 16, 7, 5)):
        p.drawRoundedRect(QRectF(x, y, w, h), 1.6, 1.6)


def _folder(p):
    path = QPainterPath()
    path.moveTo(3, 6.5); path.lineTo(9, 6.5); path.lineTo(11, 9)
    path.lineTo(21, 9); path.lineTo(21, 19); path.lineTo(3, 19); path.closeSubpath()
    p.drawPath(path)


def _house(p):
    _poly(p, [(3, 11), (12, 3.5), (21, 11)])
    _poly(p, [(5.5, 9.5), (5.5, 20), (18.5, 20), (18.5, 9.5)])
    _poly(p, [(10, 20), (10, 14.5), (14, 14.5), (14, 20)])


def _armchair(p):
    p.drawRoundedRect(QRectF(6, 4, 12, 9), 3, 3)
    p.drawRoundedRect(QRectF(2.5, 10, 4.5, 8), 2, 2)
    p.drawRoundedRect(QRectF(17, 10, 4.5, 8), 2, 2)
    p.drawRoundedRect(QRectF(7, 12.5, 10, 5.5), 1.5, 1.5)
    _line(p, 6, 18, 6, 21); _line(p, 18, 18, 18, 21)


def _hand(p):
    p.drawRoundedRect(QRectF(6, 11, 12, 10), 4, 4)
    for x, top in ((8, 5), (11, 3.5), (14, 4), (17, 6.5)):
        _line(p, x, 11, x, top)
    _line(p, 6, 15, 3, 12)


def _settings(p):
    p.drawEllipse(QPointF(12, 12), 3.2, 3.2)
    p.drawEllipse(QPointF(12, 12), 7, 7)
    for i in range(8):
        a = math.radians(i * 45)
        _line(p, 12 + 7 * math.cos(a), 12 + 7 * math.sin(a), 12 + 9.6 * math.cos(a), 12 + 9.6 * math.sin(a))


def _search(p):
    p.drawEllipse(QPointF(10.5, 10.5), 6.5, 6.5)
    _line(p, 15.5, 15.5, 21, 21)


def _bell(p):
    path = QPainterPath()
    path.moveTo(6, 17); path.lineTo(6, 11)
    path.cubicTo(6, 7.2, 8.6, 4.5, 12, 4.5)
    path.cubicTo(15.4, 4.5, 18, 7.2, 18, 11)
    path.lineTo(18, 17)
    p.drawPath(path)
    _line(p, 4.5, 17, 19.5, 17)
    p.drawArc(QRectF(10, 18.5, 4, 3), 180 * 16, 180 * 16)


def _user(p):
    p.drawEllipse(QPointF(12, 8), 4, 4)
    path = QPainterPath()
    path.moveTo(4, 21); path.cubicTo(4, 15.5, 8, 14, 12, 14); path.cubicTo(16, 14, 20, 15.5, 20, 21)
    p.drawPath(path)


def _plus(p):
    _line(p, 12, 5, 12, 19); _line(p, 5, 12, 19, 12)


def _pinch(p):
    p.drawEllipse(QPointF(12, 12), 1.8, 1.8)
    for dx, dy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
        _line(p, 12 + dx * 8.5, 12 + dy * 8.5, 12 + dx * 4.2, 12 + dy * 4.2)
        _poly(p, [(12 + dx * 4.2, 12 + dy * 7.2), (12 + dx * 4.2, 12 + dy * 4.2), (12 + dx * 7.2, 12 + dy * 4.2)])


def _move(p):
    _line(p, 12, 3, 12, 21); _line(p, 3, 12, 21, 12)
    _poly(p, [(9, 6), (12, 3), (15, 6)]); _poly(p, [(9, 18), (12, 21), (15, 18)])
    _poly(p, [(6, 9), (3, 12), (6, 15)]); _poly(p, [(18, 9), (21, 12), (18, 15)])


def _rotate(p):
    p.drawArc(QRectF(4, 4, 16, 16), 40 * 16, 270 * 16)
    _poly(p, [(19.5, 3.2), (18.4, 7.2), (14.4, 6.3)])


def _resize(p):
    _line(p, 4, 12, 20, 12)
    _poly(p, [(8, 8), (4, 12), (8, 16)]); _poly(p, [(16, 8), (20, 12), (16, 16)])
    _line(p, 3, 6, 3, 18); _line(p, 21, 6, 21, 18)


def _chart(p):
    _line(p, 4, 20, 20, 20)
    for x, top in ((6, 13), (11, 6), (16, 10)):
        p.drawRect(QRectF(x, top, 3.5, 20 - top))


def _trash(p):
    _line(p, 4, 6.5, 20, 6.5)
    _poly(p, [(9, 6.5), (9, 3.5), (15, 3.5), (15, 6.5)])
    _poly(p, [(6, 6.5), (7, 20.5), (17, 20.5), (18, 6.5)])
    _line(p, 10.2, 10.5, 10.5, 16.5); _line(p, 13.8, 10.5, 13.5, 16.5)


def _camera(p):
    p.drawRoundedRect(QRectF(2.5, 6.5, 13, 11), 2.5, 2.5)
    _poly(p, [(15.5, 11), (21.5, 7.5), (21.5, 16.5), (15.5, 13)])


def _help(p):
    p.drawEllipse(QPointF(12, 12), 9.2, 9.2)
    path = QPainterPath()
    path.moveTo(9.2, 9.6); path.cubicTo(9.2, 6.2, 14.8, 6.2, 14.8, 9.6); path.cubicTo(14.8, 11.8, 12, 11.8, 12, 14)
    p.drawPath(path)
    _line(p, 12, 16.9, 12, 17)


def _clipboard(p):
    p.drawRoundedRect(QRectF(5, 4.5, 14, 16.5), 2, 2)
    p.drawRoundedRect(QRectF(9, 2.8, 6, 3.6), 1.2, 1.2)
    _poly(p, [(8.5, 13.2), (11, 15.7), (15.5, 10.8)])


def _play(p):
    p.drawEllipse(QPointF(12, 12), 9.2, 9.2)
    _poly(p, [(10, 8.2), (16, 12), (10, 15.8), (10, 8.2)])


def _save(p):
    _poly(p, [(4, 4), (16.5, 4), (20, 7.5), (20, 20), (4, 20), (4, 4)])
    _poly(p, [(8, 4), (8, 8.5), (15, 8.5), (15, 4)])
    _poly(p, [(7.5, 20), (7.5, 13.5), (16.5, 13.5), (16.5, 20)])


def _arrow(dx, dy):
    """Arrow pointing along (dx, dy)."""
    def draw(p):
        _line(p, 12 - 7 * dx, 12 - 7 * dy, 12 + 7 * dx, 12 + 7 * dy)
        _poly(p, [(12 + 2 * dx + 5 * dy, 12 + 2 * dy + 5 * dx), (12 + 7 * dx, 12 + 7 * dy),
                  (12 + 2 * dx - 5 * dy, 12 + 2 * dy - 5 * dx)])
    return draw


def _minus(p):
    _line(p, 5, 12, 19, 12)


_ICONS = {
    "left": _arrow(-1, 0), "right": _arrow(1, 0), "up": _arrow(0, -1), "down": _arrow(0, 1), "minus": _minus,
    "trash": _trash, "camera": _camera, "help": _help, "clipboard": _clipboard, "play": _play, "save": _save,
    "chart": _chart,
    "dashboard": _dashboard, "folder": _folder, "house": _house, "armchair": _armchair,
    "hand": _hand, "settings": _settings, "search": _search, "bell": _bell, "user": _user,
    "plus": _plus, "pinch": _pinch, "move": _move, "rotate": _rotate, "resize": _resize,
}


def draw_icon(p: QPainter, name: str, rect, color, width: float = 1.8):
    fn = _ICONS.get(name)
    if fn is None:
        return
    rect = QRectF(rect)
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    p.translate(rect.x(), rect.y())
    s = min(rect.width(), rect.height()) / 24.0
    p.scale(s, s)
    pen = QPen(QColor(color), width)
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    fn(p)
    p.restore()
