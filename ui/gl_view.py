"""3D room view (Qt OpenGL widget). Mouse, keyboard and hand gestures drive the same methods.

HCI features built in:
  * on-screen status chips + hand cursor + fist-hold progress ring (visibility of system status)
  * undo / redo for every edit (error recovery)          * snap to grid / 15 degree steps (precision)
  * gesture-operable toolbar (pinch a button)             * orbit / zoom camera and reset view
  * soft shadows and balanced lighting (so depth and objects are easy to read)"""
import math
import time

from OpenGL.GL import *          # noqa: F401,F403  (fixed-function pipeline)
from OpenGL.GLU import gluLookAt, gluPerspective
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetrics, QLinearGradient, QPainter, QPen
from PySide6.QtOpenGLWidgets import QOpenGLWidget
from PySide6.QtWidgets import QWidget

from core.collision import FLOOR_X, FLOOR_Z, _corners, fits, footprint
from core.furniture_catalog import CATALOG, PALETTE, half_extents, tinted
from core.history import History
from core.profile import profile
from core.picking import (CAMERA_TARGET, DEFAULT_DIST, DEFAULT_PITCH, DEFAULT_YAW, DIST_RANGE, FOV, PITCH_RANGE,
                          YAW_LIMIT, orbit_eye, ray_item_distance, ray_plane_y, screen_ray)
from core.scene import ROOM_X, ROOM_Z, Scene
from core.settings import settings
from ui.icons import draw_icon
from ui.textures import load_textures
from ui.theme import MAGENTA, VIOLET, font
from tracking.adaptive import CALM_REACH, CALM_STICKY, Adaptation, Assistant
from ui import sound

ROT_SNAP = 15.0
DARK_BRIGHTNESS = 55
LAMP = (1.0, 6.0, 1.5)            # the fixed main light (x, height, z)
# Each room type has its own look, so the choice on "Choose a Room" is visible (wall, floor, rug, window).
ROOM_STYLES = {
    "Living Room": dict(wall=(0.83, 0.79, 0.89), side=(0.79, 0.74, 0.86), floor=(0.68, 0.47, 0.29),
                        rug=(0.56, 0.32, 0.70), window=(0.86, 0.76, 0.98)),
    "Bedroom":     dict(wall=(0.90, 0.78, 0.80), side=(0.86, 0.73, 0.76), floor=(0.80, 0.64, 0.46),
                        rug=(0.92, 0.86, 0.80), window=(0.98, 0.84, 0.86)),
    "Office":      dict(wall=(0.72, 0.76, 0.82), side=(0.67, 0.71, 0.78), floor=(0.42, 0.35, 0.32),
                        rug=(0.30, 0.33, 0.40), window=(0.80, 0.88, 0.98)),
    "Blank Room":  dict(wall=(0.86, 0.86, 0.86), side=(0.81, 0.81, 0.82), floor=(0.62, 0.60, 0.58),
                        rug=None, window=(0.88, 0.90, 0.94)),
}


def room_style(room_type):
    return ROOM_STYLES.get(room_type, ROOM_STYLES["Living Room"])


SHADOW_Y = 0.028                  # just above the floor and the rug
SHADOW_REACH = 0.13               # shadow length grows by this much per unit of distance from the lamp
SHADOW_MAX = 0.60                 # longest shadow = this x the height of the furniture
SHADOW_ALPHA = 0.080              # darkness of one layer (higher = darker shadows)
SHADOW_SOFT = 0.05                # blur at the tip of the shadow
ASSIST_PIXELS = 45                # target assistance: a pinch this close (in pixels) to a piece still grabs it
STICKY_SECONDS = 0.30             # target assistance: a pinch that slips for less than this does not drop the piece
MAGNET_WALL = 0.35                # target assistance: a piece this close to a wall is pulled flush against it
TURN_PER_PIXEL = 0.55             # rotate handle: degrees for every pixel the hand or mouse moves sideways
TURN_MAGNET = 5.0                 # target assistance: this close to 0, 45, 90... degrees the piece clicks into place
TURN_BTN = 54                     # size of the rotate handle and the two 15 degree buttons beside it
REPEAT_FIRST, REPEAT_NEXT = 0.6, 0.35   # seconds: keep pinching a 15 degree button to turn further
GLIDE = 0.045                     # seconds: pieces glide to their new place instead of jumping between camera frames
REACH_SECONDS = 0.30              # target assistance: look this far ahead along the hand's movement

# Toolbar buttons, in four visual groups: editing | furniture | view | project.
TOOLBAR = [("undo", "Undo"), ("redo", "Redo"), ("delete", "Delete"), ("add", "Add"), ("color", "Colour"), ("assist", "Assist"),
           ("left", "◀ View"), ("right", "View ▶"), ("zoom_in", "Zoom +"), ("zoom_out", "Zoom −"),
           ("reset", "Reset"), ("save", "Save")]
GROUP_OF = {"undo": 0, "redo": 0, "delete": 0, "add": 1, "color": 1, "assist": 1, "left": 2, "right": 2, "zoom_in": 2,
            "zoom_out": 2, "reset": 2, "save": 3}
PRIMARY = {"add", "save"}          # the two actions most people come here for stand out
GROUP_GAP = 16
PANEL_TITLES = {"add": "Add furniture - pinch one", "color": "Colour and finish of the selected item"}


def _clamp(v, lo, hi):
    return max(lo, min(hi, v))


class HudOverlay(QWidget):
    """Everything drawn on top of the 3D scene: hand cursor, status chips, toolbar, pop-up panels, toasts.
    Buttons can be pressed with the mouse, by pinching them, or (optional) by holding the hand cursor on them."""
    BTN_H, GAP, DOCK = 46, 8, 10     # button height, space between buttons, padding of the dock behind them
    activated = Signal(str)          # a button was triggered by dwell (hold) instead of a click or pinch

    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.pos_, self.pinched, self.gf = None, False, None
        self.tracking = False
        self.empty_hint = ""
        self.hover_label = ""
        self.detail = ""             # what the hand is doing right now, e.g. "Dragging sofa"
        self.fallback = ""
        self.enabled = {"undo": False, "redo": False, "delete": False, "color": False}
        self.panel, self.panel_entries = None, []
        self._hover, self._grow = None, {}        # button under the cursor; how far each button has grown (0..1)
        self._grow_timer = QTimer(self)
        self._grow_timer.setInterval(16)
        self._grow_timer.timeout.connect(self._grow_step)
        self._dwell_key, self._dwell_start, self._dwell_done = None, 0.0, False
        self._toast, self._toast_until = "", 0.0
        self.assist_ring = 0         # radius (px) of the target-assistance ring around the hand cursor; 0 = assistance off
        self.assisted = ""           # "" | "near" | "reach": how the highlighted piece was chosen
        self.hint = ""               # adaptive hint (only for gestures this person has not mastered yet)
        self.turn_at = None          # where the rotate controls of the selected piece go (screen position)
        self.turning = None          # angle shown while the handle is held
        self.notice = None           # assistant card: {"title", "text", "buttons": [(key, label)], "until"}

    # ---- hover: the button under the mouse or hand cursor grows ------------------------------------
    @property
    def hover(self):
        return self._hover

    @hover.setter
    def hover(self, key):
        if key == self._hover:
            return
        self._hover = key
        if key is not None:
            self._grow.setdefault(key, 0.0)
        if not settings.reduce_motion:
            self._grow_timer.start()
        self.update()

    def _grow_step(self):
        for key in list(self._grow):
            target = 1.0 if key == self._hover and self.is_enabled(key) else 0.0
            v = self._grow[key] + max(-0.2, min(0.2, target - self._grow[key]))
            self._grow[key] = v
            if v == 0.0 and target == 0.0:
                del self._grow[key]
        if all(v == (1.0 if k == self._hover else 0.0) for k, v in self._grow.items()):
            self._grow_timer.stop()
        self.update()

    # ---- state from the view -------------------------------------------------------------------
    def set_gesture(self, gf, pos):
        self.gf, self.pos_ = gf, pos
        self.pinched = gf is not None and gf.mode in ("pinch", "resize")
        self.tracking = True
        self.hover = self.button_at(pos) if pos is not None else None
        self._update_dwell(gf)
        self.update()

    def clear_tracking(self):
        self.pos_, self.gf, self.tracking, self.hover = None, None, False, None
        self.hint = ""
        self._dwell_key = None
        self.update()

    def toast(self, text, ms=2200):
        self._toast, self._toast_until = text, time.monotonic() + ms / 1000
        self.update()
        QTimer.singleShot(ms + 60, self.update)

    def show_notice(self, title, text, buttons, ms=9000):
        """Assistant card (top right). Its buttons can be clicked, pinched or dwell-pressed like the toolbar."""
        self.notice = {"title": title, "text": text, "buttons": buttons, "until": time.monotonic() + ms / 1000}
        self.update()
        QTimer.singleShot(ms + 60, self.update)

    def clear_notice(self):
        self.notice = None
        self.update()

    def _notice_live(self):
        if self.notice is not None and time.monotonic() > self.notice["until"]:
            self.notice = None
        return self.notice

    NOTICE_FONT, NOTICE_PAD, NOTICE_BTN = (14, 500), 16, 44

    def _notice_rects(self):
        n = self._notice_live()
        if n is None:
            return None, {}, None
        w = min(440.0, self.width() - 28.0)
        fm = QFontMetrics(font(*self.NOTICE_FONT))
        text_w = int(w - 2 * self.NOTICE_PAD - 6)
        text_h = fm.boundingRect(0, 0, text_w, 1000, Qt.TextWordWrap, n["text"]).height()
        pad = self.NOTICE_PAD
        h = pad + 24 + 4 + text_h + 14 + self.NOTICE_BTN + pad
        card = QRectF(self.width() - w - 14, 108, w, h)     # below the status chips and toasts
        text_rect = QRectF(card.x() + pad + 6, card.y() + pad + 28, text_w, text_h)
        rects, x = {}, card.right() - pad
        for key, label in reversed(n["buttons"]):
            bw = max(64.0, fm.horizontalAdvance(label) + 28.0)
            x -= bw
            rects[key] = QRectF(x, card.bottom() - pad - self.NOTICE_BTN, bw, self.NOTICE_BTN)
            x -= 8
        return card, rects, text_rect

    def set_enabled(self, **flags):
        self.enabled.update(flags)
        self.update()

    def set_panel(self, name, entries=None):
        self.panel, self.panel_entries = name, entries or []
        self.update()

    def is_enabled(self, key):
        if key.startswith(("add:", "panel", "notice_")):
            return True
        for k, _l, _c, en, _a in self.panel_entries:
            if k == key:
                return en
        return self.enabled.get(key, True)

    # ---- dwell (hold the cursor on a button) ---------------------------------------------------------
    def dwell_progress(self):
        if not settings.dwell_click or self._dwell_key is None or self._dwell_done:
            return 0.0
        return min(1.0, (time.monotonic() - self._dwell_start) / settings.dwell_seconds)

    def _update_dwell(self, gf):
        key = self.hover if (settings.dwell_click and self.hover != "turn" and gf is not None and gf.mode == "idle" and not gf.paused) else None
        if key is None or not self.is_enabled(key):
            self._dwell_key, self._dwell_done = None, False
            return
        now = time.monotonic()
        if key != self._dwell_key:
            self._dwell_key, self._dwell_start, self._dwell_done = key, now, False
        elif not self._dwell_done and now - self._dwell_start >= settings.dwell_seconds:
            self._dwell_done = True                  # fires once; move away and back to press again
            self.activated.emit(key)

    # ---- geometry -----------------------------------------------------------------------------------------
    def _toolbar_rects(self):
        n, W, gap = len(TOOLBAR), self.width(), self.GAP
        avail = W - 28 - 2 * self.DOCK
        if avail >= n * 84 + (n - 1) * gap + 3 * GROUP_GAP:
            rows = [TOOLBAR]
        else:                                              # narrow: view controls get their own row
            rows = [[b for b in TOOLBAR if GROUP_OF[b[0]] != 2], [b for b in TOOLBAR if GROUP_OF[b[0]] == 2]]
        rects, bottom = {}, self.height() - 14 - self.DOCK
        for r, row in enumerate(reversed(rows)):
            cnt = len(row)
            extras = sum(GROUP_GAP for a, b in zip(row, row[1:]) if GROUP_OF[a[0]] != GROUP_OF[b[0]])
            bw = min(98.0, (avail - (cnt - 1) * gap - extras) / cnt)
            x = (W - (cnt * bw + (cnt - 1) * gap + extras)) / 2
            y = bottom - (r + 1) * self.BTN_H - r * gap
            prev = None
            for key, _label in row:
                if prev is not None and GROUP_OF[prev] != GROUP_OF[key]:
                    x += GROUP_GAP
                rects[key] = QRectF(x, y, bw, self.BTN_H)
                x += bw + gap
                prev = key
        return rects

    def _panel_rects(self):
        if not self.panel or not self.panel_entries:
            return None, {}
        tb_top = min(r.top() for r in self._toolbar_rects().values()) - self.DOCK
        cw, ch, gap = 132.0, 46.0, 8.0
        cols = max(2, min(6, int((self.width() - 48 + gap) // (cw + gap))))
        n = len(self.panel_entries)
        rows = -(-n // cols)
        cols_used = min(cols, n)
        w, h = cols_used * cw + (cols_used - 1) * gap + 32, rows * ch + (rows - 1) * gap + 64
        x0, y0 = (self.width() - w) / 2, tb_top - 12 - h
        rects = {}
        for i, (key, *_rest) in enumerate(self.panel_entries):
            rects[key] = QRectF(x0 + 16 + (i % cols) * (cw + gap), y0 + 48 + (i // cols) * (ch + gap), cw, ch)
        return QRectF(x0, y0, w, h), rects

    def _turn_rects(self):
        """15 degrees left, the rotate handle, 15 degrees right - floating at the selected piece."""
        if self.turn_at is None or self.panel:
            return {}
        s, gap = float(TURN_BTN), 10.0
        c = self.turn_at
        return {key: QRectF(c.x() + i * (s + gap) - s / 2, c.y() - s / 2, s, s)
                for i, key in ((-1, "turn_left"), (0, "turn"), (1, "turn_right"))}

    def button_rects(self):
        return {**self._toolbar_rects(), **self._turn_rects(), **self._panel_rects()[1], **self._notice_rects()[1]}

    def button_at(self, pos):
        if pos is None:
            return None
        for key, rect in self._notice_rects()[1].items():
            if rect.adjusted(-4, -6, 4, 6).contains(pos):
                return key
        panel_rect, prects = self._panel_rects()
        for key, rect in prects.items():
            if rect.adjusted(-3, -3, 3, 3).contains(pos):
                return key
        for key, rect in self._toolbar_rects().items():
            if rect.adjusted(-3, -8, 3, 8).contains(pos):
                return key
        for key, rect in self._turn_rects().items():
            if rect.adjusted(-5, -12, 5, 12).contains(pos):          # easier to hit than it looks
                return key
        return None

    def over_panel(self, pos):
        rect, _ = self._panel_rects()
        return rect is not None and rect.contains(pos)

    # ---- painting -----------------------------------------------------------------------------------------------
    def _chip(self, p, x, y, text, color):
        p.setFont(font(14, 600))
        w = p.fontMetrics().horizontalAdvance(text) + 42
        rect = QRectF(x, y, w, 36)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(14, 7, 24, 215))
        p.drawRoundedRect(rect, 18, 18)
        p.setBrush(QColor(color))
        p.drawEllipse(QPointF(x + 14, y + 18), 4.5, 4.5)
        p.setPen(QColor("#EDE4F7"))
        p.drawText(rect.adjusted(26, 0, 0, 0), Qt.AlignVCenter | Qt.AlignLeft, text)
        return w

    def chips(self):
        """(text, colour) status chips, built from the latest gesture frame."""
        gf, out = self.gf, []
        if self.fallback:
            out.append((self.fallback, "#F59E0B"))
        if not self.tracking:
            return out
        if gf is None or (gf.hands == 0 and gf.mode in ("idle", "paused")):
            out.append(("No hand detected - show your hand to the camera", "#F59E0B"))
        elif gf.paused:
            out.append(("PAUSED - hold a fist for 1 s to resume", "#F59E0B"))
        elif gf.hands == 0:
            out.append(("Hand lost for a moment - holding the piece", "#F59E0B"))
        else:
            if gf.mode == "idle":
                label = f"Ready - pinch to grab the {self.hover_label}" if self.hover_label else "Ready - pinch to grab"
                if self.hover_label and self.assisted == "reach":
                    label = f"Reaching for the {self.hover_label} - pinch to grab it"
                elif self.hover_label and self.assisted == "near":
                    label = f"Assist: {self.hover_label} is close - pinch to grab it"
            else:
                label = self.detail or {"pinch": "Pinching", "rotate": "Rotating", "resize": "Resizing"}.get(gf.mode, gf.mode)
            out.append((label, "#C77DFF" if gf.mode == "idle" else "#22C55E"))
        if gf is not None and gf.brightness is not None and gf.brightness < DARK_BRIGHTNESS:
            out.append(("Room is dark - tracking may be unreliable", "#F97316"))
        return out

    def _draw_button(self, p, rect, label, enabled, hot, active=False, dot=None, progress=0.0, primary=False,
                     danger=False, key=None):
        g = 0.0 if settings.reduce_motion else self._grow.get(key, 0.0)
        rect = rect.adjusted(-4 * g, -4 * g, 4 * g, 4 * g)
        strong = primary and enabled
        border = ("#DDB3FF" if active or hot else "#DC2626" if danger and enabled else "#7A5FA0" if enabled else "#35214D")
        p.setPen(QPen(QColor(border), 1.8 if (active or hot) else 1.3))
        if strong:
            grad = QLinearGradient(rect.topLeft(), rect.topRight())
            grad.setColorAt(0, QColor(MAGENTA)); grad.setColorAt(1, QColor(VIOLET))
            p.setBrush(grad)
        else:
            p.setBrush(QColor(199, 125, 255, 95 if hot else (70 if active else (26 if enabled else 8))))
        p.drawRoundedRect(rect, 13, 13)
        if progress > 0:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(182, 92, 255, 190))
            p.drawRoundedRect(QRectF(rect.x(), rect.bottom() - 5, rect.width() * progress, 5), 2.5, 2.5)
        text_rect = rect
        if dot is not None:
            p.setPen(QPen(QColor(255, 255, 255, 120), 1))
            p.setBrush(QColor.fromRgbF(*dot))
            p.drawEllipse(QPointF(rect.x() + 17, rect.center().y()), 8, 8)
            text_rect = rect.adjusted(24, 0, 0, 0)
        p.setPen(QColor(("#FCA5A5" if danger else "#F7F2FC") if enabled else "#9C8DB0"))
        p.drawText(text_rect, Qt.AlignCenter, label)

    def _draw_turn(self, p, progress_key, progress):
        rects = self._turn_rects()
        if not rects:
            return
        p.setFont(font(14, 700))
        for key, rect in rects.items():
            if self.turning is not None and key != "turn":
                continue
            g = 0.0 if settings.reduce_motion else self._grow.get(key, 0.0)
            hot = key == self.hover or (key == "turn" and self.turning is not None)
            r = rect.adjusted(-4 * g, -4 * g, 4 * g, 4 * g)
            p.setPen(QPen(QColor("#DDB3FF" if hot else "#7A5FA0"), 2 if hot else 1.5))
            if key == "turn":
                grad = QLinearGradient(r.topLeft(), r.topRight())
                grad.setColorAt(0, QColor(MAGENTA)); grad.setColorAt(1, QColor(VIOLET))
                p.setBrush(grad)
            else:
                p.setBrush(QColor(74, 38, 110, 240) if hot else QColor(22, 12, 37, 235))
            p.drawEllipse(r)
            p.setPen(QColor("#F7F2FC"))
            if key == "turn":
                k = 26 + 3 * g
                draw_icon(p, "rotate", QRectF(r.center().x() - k / 2, r.center().y() - k / 2, k, k), "#FFFFFF", 2.2)
            else:
                p.drawText(r, Qt.AlignCenter, "\u221215°" if key == "turn_left" else "+15°")
            if key == progress_key and progress > 0:
                p.setPen(QPen(QColor("#DDB3FF"), 4, Qt.SolidLine, Qt.RoundCap))
                p.drawArc(r.adjusted(2, 2, -2, -2), 90 * 16, int(-360 * 16 * progress))
        if self.turning is not None:                           # while turning: arrows left and right, and the angle
            r = rects["turn"]
            for side, icon in ((-1, "left"), (1, "right")):
                cx = r.center().x() + side * 48
                draw_icon(p, icon, QRectF(cx - 12, r.center().y() - 12, 24, 24), "#DDB3FF", 2.4)
            tag = QRectF(r.center().x() - 36, r.y() - 42, 72, 34)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(14, 7, 24, 235))
            p.drawRoundedRect(tag, 17, 17)
            p.setPen(QColor("#F7F2FC"))
            p.setFont(font(16, 700))
            p.drawText(tag, Qt.AlignCenter, f"{self.turning:.0f}°")

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        x = 14
        for text, color in self.chips():
            x += self._chip(p, x, 12, text, color) + 8

        if self.empty_hint:
            p.setFont(font(20, 600))
            area = QRectF(self.rect().adjusted(0, 0, 0, -150))
            box = p.boundingRect(area, Qt.AlignCenter, self.empty_hint).adjusted(-30, -18, 30, 18)
            p.setPen(QPen(QColor("#7A5FA0"), 1.3))
            p.setBrush(QColor(14, 7, 24, 215))
            p.drawRoundedRect(box, 20, 20)
            p.setPen(QColor("#F7F2FC"))
            p.drawText(box, Qt.AlignCenter, self.empty_hint)

        prog_key, prog = self._dwell_key, self.dwell_progress()
        self._draw_turn(p, prog_key, prog)
        rects = self._toolbar_rects()
        dock = QRectF()
        for r in rects.values():
            dock = dock.united(r)
        d = self.DOCK
        p.setPen(QPen(QColor("#4A2F6B"), 1.2))                 # one dock behind all the tools
        p.setBrush(QColor(14, 7, 24, 225))
        p.drawRoundedRect(dock.adjusted(-d, -d, d, d), 20, 20)
        p.setFont(font(14, 600))
        for key, label in TOOLBAR:
            if key == "assist":
                label = "Assist on" if self.assist_ring else "Assist off"
            on = self.is_enabled(key)
            self._draw_button(p, rects[key], label, on, key == self.hover and on, active=key == self.panel or (key == "assist" and self.assist_ring > 0),
                              progress=prog if key == prog_key else 0.0, primary=key in PRIMARY,
                              danger=key == "delete", key=key)

        panel_rect, prects = self._panel_rects()
        if panel_rect is not None:
            p.setPen(QPen(QColor("#4A2F6B"), 1.4))
            p.setBrush(QColor(14, 7, 24, 238))
            p.drawRoundedRect(panel_rect, 20, 20)
            p.setPen(QColor("#EDE4F7"))
            p.setFont(font(14, 600))
            p.drawText(QRectF(panel_rect.x() + 16, panel_rect.y() + 10, panel_rect.width() - 32, 30),
                       Qt.AlignVCenter | Qt.AlignLeft, PANEL_TITLES.get(self.panel, ""))
            p.setFont(font(14, 600))
            for key, label, dot, en, act in self.panel_entries:
                self._draw_button(p, prects[key], label, en, key == self.hover and en, active=act, dot=dot, key=key,
                                  progress=prog if key == prog_key else 0.0)

        if self.hint and self.tracking and panel_rect is None:     # adaptive hint just above the toolbar
            p.setFont(font(14, 500))
            tw = p.fontMetrics().horizontalAdvance(self.hint) + 32
            top = min(r.top() for r in rects.values())
            box = QRectF((self.width() - tw) / 2, top - self.DOCK - 46, tw, 36)
            p.setPen(QPen(QColor("#B65CFF"), 1.2))
            p.setBrush(QColor(44, 18, 70, 225))
            p.drawRoundedRect(box, 18, 18)
            p.setPen(QColor("#E9D5FF"))
            p.drawText(box, Qt.AlignCenter, self.hint)

        card, nrects, text_rect = self._notice_rects()
        if card is not None:                                   # assistant card: what changed and why, with Undo
            n = self.notice
            p.setPen(QPen(QColor("#B65CFF"), 1.4))
            p.setBrush(QColor(22, 12, 37, 242))
            p.drawRoundedRect(card, 18, 18)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#B65CFF"))
            p.drawRoundedRect(QRectF(card.x() + 8, card.y() + 14, 4, card.height() - 28), 2, 2)
            p.setPen(QColor("#DDB3FF"))
            p.setFont(font(15, 700))
            p.drawText(QRectF(text_rect.x(), card.y() + self.NOTICE_PAD, text_rect.width(), 24),
                       Qt.AlignLeft | Qt.AlignVCenter, n["title"])
            p.setPen(QColor("#F7F2FC"))
            p.setFont(font(*self.NOTICE_FONT))
            p.drawText(text_rect, Qt.TextWordWrap | Qt.AlignLeft | Qt.AlignTop, n["text"])
            p.setFont(font(14, 600))
            for i, (key, label) in enumerate(n["buttons"]):
                self._draw_button(p, nrects[key], label, True, key == self.hover,
                                  progress=prog if key == prog_key else 0.0, primary=i == 0 and len(n["buttons"]) > 1, key=key)

        gf = self.gf
        if gf is not None and gf.fist_progress > 0:           # fist-hold ring (pause / resume)
            c = QPointF(self.width() / 2, self.height() / 2 - 40)
            p.setPen(QPen(QColor(255, 255, 255, 50), 7))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(c, 34, 34)
            p.setPen(QPen(QColor("#F59E0B"), 7, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(QRectF(c.x() - 34, c.y() - 34, 68, 68), 90 * 16, int(-360 * 16 * gf.fist_progress))
            p.setPen(QColor("#F7F2FC"))
            p.setFont(font(14, 600))
            p.drawText(QRectF(c.x() - 120, c.y() + 42, 240, 22), Qt.AlignCenter,
                       "Keep holding..." if not gf.paused else "Resuming...")

        if gf is not None and gf.paused:                       # an unmistakable pause indicator (not colour alone)
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor("#F59E0B"), 6))
            p.drawRect(self.rect().adjusted(3, 3, -3, -3))
            p.setFont(font(17, 700))
            msg = "PAUSED  -  hold a fist for 1 second to resume"
            tw = min(p.fontMetrics().horizontalAdvance(msg) + 40, self.width() - 40)
            box = QRectF((self.width() - tw) / 2, self.height() * 0.42, tw, 44)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(120, 53, 15, 235))
            p.drawRoundedRect(box, 22, 22)
            p.setPen(QColor("#FEF3C7"))
            p.drawText(box, Qt.AlignCenter, msg)

        if self.pos_ is not None and not (gf is not None and gf.paused):
            if prog > 0 and self._dwell_key is not None:      # dwell ring around the cursor
                p.setPen(QPen(QColor("#B65CFF"), 4, Qt.SolidLine, Qt.RoundCap))
                p.setBrush(Qt.NoBrush)
                p.drawArc(QRectF(self.pos_.x() - 24, self.pos_.y() - 24, 48, 48), 90 * 16, int(-360 * 16 * prog))
            if self.assist_ring and not self.pinched:             # the area where a pinch is helped
                p.setPen(QPen(QColor(182, 92, 255, 150), 1.8, Qt.DotLine))
                p.setBrush(Qt.NoBrush)
                p.drawEllipse(self.pos_, self.assist_ring, self.assist_ring)
            over = bool(self.hover_label) and not self.pinched and self.hover is None
            p.setPen(QPen(QColor("#22C55E") if over else QColor("#C77DFF"), 3.5 if over else 3))
            p.setBrush(QColor(182, 92, 255, 190) if self.pinched else (QColor(34, 197, 94, 60) if over else QColor(199, 125, 255, 40)))
            r = 11 if self.pinched else (21 if over else 17)
            p.drawEllipse(self.pos_, r, r)
            if over:                                          # name of the piece under the cursor
                p.setFont(font(14, 600))
                text = self.hover_label.capitalize()
                tw = p.fontMetrics().horizontalAdvance(text) + 20
                tag = QRectF(self.pos_.x() + 28, self.pos_.y() - 17, tw, 34)
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(14, 7, 24, 225))
                p.drawRoundedRect(tag, 14, 14)
                p.setPen(QColor("#F7F2FC"))
                p.drawText(tag, Qt.AlignCenter, text)

        if self._toast and time.monotonic() < self._toast_until:
            p.setFont(font(15, 600))
            w = p.fontMetrics().horizontalAdvance(self._toast) + 36
            rect = QRectF((self.width() - w) / 2, 58, w, 42)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(150, 52, 190, 235))
            p.drawRoundedRect(rect, 21, 21)
            p.setPen(QColor("white"))
            p.drawText(rect, Qt.AlignCenter, self._toast)


class RoomView(QOpenGLWidget):
    selection_changed = Signal(object)
    scene_changed = Signal()
    action = Signal(str)          # "undo", "redo", "add", "delete", ... (used by the usability study)
    save_requested = Signal()     # the on-screen Save button was pressed
    navigate_requested = Signal(str)  # the assistant offered a page (e.g. the tutorial) and the user accepted

    def __init__(self, parent=None):
        super().__init__(parent)
        self.scene = Scene()
        self.history = History()
        self.selected = None
        self.hover_item = None
        self._last_block = 0.0
        self._drag = None
        self._drag_moved = False
        self._resize_base = None
        self._rot_last = None
        self._rot_raw = None
        self._orbit_last = None
        self._turn = None                               # rotate handle: {"x": last position, "total": degrees}
        self._repeat_at = None                          # a 15 degree button is being held: when it presses again
        self._last_paint = 0.0
        self._pre, self._recorded = None, False
        self._last_mode = "idle"
        self._cube = None
        self._tex = {}
        self.assist = Assistant(settings, profile)      # the adaptive layer (tracking/adaptive.py)
        self._pending_ad, self._pending_action = None, None
        self._g_rot_total, self._g_nosel = 0.0, False
        self._in_gesture = None
        self.yaw, self.pitch, self.dist = DEFAULT_YAW, DEFAULT_PITCH, DEFAULT_DIST
        self.setMinimumSize(480, 360)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMouseTracking(True)
        self.overlay = HudOverlay(self)
        self.target_assist = True                       # the Assist button in the toolbar switches this
        self.overlay.assist_ring = ASSIST_PIXELS
        self._trail = []                                # recent hand positions, to see where the hand is heading
        self._motion = None
        self._sticky_until = 0.0                        # while > now, a released pinch may still resume the same piece
        self._edit_timer = QTimer(self)
        self._edit_timer.setSingleShot(True)
        self._edit_timer.timeout.connect(self._end_edit)
        self.overlay.activated.connect(self.trigger)
        settings.on_change(self._refresh_hud)
        self._refresh_hud()
        sound.preload()

    # ---- camera -------------------------------------------------------------
    def eye(self):
        return orbit_eye(self.yaw, self.pitch, self.dist)

    def orbit(self, d_yaw=0.0, d_pitch=0.0):
        self.yaw = _clamp(self.yaw + d_yaw, -YAW_LIMIT, YAW_LIMIT)
        self.pitch = _clamp(self.pitch + d_pitch, *PITCH_RANGE)
        self.update()

    def zoom(self, delta):
        self.dist = _clamp(self.dist + delta, *DIST_RANGE)
        self.update()

    def reset_view(self):
        self.yaw, self.pitch, self.dist = DEFAULT_YAW, DEFAULT_PITCH, DEFAULT_DIST
        self.update()

    # ---- rotate handle ---------------------------------------------------------------------------------
    def _project(self, x, y, z):
        """Screen position of a point in the room."""
        eye, target = self.eye(), CAMERA_TARGET
        f = [t - e for t, e in zip(target, eye)]
        n = math.sqrt(sum(v * v for v in f)); f = [v / n for v in f]
        r = [-f[2], 0.0, f[0]]                                  # f x up
        n = math.hypot(r[0], r[2]); r = [v / n for v in r]
        u = [r[1] * f[2] - r[2] * f[1], r[2] * f[0] - r[0] * f[2], r[0] * f[1] - r[1] * f[0]]
        d = [a - b for a, b in zip((x, y, z), eye)]
        depth = max(1e-3, sum(a * b for a, b in zip(d, f)))
        t = math.tan(math.radians(FOV) / 2) * depth
        sx = sum(a * b for a, b in zip(d, r)) / (t * self.width() / max(1, self.height()))
        sy = sum(a * b for a, b in zip(d, u)) / t
        return QPointF((sx + 1) / 2 * self.width(), (1 - sy) / 2 * self.height())

    def _place_turn_controls(self):
        """Put the rotate controls above the selected piece. They hide while it is being dragged or resized."""
        ov, it = self.overlay, self.selected
        if self._turn is not None:
            ov.turning = it.rotation if it else None            # the handle stays put while it is held
            return
        ov.turning = None
        if it is None or self._drag is not None or self._resize_base is not None or self._last_mode == "rotate":
            ov.turn_at = None
            return
        x, z, _rot, scale = self._shown(it)
        hx, h, hz = half_extents(it.kind)
        reach = max(hx, hz) * scale
        pts = [self._project(x + dx, y, z + dz) for dx in (-reach, reach) for dz in (-reach, reach)
               for y in (0.0, h * scale)]
        half = TURN_BTN / 2
        top, bottom = min(q.y() for q in pts), max(q.y() for q in pts)
        floor = min(r.top() for r in ov._toolbar_rects().values()) - ov.DOCK - half - 14
        y = top - half - 14
        if y < 54 + half:                                       # no room above: below the piece
            y = bottom + half + 14
        side = 1.5 * TURN_BTN + 24
        ov.turn_at = QPointF(_clamp(self._project(x, 0, z).x(), side, max(side, self.width() - side)),
                             _clamp(y, 54 + half, max(54 + half, floor)))

    def begin_turn(self, x):
        if self.selected is None:
            return
        self._begin_edit()
        self._rot_raw = None
        self._turn = {"x": x, "total": 0.0}
        sound.play("grab")
        self.update()

    def turn_to(self, x):
        """The hand or mouse moved sideways while holding the handle."""
        if self._turn is None or self.selected is None:
            return
        step = (x - self._turn["x"]) * TURN_PER_PIXEL * settings.rotate_gain * settings.rotation_sign
        self._turn["x"] = x
        before = self.selected.rotation
        self.rotate_by(step, magnet=self.target_assist)
        self._turn["total"] += abs((self.selected.rotation - before + 180) % 360 - 180)

    def end_turn(self):
        if self._turn is None:
            return
        self._assist_event("rotate_done", degrees=self._turn["total"])
        self._turn, self._rot_raw = None, None
        self._end_edit()
        sound.play("drop")
        self.update()

    # ---- smooth movement ---------------------------------------------------------------------------
    @staticmethod
    def _shown(item):
        """Where the piece is drawn right now: (x, z, rotation, scale), on its way to its real place."""
        return getattr(item, "shown", None) or (item.x, item.z, item.rotation, item.scale)

    def _glide(self):
        """Move every drawn piece a little closer to its real place. The camera gives about 30 positions a second;
        this fills in the pictures between them, so movement looks fluid."""
        now = time.monotonic()
        dt, self._last_paint = min(0.05, now - self._last_paint), now
        k = 1.0 if settings.reduce_motion else 1.0 - math.exp(-dt / GLIDE)
        moving = False
        for it in self.scene.items:
            x, z, rot, scale = self._shown(it)
            dx, dz, ds = it.x - x, it.z - z, it.scale - scale
            dr = (it.rotation - rot + 180) % 360 - 180
            if max(abs(dx), abs(dz), abs(ds)) < 0.002 and abs(dr) < 0.15:
                it.shown = (it.x, it.z, it.rotation, it.scale)
            else:
                it.shown = (x + dx * k, z + dz * k, rot + dr * k, scale + ds * k)
                moving = True
        return moving

    def settle(self):
        """Finish all gliding at once (before a picture of the room is taken)."""
        for it in self.scene.items:
            it.shown = (it.x, it.z, it.rotation, it.scale)

    # ---- pop-up panels (add furniture / colour) ---------------------------------------------------------
    def _open_panel(self, name):
        if name == "add":
            entries = [(f"add:{k}", info["label"], None, True, False) for k, info in CATALOG.items()]
            entries.append(("panel_close", "Close", None, True, False))
        else:
            it = self.selected
            can = it is not None
            entries = [(f"color:{i}", n, rgb, can, can and it.color == rgb) for i, (n, rgb) in enumerate(PALETTE)]
            entries.append(("color:none", "Original", None, can, can and it.color is None))
            entries.append(("gloss", "Glossy" if not (can and it.glossy) else "Matte", None, can, can and it.glossy))
            entries.append(("panel_close", "Close", None, True, False))
        self.overlay.set_panel(name, entries)

    def _toggle_panel(self, name):
        if self.overlay.panel == name:
            self.overlay.set_panel(None)
            return
        if name == "color" and self.selected is None:
            self.overlay.toast("Select a piece of furniture first")
        self._open_panel(name)

    def set_color(self, rgb):
        it = self.selected
        if it is None:
            self.overlay.toast("Select a piece of furniture first")
            return
        if it.color != rgb:
            self._record_now()
            it.color = rgb
            self.scene_changed.emit()
            self.update()
            self.action.emit("color")
        self._refresh_hud()

    def toggle_gloss(self):
        it = self.selected
        if it is None:
            self.overlay.toast("Select a piece of furniture first")
            return
        self._record_now()
        it.glossy = not it.glossy
        self.scene_changed.emit()
        self.update()
        self._refresh_hud()

    def set_fallback(self, text):
        """Persistent notice when hand tracking cannot be used (mouse and keyboard keep working)."""
        self.overlay.fallback = text or ""
        self.overlay.update()

    # ---- scene / history -------------------------------------------------------
    def set_scene(self, scene):
        self.scene = scene
        self.history.clear()
        self._end_edit()
        self.select(None)
        self._refresh_hud()

    def _refresh_hud(self):
        try:
            self.overlay.set_enabled(undo=self.history.can_undo, redo=self.history.can_redo,
                                     delete=self.selected is not None, color=True)
            if self.overlay.panel:
                self._open_panel(self.overlay.panel)
            self.overlay.empty_hint = ("Your room is empty\nPress Add to place furniture"
                                       if not self.scene.items and settings.show_hints else "")
        except RuntimeError:
            pass

    def _record_now(self):
        self.history.record(self.scene.snapshot())

    def add_item(self, kind):
        self._record_now()
        item = self.scene.add(kind)
        self.select(item)
        self.scene_changed.emit()
        self.action.emit("add")
        sound.play("add")
        self._refresh_hud()
        self.overlay.toast(f"Added {CATALOG[kind]['label']} - drag it into place")

    def delete_selected(self):
        if self.selected:
            self._record_now()
            self.scene.remove(self.selected)
            self.select(None)
            self.scene_changed.emit()
            self.action.emit("delete")
            sound.play("delete")
            self._refresh_hud()
            self.overlay.toast("Deleted - press Undo to bring it back")

    def undo(self):
        snap = self.history.undo(self.scene.snapshot())
        if snap is not None:
            self._assist_event("undo")
            self.scene.restore(snap)
            self._after_history("Undone")
            self.action.emit("undo")
            sound.play("undo")

    def redo(self):
        snap = self.history.redo(self.scene.snapshot())
        if snap is not None:
            self.scene.restore(snap)
            self._after_history("Redone")
            self.action.emit("redo")
            sound.play("redo")

    def _after_history(self, message):
        self._end_edit()
        self.select(None)
        self.scene_changed.emit()
        self.overlay.toast(message)
        self._refresh_hud()

    def select(self, item):
        self.selected = item
        self._drag = None
        self._rot_raw = None
        self.selection_changed.emit(item)
        self._refresh_hud()
        self.update()

    # ---- edit sessions (one undo step per drag / rotation / resize) ----------------
    def _begin_edit(self):
        self._pre, self._recorded = self.scene.snapshot(), False

    def _mutate(self):
        if self._pre is not None and not self._recorded:
            self.history.record(self._pre)
            self._recorded = True
            self._refresh_hud()

    def _end_edit(self):
        self._pre, self._recorded = None, False

    # ---- picking / manipulation (shared by mouse and gestures) -------------------------
    def _ndc(self, pos):
        return 2 * pos.x() / max(1, self.width()) - 1, 1 - 2 * pos.y() / max(1, self.height())

    def _ray(self, ndc):
        return screen_ray(ndc[0], ndc[1], self.width() / max(1, self.height()), self.eye(), CAMERA_TARGET, FOV)

    def pick(self, ndc):
        o, d = self._ray(ndc)
        best, best_t = None, 1e18
        for it in self.scene.items:
            hx, h, hz = half_extents(it.kind)
            t = ray_item_distance(o, d, it.x, it.z, it.rotation, it.scale, hx, h, hz)
            if t is not None and t < best_t:
                best, best_t = it, t
        return best

    def pick_near(self, ndc, motion=None):
        """Target assistance. Returns (piece, how) where how is "direct", "reach" or "near".
        1. a piece exactly under the hand;  2. a piece the hand is heading towards (direction and speed);
        3. the closest piece within ASSIST_PIXELS of the hand."""
        item = self.pick(ndc)
        if item is not None:
            return item, "direct"
        w, h = max(1, self.width()), max(1, self.height())
        if motion is not None:
            speed = math.hypot(*motion)
            if speed > 120:                                          # moving on purpose, not resting
                ahead = min(self._assist_px() * 4, speed * REACH_SECONDS)
                ux, uy = motion[0] / speed, motion[1] / speed
                for f in (0.25, 0.5, 0.75, 1.0):
                    item = self.pick((ndc[0] + 2 * ux * ahead * f / w, ndc[1] - 2 * uy * ahead * f / h))
                    if item is not None:
                        return item, "reach"
        reach = self._assist_px()
        for radius in (reach / 3, reach * 2 / 3, reach):                        # nearest ring first
            for step in range(8):
                a = step * math.pi / 4
                item = self.pick((ndc[0] + 2 * radius * math.cos(a) / w, ndc[1] + 2 * radius * math.sin(a) / h))
                if item is not None:
                    return item, "near"
        return None, ""

    def begin_drag(self, ndc, deselect_on_empty=False, assist=False):
        item = self.pick(ndc)
        if assist and item is None:
            item = self.hover_item if self.hover_item is not None else self.pick_near(ndc, self._motion)[0]
        if item is None:
            self._drag = None
            if deselect_on_empty:
                self.select(None)
            return False
        self.select(item)
        hit = ray_plane_y(*self._ray(ndc))
        self._drag = (item, item.x - hit[0], item.z - hit[2]) if hit is not None else None
        self._begin_edit()
        sound.play("grab")
        return True

    def drag_to(self, ndc):
        if not self._drag:
            return
        item, ox, oz = self._drag
        hit = ray_plane_y(*self._ray(ndc))
        if hit is None:
            return
        x, z = hit[0] + ox, hit[2] + oz
        if settings.snap_grid:
            g = settings.grid_size
            x, z = round(x / g) * g, round(z / g) * g
        x, z = _clamp(x, -ROOM_X, ROOM_X), _clamp(z, -ROOM_Z, ROOM_Z)
        if self.target_assist:
            x, z = self._wall_magnet(item, x, z)
        if (x, z) == (item.x, item.z):
            return
        if settings.avoid_overlap and self._fits(item):          # legacy overlaps may move freely
            for cx, cz in ((x, z), (x, item.z), (item.x, z)):     # try the target, then slide along walls/items
                if self._fits(item, x=cx, z=cz):
                    x, z = cx, cz
                    break
            else:
                self._blocked()
                return
        self._mutate()
        item.x, item.z = x, z
        self._drag_moved = True
        self.scene_changed.emit()
        self.update()

    def _wall_magnet(self, item, x, z):
        """Target assistance (magnet): if the piece is almost touching a wall, pull it flush against it."""
        corners = _corners(footprint(item.kind, x, z, item.rotation, item.scale))
        out = [x, z]
        for axis, limit in ((0, FLOOR_X), (1, FLOOR_Z)):
            hi, lo = max(c[axis] for c in corners), min(c[axis] for c in corners)
            if 0.03 < limit - hi < MAGNET_WALL:
                out[axis] += limit - hi - 0.03
            elif 0.03 < limit + lo < MAGNET_WALL:
                out[axis] -= limit + lo - 0.03
        return out[0], out[1]

    def end_drag(self):
        self._sticky_until = 0.0
        if self._drag:
            self._end_edit()
            if self._drag_moved:                         # subtle confirmation that the piece was put down
                sound.play("drop")
                self.overlay.toast(f"Placed {CATALOG[self._drag[0].kind]['label'].lower()}", 900)
        self._drag = None
        self._drag_moved = False

    def _fits(self, item, x=None, z=None, rotation=None, scale=None):
        return fits(self.scene.items, item.kind, item.x if x is None else x, item.z if z is None else z,
                    item.rotation if rotation is None else rotation, item.scale if scale is None else scale,
                    ignore=item)

    def _blocked(self):
        if time.monotonic() - self._last_block > 1.5:
            if self._in_gesture:
                self._assist_event("blocked", gesture=self._in_gesture)
            self._last_block = time.monotonic()
            self.overlay.toast("Blocked - there is furniture or a wall in the way", 1500)
            sound.play("blocked")

    def rotate_by(self, degrees, magnet=False):
        it = self.selected
        if not it or not degrees:
            return
        if self._rot_raw is None:
            self._rot_raw = it.rotation
        self._rot_raw = (self._rot_raw + degrees) % 360
        new = (round(self._rot_raw / ROT_SNAP) * ROT_SNAP) % 360 if settings.snap_rotation else self._rot_raw
        if magnet and not settings.snap_rotation:
            near = round(new / 45.0) * 45.0
            if abs(new - near) < TURN_MAGNET:
                new = near % 360
        if new == it.rotation:
            return
        if settings.avoid_overlap and self._fits(it) and not self._fits(it, rotation=new):
            self._blocked()
            return
        self._mutate()
        it.rotation = new
        self.scene_changed.emit()
        self.update()

    def set_scale(self, value):
        if self.selected:
            value = _clamp(value, 0.4, 2.5)
            it = self.selected
            if value != it.scale:
                if settings.avoid_overlap and value > it.scale and self._fits(it) and not self._fits(it, scale=value):
                    self._blocked()
                    return
                self._mutate()
                self.selected.scale = value
                self.scene_changed.emit()
                self.update()

    # ---- toolbar -------------------------------------------------------------------------
    # ---- adaptive assistant -----------------------------------------------------------------------
    def _calm(self):
        """Calm mode: the assistant noticed frustration and is making grabbing easier for a minute."""
        return self.overlay.tracking and self.assist.calm_active()

    def _assist_px(self):
        return ASSIST_PIXELS * (CALM_REACH if self._calm() else 1.0)

    def _assisting(self):
        return self.target_assist or self._calm()

    def _assist_event(self, name, **info):
        if self.overlay.tracking:                       # it learns from gesture use only
            self._assist(self.assist.event(name, **info))

    def _assist(self, outcomes):
        """Show what the assistant did (with Undo) or suggests (with an optional action) in one card."""
        if not outcomes:
            return
        ads = [o for o in outcomes if isinstance(o, Adaptation)]
        sugs = [o for o in outcomes if not isinstance(o, Adaptation)]
        parts = [s.text for s in sugs] + [a.reason + "." for a in ads]
        buttons = []
        self._pending_action = next((s.action for s in sugs if s.action), None)
        if self._pending_action:
            buttons.append(("notice_action", next(s.action_label for s in sugs if s.action)))
        self._pending_ad = ads[-1] if ads else None
        if self._pending_ad:
            buttons.append(("notice_undo", "Undo"))
        buttons.append(("notice_close", "No thanks" if self._pending_action else "OK"))
        title = "Suggestion" if sugs else "GESTURA adapted to you"
        self.overlay.show_notice(title, "  ".join(parts), buttons, 12000 if sugs else 9000)
        sound.play("assist")
        for o in outcomes:
            self.action.emit("assist:" + (o.setting if isinstance(o, Adaptation) else o.kind))

    def _notice_button(self, key):
        if key == "notice_undo" and self._pending_ad is not None:
            self.assist.undo(self._pending_ad)
            self.overlay.toast("Put back. GESTURA won't change that again this session.", 2600)
        elif key == "notice_action" and self._pending_action:
            if self._pending_action == "open_tutorial":
                self.navigate_requested.emit("tutorial")
            elif self.assist.accept(self._pending_action):
                self.overlay.toast("Dwell-click is on - hold the cursor on a button to press it", 2600)
        self._pending_ad = self._pending_action = None
        self.overlay.clear_notice()

    def trigger(self, key):
        if not self.overlay.is_enabled(key):
            return
        if key.startswith("notice_"):
            sound.play("click")
            self._notice_button(key)
            self.action.emit("tool:" + key)
            return
        if key not in ("undo", "redo", "delete", "save") and not key.startswith("add:"):
            sound.play("click")                      # those four play their own sound
        if key.startswith("add:"):
            self.overlay.set_panel(None)
            self.add_item(key[4:])
        elif key.startswith("color:"):
            v = key[6:]
            self.set_color(None if v == "none" else PALETTE[int(v)][1])
        elif key == "gloss":
            self.toggle_gloss()
        elif key == "panel_close":
            self.overlay.set_panel(None)
        elif key in ("add", "color"):
            self._toggle_panel(key)
        elif key == "save":
            self.save_requested.emit()
        elif key == "assist":
            self.toggle_assist()
        elif key in ("turn_left", "turn_right"):
            self.step_rotate(-ROT_SNAP if key == "turn_left" else ROT_SNAP)
        elif key == "turn":
            return                                   # the handle is held and moved, not pressed
        else:
            {"undo": self.undo, "redo": self.redo, "delete": self.delete_selected,
             "left": lambda: self.orbit(-12), "right": lambda: self.orbit(12),
             "zoom_in": lambda: self.zoom(-1.0), "zoom_out": lambda: self.zoom(1.0),
             "reset": self.reset_view}[key]()
        self.action.emit("tool:" + key)

    # ---- mouse / keyboard fallback ---------------------------------------------------------
    def mousePressEvent(self, e):
        self.setFocus()
        key = self.overlay.button_at(e.position())
        if key == "turn" and e.button() == Qt.LeftButton:
            self.begin_turn(e.position().x())
            return
        if key and e.button() == Qt.LeftButton:
            self.trigger(key)
            return
        if self.overlay.panel and e.button() == Qt.LeftButton and not self.overlay.over_panel(e.position()):
            self.overlay.set_panel(None)                     # click outside closes the panel
        if e.button() == Qt.LeftButton:
            if not self.begin_drag(self._ndc(e.position()), deselect_on_empty=True):
                self._orbit_last = e.position()          # dragging empty space orbits the camera
        elif e.button() == Qt.RightButton:
            self._rot_last = e.position().x()
            self._rot_raw = None
            self._begin_edit()
        elif e.button() == Qt.MiddleButton:
            self._orbit_last = e.position()

    def mouseMoveEvent(self, e):
        self.overlay.hover = key = self.overlay.button_at(e.position())
        self.setCursor(Qt.PointingHandCursor if key and self.overlay.is_enabled(key) else Qt.ArrowCursor)
        self.overlay.update()
        if not e.buttons():
            self._update_hover(self._ndc(e.position()) if self.overlay.hover is None else None)
        if self._turn is not None:
            self.turn_to(e.position().x())
            return
        if e.buttons() & Qt.LeftButton and self._drag:
            self.drag_to(self._ndc(e.position()))
        elif e.buttons() & (Qt.LeftButton | Qt.MiddleButton) and self._orbit_last is not None:
            d = e.position() - self._orbit_last
            self._orbit_last = e.position()
            self.orbit(-d.x() * 0.3, d.y() * 0.3)
        elif e.buttons() & Qt.RightButton and self._rot_last is not None:
            self.rotate_by((e.position().x() - self._rot_last) * 0.6 * settings.rotation_sign)
            self._rot_last = e.position().x()

    def leaveEvent(self, e):
        if not self.overlay.tracking:
            self.overlay.hover = None
        super().leaveEvent(e)

    def mouseReleaseEvent(self, e):
        self.end_turn()
        self.end_drag()
        self.update()
        self._end_edit()
        self._rot_last = self._orbit_last = self._rot_raw = None

    def wheelEvent(self, e):
        dy = e.angleDelta().y()
        if self.selected and not (e.modifiers() & Qt.ControlModifier):
            if self._pre is None:
                self._begin_edit()
            self._edit_timer.start(600)
            self.set_scale(self.selected.scale * (1 + dy * 0.001))
        else:
            self.zoom(-dy * 0.004)

    # ---- keyboard alternative to mouse and hand gestures ----------------------------------
    def nudge(self, dx, dz):
        """Move the selected item one step (Shift+arrow keys). Respects grid size and collisions."""
        it = self.selected
        if it is None:
            return
        step = settings.grid_size if settings.snap_grid else 0.25
        x, z = _clamp(it.x + dx * step, -ROOM_X, ROOM_X), _clamp(it.z + dz * step, -ROOM_Z, ROOM_Z)
        if settings.avoid_overlap and self._fits(it) and not self._fits(it, x=x, z=z):
            self._blocked()
            return
        self._begin_edit()
        self._mutate()
        it.x, it.z = x, z
        self._end_edit()
        self.scene_changed.emit()
        self.update()

    def step_rotate(self, degrees):
        if self.selected:
            self._begin_edit()
            self._rot_raw = None
            self.rotate_by(degrees)
            self._end_edit()
            self._rot_raw = None

    def step_scale(self, delta):
        if self.selected:
            self._begin_edit()
            self.set_scale(self.selected.scale + delta)
            self._end_edit()

    def cycle_selection(self, step):
        items = self.scene.items
        if not items:
            return
        i = items.index(self.selected) if self.selected in items else (-1 if step > 0 else 0)
        self.select(items[(i + step) % len(items)])
        self.overlay.toast(f"Selected: {CATALOG[self.selected.kind]['label']}", 1200)

    def keyPressEvent(self, e):
        k, ctrl = e.key(), e.modifiers() & Qt.ControlModifier
        shift = bool(e.modifiers() & Qt.ShiftModifier)
        if self.selected is not None and shift and k in (Qt.Key_Left, Qt.Key_Right, Qt.Key_Up, Qt.Key_Down):
            self.nudge({Qt.Key_Left: -1, Qt.Key_Right: 1}.get(k, 0), {Qt.Key_Up: -1, Qt.Key_Down: 1}.get(k, 0))
            return
        if k == Qt.Key_N:
            self.cycle_selection(-1 if shift else 1)
            return
        if k == Qt.Key_R and self.selected is not None:
            self.step_rotate(-ROT_SNAP if shift else ROT_SNAP)
            return
        if k == Qt.Key_BracketRight and self.selected is not None:
            self.step_scale(0.1)
            return
        if k == Qt.Key_BracketLeft and self.selected is not None:
            self.step_scale(-0.1)
            return
        if k in (Qt.Key_Delete, Qt.Key_Backspace):
            self.delete_selected()
        elif k == Qt.Key_Escape:
            self.select(None)
        elif ctrl and k == Qt.Key_Z:
            self.undo()
        elif ctrl and k == Qt.Key_Y:
            self.redo()
        elif k == Qt.Key_Left:
            self.orbit(-6)
        elif k == Qt.Key_Right:
            self.orbit(6)
        elif k == Qt.Key_Up:
            self.orbit(0, 4)
        elif k == Qt.Key_Down:
            self.orbit(0, -4)
        elif k in (Qt.Key_Plus, Qt.Key_Equal):
            self.zoom(-0.8)
        elif k == Qt.Key_Minus:
            self.zoom(0.8)
        elif k == Qt.Key_Home:
            self.reset_view()
        else:
            super().keyPressEvent(e)

    def _describe(self, gf):
        """One short line saying what the hand is doing (shown in the status chip)."""
        it = self.selected
        name = CATALOG[it.kind]["label"].lower() if it else ""
        if self._calm() and gf.state == "idle":
            return f"Calm mode  ·  grabbing is easier for {self.assist.calm_left():.0f} s"
        if self._turn is not None and it:
            return f"Turning {name}  ·  {it.rotation:.0f}°  ·  move left or right"
        if gf.mode == "pinch":
            return f"Dragging {name} - open your hand to drop" if (self._drag and it) else "Pinching - move over a piece to grab it"
        if gf.mode == "rotate":
            if not it:
                return "Select a piece first (pinch it), then turn two fingers"
            snap = f"  ·  snapping to {ROT_SNAP:.0f}°" if settings.snap_rotation else ""
            return f"Rotating {name}  ·  {it.rotation:.0f}°{snap}"
        if gf.mode == "resize":
            return f"Resizing {name}  ·  {it.scale:.2f}×" if it else "Select a piece first, then pinch with both hands"
        return ""

    def _update_hover(self, ndc, assist=False):
        how = ""
        if ndc is None:
            item = None
        elif assist:
            item, how = self.pick_near(ndc, self._motion)
        else:
            item = self.pick(ndc)
        if how != self.overlay.assisted:
            self.overlay.assisted = how if how != "direct" else ""
            self.overlay.update()
        if item is not self.hover_item:
            self.hover_item = item
            self.overlay.hover_label = CATALOG[item.kind]["label"].lower() if item else ""
            self.overlay.update()
            self.update()

    # ---- hand gestures ------------------------------------------------------------------------
    def _track_motion(self, pos):
        """Hand velocity in pixels per second over the last quarter of a second (None when unknown)."""
        now = time.monotonic()
        self._trail = [(t, p) for t, p in self._trail if now - t < 0.25]
        if pos is None:
            self._trail, self._motion = [], None
            return
        self._trail.append((now, pos))
        t0, p0 = self._trail[0]
        dt = now - t0
        self._motion = ((pos.x() - p0.x()) / dt, (pos.y() - p0.y()) / dt) if dt > 0.05 else None

    def toggle_assist(self):
        self.target_assist = not self.target_assist
        self.overlay.assist_ring = ASSIST_PIXELS if self.target_assist else 0
        self.overlay.assisted = ""
        self.overlay.toast("Assistance on - the piece you reach for is easier to grab" if self.target_assist
                           else "Assistance off - pinch exactly on the piece", 2600)
        self.overlay.update()

    def apply_gesture(self, gf):
        m = settings.cursor_margin
        pos = None
        if gf.cursor is not None:
            ux = _clamp((gf.cursor[0] - m) / (1 - 2 * m), 0, 1)
            uy = _clamp((gf.cursor[1] - m) / (1 - 2 * m), 0, 1)
            pos = QPointF(ux * self.width(), uy * self.height())
        self.overlay.set_gesture(gf, pos)
        self._track_motion(pos)
        over_button = pos is not None and self.overlay.button_at(pos) is not None
        self._update_hover(self._ndc(pos) if (pos is not None and gf.mode == "idle" and not over_button
                                              and not gf.paused) else None, assist=self._assisting())
        was_calm = getattr(self, "_was_calm", False)
        self._assist(self.assist.observe(gf))
        calm = self._calm()
        if was_calm and not calm:
            self.overlay.toast("Calm mode ended - assistance is back to normal", 2200)
        self._was_calm = calm
        self.overlay.assist_ring = self._assist_px() if self._assisting() else 0
        self._in_gesture = {"pinch": "move" if self._turn is None else "rotate", "rotate": "rotate", "resize": "resize"}.get(gf.mode)
        self.overlay.hint = self.assist.hint(gf.state, self.selected is not None, self._drag is not None) or ""

        if gf.pinch_ended or gf.paused or gf.resize_started or gf.mode != "pinch":
            self.end_turn()
            self._repeat_at = None
        if gf.pause_toggled:
            self.end_drag()
            self.overlay.toast("Gestures paused" if gf.paused else "Gestures resumed")
            self.action.emit("pause" if gf.paused else "resume")
            sound.play("pause" if gf.paused else "resume")
        if gf.paused:
            self._last_mode = "paused"
            return

        if self._sticky_until and time.monotonic() > self._sticky_until:     # the slip lasted too long: let go
            if self._drag is not None:
                self._assist_event("move_done", moved=self._drag_moved)
            self.end_drag()
        if gf.pinch_ended and not gf.resize_started and self._assisting() and self._drag is not None:
            self._sticky_until = time.monotonic() + STICKY_SECONDS * (CALM_STICKY if self._calm() else 1.0)           # sticky grab: keep holding for a moment
        elif gf.pinch_ended or gf.resize_started:
            if self._drag is not None:
                self._assist_event("move_done", moved=self._drag_moved)
            self.end_drag()
        if gf.resize_started:
            self._resize_base = self.selected.scale if self.selected else None
            if self.selected is None:
                self._assist_event("no_selection", gesture="resize")
            self._begin_edit()
        if gf.mode == "resize" and self.selected and self._resize_base and gf.scale_ratio:
            self.set_scale(self._resize_base * gf.scale_ratio)
        if gf.resize_ended:
            if self._resize_base is not None and self.selected is not None:
                self._assist_event("resize_done", changed=abs(self.selected.scale - self._resize_base) > 0.02)
            self._resize_base = None
            self._end_edit()

        if gf.mode == "pinch" and pos is not None:
            if gf.pinch_started:
                key = self.overlay.button_at(pos)
                if key == "turn":
                    self._assist_event("button")
                    self.begin_turn(pos.x())
                elif key:
                    self._assist_event("button")
                    self.trigger(key)                      # pinching a toolbar button presses it
                    if key in ("turn_left", "turn_right"):
                        self._repeat_at = (time.monotonic() + REPEAT_FIRST, key)
                elif self._sticky_until and self._drag is not None and self.pick_near(self._ndc(pos))[0] is self._drag[0]:
                    hit = ray_plane_y(*self._ray(self._ndc(pos)))       # the same piece again: carry on holding it
                    item = self._drag[0]
                    self._sticky_until = 0.0
                    if hit is not None:
                        self._drag = (item, item.x - hit[0], item.z - hit[2])
                else:
                    self._assist_event("grab" if self.begin_drag(self._ndc(pos), assist=self._assisting()) else "miss")
            elif self._turn is not None:
                self.turn_to(pos.x())
            elif self._repeat_at is not None:              # still pinching a 15 degree button: turn further
                if time.monotonic() >= self._repeat_at[0] and self.overlay.button_at(pos) == self._repeat_at[1]:
                    self.trigger(self._repeat_at[1])
                    self._repeat_at = (time.monotonic() + REPEAT_NEXT, self._repeat_at[1])
            else:
                self.drag_to(self._ndc(pos))

        if gf.mode == "rotate":
            if self._last_mode != "rotate":
                self._begin_edit()
                self._rot_raw = None
                self._g_rot_total, self._g_nosel = 0.0, False
            if self.selected is None and not self._g_nosel:
                self._g_nosel = True
                self._assist_event("no_selection", gesture="rotate")
            if gf.rotate_delta:
                before = self.selected.rotation if self.selected else None
                self.rotate_by(gf.rotate_delta * settings.rotate_gain * settings.rotation_sign)
                if before is not None and self.selected is not None:
                    self._g_rot_total += (self.selected.rotation - before + 180) % 360 - 180
        elif self._last_mode == "rotate":
            if self.selected is not None:
                self._assist_event("rotate_done", degrees=self._g_rot_total)
            self._end_edit()
            self._rot_raw = None
        self._last_mode = gf.mode
        self.overlay.detail = self._describe(gf)

    def tracking_stopped(self):
        try:
            self._update_hover(None)
            self.end_turn()
            self._repeat_at = None
            self.overlay.clear_tracking()
            self.end_drag()
            self._last_mode = "idle"
        except RuntimeError:        # widgets already destroyed while the app is closing
            pass

    # ---- OpenGL ---------------------------------------------------------------------------------------
    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.overlay.setGeometry(self.rect())

    def initializeGL(self):
        glClearColor(0.047, 0.027, 0.078, 1)
        glEnable(GL_DEPTH_TEST)
        glEnable(GL_LIGHTING)
        glEnable(GL_LIGHT0)
        glEnable(GL_LIGHT1)
        glEnable(GL_NORMALIZE)
        glEnable(GL_COLOR_MATERIAL)
        glColorMaterial(GL_FRONT_AND_BACK, GL_AMBIENT_AND_DIFFUSE)
        # The earlier washed-out look came from stacking a global ambient term on a strong light ambient
        # term. Keep the ambient low and let the diffuse light model the shapes.
        glLightModelfv(GL_LIGHT_MODEL_AMBIENT, (0.22, 0.22, 0.26, 1))
        glLightfv(GL_LIGHT0, GL_AMBIENT, (0.05, 0.05, 0.05, 1))
        glLightfv(GL_LIGHT0, GL_DIFFUSE, (0.72, 0.69, 0.62, 1))
        glLightfv(GL_LIGHT0, GL_SPECULAR, (0.7, 0.7, 0.7, 1))      # only visible on items set to "Glossy"
        glLightfv(GL_LIGHT1, GL_AMBIENT, (0, 0, 0, 1))
        glLightfv(GL_LIGHT1, GL_DIFFUSE, (0.20, 0.23, 0.32, 1))    # cool fill light from the other side
        self._cube = self._build_cube()
        self._tex = load_textures()

    @staticmethod
    def _build_cube():
        h = 0.5
        faces = [((0, 0, 1), [(-h, -h, h), (h, -h, h), (h, h, h), (-h, h, h)]),
                 ((0, 0, -1), [(h, -h, -h), (-h, -h, -h), (-h, h, -h), (h, h, -h)]),
                 ((1, 0, 0), [(h, -h, h), (h, -h, -h), (h, h, -h), (h, h, h)]),
                 ((-1, 0, 0), [(-h, -h, -h), (-h, -h, h), (-h, h, h), (-h, h, -h)]),
                 ((0, 1, 0), [(-h, h, h), (h, h, h), (h, h, -h), (-h, h, -h)]),
                 ((0, -1, 0), [(-h, -h, -h), (h, -h, -h), (h, -h, h), (-h, -h, h)])]
        lst = glGenLists(1)
        glNewList(lst, GL_COMPILE)
        glBegin(GL_QUADS)
        for n, vs in faces:
            glNormal3f(*n)
            for v in vs:
                glVertex3f(*v)
        glEnd()
        glEndList()
        return lst

    def _box(self, cx, cy, cz, sx, sy, sz, color):
        glColor3f(*color)
        glPushMatrix()
        glTranslatef(cx, cy, cz)
        glScalef(sx, sy, sz)
        glCallList(self._cube)
        glPopMatrix()

    def _textured_quad(self, name, corners, normal, color, repeat):
        """One flat surface with a repeating texture. corners go round the quad; repeat = (across, up)."""
        glBindTexture(GL_TEXTURE_2D, self._tex[name])
        glEnable(GL_TEXTURE_2D)
        glColor3f(*color)
        glNormal3f(*normal)
        glBegin(GL_QUADS)
        for (u, v), corner in zip(((0, 0), (1, 0), (1, 1), (0, 1)), corners):
            glTexCoord2f(u * repeat[0], v * repeat[1])
            glVertex3f(*corner)
        glEnd()
        glDisable(GL_TEXTURE_2D)

    def _draw_room(self):
        st = room_style(getattr(self.scene, "room_type", ""))
        dim = lambda c, k: tuple(v * k for v in c)
        self._box(0, -0.03, 0, 8.0, 0.04, 6.0, dim(st["floor"], 0.66))       # floor slab (top at y = -0.01)
        self._textured_quad("wood", ((-4, 0, 3), (4, 0, 3), (4, 0, -3), (-4, 0, -3)), (0, 1, 0),
                            st["floor"], (2, 1.5))
        self._box(0, 1.5, -3.05, 8.2, 3.0, 0.1, dim(st["wall"], 0.96))      # back wall
        self._textured_quad("plaster", ((-4, 0, -2.999), (4, 0, -2.999), (4, 3, -2.999), (-4, 3, -2.999)),
                            (0, 0, 1), st["wall"], (4, 1.5))
        self._box(-4.05, 1.5, 0, 0.1, 3.0, 6.1, dim(st["side"], 0.96))      # left wall
        self._textured_quad("plaster", ((-3.999, 0, 3), (-3.999, 0, -3), (-3.999, 3, -3), (-3.999, 3, 3)),
                            (1, 0, 0), st["side"], (3, 1.5))
        self._box(0, 0.06, -2.97, 8.0, 0.12, 0.06, (0.95, 0.94, 0.92))
        self._box(-3.97, 0.06, 0, 0.06, 0.12, 6.0, (0.95, 0.94, 0.92))
        self._box(-1.6, 1.75, -2.98, 1.7, 1.2, 0.05, st["window"])          # window
        if st["rug"] is not None:
            self._box(0, 0.012, 0.6, 3.4, 0.024, 2.2, dim(st["rug"], 0.86))  # rug
            self._textured_quad("fabric", ((-1.7, 0.025, 1.7), (1.7, 0.025, 1.7), (1.7, 0.025, -0.5),
                                           (-1.7, 0.025, -0.5)), (0, 1, 0), st["rug"], (4, 2.5))

    def _draw_shadows(self):
        """Soft shadows that follow each piece: they point away from the lamp, are short close to it and
        longer far from it (never more than SHADOW_MAX x height). Five faint, slightly shifted layers
        give a soft edge at the tip."""
        glDisable(GL_LIGHTING)
        glEnable(GL_BLEND)
        glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)
        glDepthMask(GL_FALSE)
        walls = ((1, 0, 0, 4.0), (-1, 0, 0, 4.0), (0, 0, 1, 3.0), (0, 0, -1, 3.0))
        for i, plane in enumerate(walls):                      # keep shadows on the floor
            glClipPlane(GL_CLIP_PLANE0 + i, plane)
            glEnable(GL_CLIP_PLANE0 + i)
        glEnable(GL_STENCIL_TEST)
        glStencilFunc(GL_EQUAL, 0, 0xFF)
        glStencilOp(GL_KEEP, GL_KEEP, GL_INCR)
        glColor4f(0, 0, 0, SHADOW_ALPHA)

        for soft_x, soft_z in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)):
            glClear(GL_STENCIL_BUFFER_BIT)                     # each layer darkens a pixel only once
            for item in self.scene.items:
                ix, iz, rot, scale = self._shown(item)
                dx, dz = ix - LAMP[0], iz - LAMP[2]
                dist = math.hypot(dx, dz)
                reach = min(SHADOW_MAX, dist * SHADOW_REACH) / max(dist, 1e-6)
                sx, sz = dx * reach + soft_x * SHADOW_SOFT, dz * reach + soft_z * SHADOW_SOFT
                glPushMatrix()
                # flatten onto the floor: a point at height y slides by (sx*y, sz*y)
                glMultMatrixf((1, 0, 0, 0,  sx, 0, sz, 0,  0, 0, 1, 0,  0, SHADOW_Y, 0, 1))
                glTranslatef(ix, 0, iz)
                glRotatef(rot, 0, 1, 0)
                glScalef(scale, scale, scale)
                for part in CATALOG[item.kind]["parts"]:
                    cx, cy, cz, w, h, d = part[:6]
                    glPushMatrix()
                    glTranslatef(cx, cy, cz)
                    glScalef(w, h, d)
                    glCallList(self._cube)
                    glPopMatrix()
                glPopMatrix()

        for i in range(len(walls)):
            glDisable(GL_CLIP_PLANE0 + i)
        glDisable(GL_STENCIL_TEST)
        glDepthMask(GL_TRUE)
        glDisable(GL_BLEND)
        glEnable(GL_LIGHTING)

    def _draw_item(self, item):
        glPushMatrix()
        x, z, rot, scale = self._shown(item)
        glTranslatef(x, 0, z)
        glRotatef(rot, 0, 1, 0)
        glScalef(scale, scale, scale)
        if item.glossy:
            glMaterialfv(GL_FRONT_AND_BACK, GL_SPECULAR, (0.55, 0.55, 0.55, 1))
            glMaterialf(GL_FRONT_AND_BACK, GL_SHININESS, 55.0)
        for part in CATALOG[item.kind]["parts"]:
            self._box(*part[:6], tinted(part, item.color))
        if item.glossy:
            glMaterialfv(GL_FRONT_AND_BACK, GL_SPECULAR, (0, 0, 0, 1))
        if item is self.selected or item is self.hover_item:
            hx, h, hz = half_extents(item.kind)
            glDisable(GL_LIGHTING)
            if item is self.selected:
                glColor3f(0.85, 0.40, 1.0)
                glLineWidth(2.5)
            else:                                   # softer outline while the cursor is just hovering
                glColor3f(0.92, 0.80, 1.0)
                glLineWidth(1.6)
            for y in (0.0, h):
                glBegin(GL_LINE_LOOP)
                for sx, sz in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                    glVertex3f(sx * (hx + 0.04), y, sz * (hz + 0.04))
                glEnd()
            glBegin(GL_LINES)
            for sx, sz in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                glVertex3f(sx * (hx + 0.04), 0, sz * (hz + 0.04))
                glVertex3f(sx * (hx + 0.04), h, sz * (hz + 0.04))
            glEnd()
            glEnable(GL_LIGHTING)
        glPopMatrix()

    def paintGL(self):
        if self._glide():
            QTimer.singleShot(8, self.update)                    # keep going until every piece has arrived
        before = (self.overlay.turn_at, self.overlay.turning)
        self._place_turn_controls()
        if before != (self.overlay.turn_at, self.overlay.turning):
            self.overlay.update()
        glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT | GL_STENCIL_BUFFER_BIT)
        glMatrixMode(GL_PROJECTION)
        glLoadIdentity()
        gluPerspective(FOV, self.width() / max(1, self.height()), 0.1, 100)
        glMatrixMode(GL_MODELVIEW)
        glLoadIdentity()
        gluLookAt(*self.eye(), *CAMERA_TARGET, 0, 1, 0)
        glLightfv(GL_LIGHT0, GL_POSITION, (*LAMP, 1))
        glLightfv(GL_LIGHT1, GL_POSITION, (-4, 4, 3, 1))
        self._draw_room()
        self._draw_shadows()
        for item in self.scene.items:
            self._draw_item(item)
