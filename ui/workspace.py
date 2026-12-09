"""3D workspace page: room view + hand-tracking panel + furniture / save tools."""
import json

from PySide6.QtCore import QPointF, QRectF, QTimer, Qt, Signal
from PySide6.QtGui import QColor, QKeySequence, QPainter, QPen, QPixmap, QShortcut
from PySide6.QtWidgets import (QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton,
                               QScrollArea, QSizePolicy, QStackedWidget, QVBoxLayout, QWidget)

from core.furniture_catalog import CATALOG, PALETTE
from core.project_store import ProjectStore
from core.scene import Scene
from core.settings import settings
from tracking.fallback import FrameWatchdog, NO_IMAGE_TEXT, friendly, is_failure
from tracking.hand_worker import HandWorker
from ui.calibration import run_calibration
from ui.components import Card, GradientButton, draw_focus_ring, make_label
from ui import sound
from ui.gl_view import RoomView
from ui.theme import MUTED


class Swatch(QPushButton):
    """Colour square with a check mark when it is the piece's current colour (not colour alone: also a tick)."""
    def __init__(self, name, rgb, parent=None):
        super().__init__(parent)
        self.rgb, self.selected_ = rgb, False
        self.setFixedHeight(40)
        self.setMinimumWidth(48)
        self.setToolTip(name)
        self.setAccessibleName(f"Colour {name}")
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)

    def set_selected(self, value):
        self.selected_ = value
        self.update()

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter):
            self.click()
            return
        super().keyPressEvent(e)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(2, 2, -2, -2)
        r8, g8, b8 = (int(c * 255) for c in self.rgb)
        p.setBrush(QColor(r8, g8, b8))
        p.setPen(QPen(QColor("#F1F5F9") if self.selected_ else QColor("#5B6B99"), 3 if self.selected_ else 1.5))
        p.drawRoundedRect(r, 9, 9)
        if self.selected_:
            lum = 0.299 * r8 + 0.587 * g8 + 0.114 * b8
            p.setPen(QPen(QColor("#0B1020" if lum > 140 else "#FFFFFF"), 3, Qt.SolidLine, Qt.RoundCap))
            c = r.center()
            p.drawPolyline([QPointF(c.x() - 7, c.y()), QPointF(c.x() - 2, c.y() + 6), QPointF(c.x() + 8, c.y() - 6)])
        if self.hasFocus():
            draw_focus_ring(p, self.rect().adjusted(1, 1, -1, -1), 10)


class WorkspacePage(QWidget):
    navigate = Signal(str)

    def __init__(self, store: ProjectStore, parent=None):
        super().__init__(parent)
        self.store, self.project, self.worker = store, None, None
        self.active = False                     # a design (new, template or saved) is open
        self._clean = ""                        # scene as last saved/opened, to detect unsaved changes
        QShortcut(QKeySequence.Save, self, activated=self.save)

        root = QHBoxLayout(self)
        root.setContentsMargins(24, 20, 16, 20)
        root.setSpacing(18)

        left = QVBoxLayout()
        left.setSpacing(12)
        bar = QHBoxLayout()
        back = GradientButton("← Dashboard", primary=False, height=36)
        back.clicked.connect(lambda: self.navigate.emit("dashboard"))
        self.title = make_label("Workspace", 22, 700)
        bar.addWidget(back)
        bar.addSpacing(8)
        bar.addWidget(self.title)
        bar.addStretch(1)
        left.addLayout(bar)
        self.view = RoomView()
        self.view.setMinimumWidth(420)
        self.view.selection_changed.connect(lambda _i: self._update_selection())
        self.view.scene_changed.connect(self._update_selection)
        self.view.save_requested.connect(self.save)
        self.view.navigate_requested.connect(self.navigate.emit)
        self.watchdog = FrameWatchdog(10, self)
        self.watchdog.timed_out.connect(lambda: self._fail(NO_IMAGE_TEXT + "."))
        self._track_minutes = 0
        self._break_timer = QTimer(self)
        self._break_timer.setInterval(60_000)
        self._break_timer.timeout.connect(self._break_tick)
        left.addWidget(self.view, 1)
        left.addWidget(make_label("Click to select · drag to move · wheel to resize · right-drag to rotate · "
                                  "F1 for every control", 12, 400, MUTED, True))
        root.addLayout(left, 1)

        side = QScrollArea()
        side.setFixedWidth(312)
        side.setWidgetResizable(True)
        side.setFrameShape(QFrame.NoFrame)
        side.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        side.viewport().setAutoFillBackground(False)
        inner = QWidget()
        inner.setObjectName("Inner")
        col = QVBoxLayout(inner)
        col.setContentsMargins(4, 4, 12, 4)
        col.setSpacing(16)
        col.addWidget(self._tracking_card())
        col.addWidget(self._context_card())
        col.addWidget(self._save_card())
        col.addStretch(1)
        side.setWidget(inner)
        root.addWidget(side)

    # ---- side cards -----------------------------------------------------
    def _tracking_card(self):
        """Collapsible hand-tracking panel. The camera preview only takes space while the camera is on."""
        card = Card(radius=16, hover_glow=False)
        lay = QVBoxLayout(card)
        lay.setContentsMargins(16, 12, 16, 14)
        lay.setSpacing(8)
        head = QHBoxLayout()
        head.addWidget(make_label("Hand tracking", 15, 700))
        head.addStretch(1)
        self.state_chip = QLabel("Off")
        self.state_chip.setObjectName("Chip")
        head.addWidget(self.state_chip)
        self.collapse_btn = GradientButton("Hide", primary=False, height=36)
        self.collapse_btn.setMinimumWidth(64)
        self.collapse_btn.setToolTip("Collapse or expand this panel")
        self.collapse_btn.clicked.connect(self._toggle_collapse)
        head.addWidget(self.collapse_btn)
        lay.addLayout(head)

        self.track_body = QWidget()
        body = QVBoxLayout(self.track_body)
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(8)
        self.preview = QLabel("")
        self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setFixedSize(264, 198)
        self.preview.setStyleSheet("background:#070B18;border-radius:10px;color:#A8B5C9;")
        self.preview.hide()                                   # no empty black box while the camera is off
        body.addWidget(self.preview, 0, Qt.AlignHCenter)
        self.status = make_label(self.OFF_TEXT, 13, 400, MUTED, True)
        self.mode = make_label("Gesture: -", 12, 600, "#8FB4FF")
        self.mode.hide()
        self.track_btn = GradientButton("Enable hand tracking", height=42)
        self.track_btn.clicked.connect(self._toggle_tracking)
        body.addWidget(self.status)
        body.addWidget(self.mode)
        body.addWidget(self.track_btn)
        lay.addWidget(self.track_body)
        return card

    OFF_TEXT = "Hand tracking is off. Your mouse and keyboard work for everything. Turn it on to use your webcam."

    def _toggle_collapse(self):
        show = self.track_body.isHidden()
        self.track_body.setVisible(show)
        self.collapse_btn.setText("Hide" if show else "Show")

    def _context_card(self):
        """Shows only what is relevant: general actions with nothing selected, or the controls for the
        selected piece (progressive disclosure - no wall of permanent buttons)."""
        card = Card(radius=16, hover_glow=False)
        lay = QVBoxLayout(card)
        lay.setContentsMargins(16, 14, 16, 16)
        lay.setSpacing(10)
        self.ctx_title = make_label("Furniture", 15, 700)
        lay.addWidget(self.ctx_title)
        self.ctx_stack = QStackedWidget()
        lay.addWidget(self.ctx_stack)

        # --- nothing selected
        empty = QWidget()
        el = QVBoxLayout(empty)
        el.setContentsMargins(0, 0, 0, 0)
        el.setSpacing(10)
        self.sel_label = make_label("Nothing selected. Click a piece, or pinch it with your hand, to move, turn, "
                                    "resize or recolour it.", 13, 400, MUTED, True)
        el.addWidget(self.sel_label)
        add = GradientButton("+ Add furniture", height=42)
        add.setToolTip("Open the furniture picker")
        add.clicked.connect(lambda: self.view.trigger("add"))
        el.addWidget(add)
        self.ctx_stack.addWidget(empty)

        # --- a piece is selected
        sel = QWidget()
        sl = QVBoxLayout(sel)
        sl.setContentsMargins(0, 0, 0, 0)
        sl.setSpacing(8)
        self.sel_detail = make_label("", 12, 400, MUTED, True)
        sl.addWidget(self.sel_detail)
        sl.addLayout(self._row("Move", [("←", "Move left", lambda: self.view.nudge(-1, 0)),
                                        ("↑", "Move back", lambda: self.view.nudge(0, -1)),
                                        ("↓", "Move forward", lambda: self.view.nudge(0, 1)),
                                        ("→", "Move right", lambda: self.view.nudge(1, 0))]))
        sl.addLayout(self._row("Rotate", [("↺ 15°", "Rotate left 15 degrees (Shift+R)", lambda: self.view.step_rotate(-15)),
                                          ("↻ 15°", "Rotate right 15 degrees (R)", lambda: self.view.step_rotate(15))]))
        sl.addLayout(self._row("Resize", [("−", "Smaller  ( [ )", lambda: self.view.step_scale(-0.1)),
                                          ("+", "Bigger  ( ] )", lambda: self.view.step_scale(0.1))]))
        sl.addWidget(make_label("Colour", 12, 600, MUTED))
        grid = QGridLayout()
        grid.setSpacing(6)
        self.swatches = []
        for i, (name, rgb) in enumerate(PALETTE):
            sw = Swatch(name, rgb)
            sw.clicked.connect(lambda _=False, c=rgb: self.view.set_color(c))
            self.swatches.append(sw)
            grid.addWidget(sw, i // 4, i % 4)
        sl.addLayout(grid)
        fin = QHBoxLayout()
        fin.setSpacing(6)
        self.orig_btn = GradientButton("Original colour", primary=False, height=40)
        self.orig_btn.clicked.connect(lambda: self.view.set_color(None))
        self.gloss_btn = GradientButton("Matte", primary=False, height=40)
        self.gloss_btn.setToolTip("Switch between a matte and a glossy finish")
        self.gloss_btn.clicked.connect(self.view.toggle_gloss)
        fin.addWidget(self.orig_btn, 1)
        fin.addWidget(self.gloss_btn, 1)
        sl.addLayout(fin)
        self.delete_btn = GradientButton("Delete  (Del)", primary=False, height=40, danger=True)
        self.delete_btn.setToolTip("Remove this piece. Undo (Ctrl+Z) brings it back.")
        self.delete_btn.clicked.connect(self.view.delete_selected)
        sl.addWidget(self.delete_btn)
        self.ctx_stack.addWidget(sel)
        return card

    def _row(self, title, buttons):
        row = QHBoxLayout()
        row.setSpacing(6)
        label = make_label(title, 12, 600, MUTED)
        label.setFixedWidth(52)
        row.addWidget(label)
        for text, tip, fn in buttons:
            b = GradientButton(text, primary=False, height=40)
            b.setMinimumWidth(48)
            b.setToolTip(tip)
            b.setAccessibleName(tip)
            b.clicked.connect(fn)
            row.addWidget(b, 1)
        return row

    def _save_card(self):
        card = Card(radius=16, hover_glow=False)
        lay = QVBoxLayout(card)
        lay.setContentsMargins(16, 14, 16, 16)
        lay.setSpacing(8)
        lay.addWidget(make_label("Save design", 15, 700))
        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("Project name")
        self.name_edit.setStyleSheet("QLineEdit{background:#0E1428;border:1px solid #5B6B99;border-radius:10px;"
                                     "padding:9px 12px;color:#F1F5F9;}QLineEdit:focus{border-color:#4F8CFF;}")
        save = GradientButton("Save project", height=40)
        save.clicked.connect(self.save)
        self.save_status = make_label("", 12, 400, MUTED, True)
        lay.addWidget(self.name_edit)
        lay.addWidget(save)
        lay.addWidget(self.save_status)
        return card

    # ---- project handling -------------------------------------------------
    def has_design(self):
        return self.active

    def _state(self):
        try:
            return json.dumps(self.view.scene.to_dict(), sort_keys=True)
        except (TypeError, ValueError):
            return ""

    def _mark_clean(self):
        self._clean = self._state()

    def is_dirty(self):
        """True when the open design differs from what was last saved or opened."""
        return self.active and self._state() != self._clean

    def open_scene(self, scene, name):
        """Open a ready-made scene (a template) as a new, unsaved design."""
        self.project = None
        self.active = True
        self.view.set_scene(scene)
        self.name_edit.setText(name)
        self.title.setText(f"{name} - new design")
        self.save_status.setText("")
        self._mark_clean()

    def open_new(self, room_type):
        self.active = True
        self.project = None
        self.view.set_scene(Scene(room_type))
        self.name_edit.setText(f"My {room_type}")
        self.title.setText(f"{room_type} - new design")
        self.save_status.setText("")
        self._mark_clean()

    def open_project(self, project):
        self.active = True
        self.project = project
        data = self.store.load(project)
        scene = Scene.from_dict(data)
        scene.room_type = project.room_type
        self.view.set_scene(scene)
        self.name_edit.setText(project.name)
        self.title.setText(project.name)
        self.save_status.setText("")
        self._mark_clean()

    def save(self):
        name = self.name_edit.text().strip() or "Untitled design"
        try:
            self.project = self.store.save(name, self.view.scene.to_dict(), self.project)
            frame = self.view.grabFramebuffer()
            if not frame.isNull():          # preview image for the dashboard card
                frame.scaled(520, 260, Qt.KeepAspectRatioByExpanding,
                             Qt.SmoothTransformation).save(str(self.project.path.with_suffix(".png")))
            self.title.setText(name)
            self._mark_clean()
            self.save_status.setText("Saved. It now appears on your dashboard.")
            self.view.overlay.toast(f"Saved \"{name}\"")
            sound.play("save")
        except OSError as exc:
            self.save_status.setText(f"Could not save: {exc}")
            sound.play("error")

    def _update_selection(self):
        it = self.view.selected
        cur = 0 if it is None else 1
        self.ctx_stack.setCurrentIndex(cur)
        for idx in range(self.ctx_stack.count()):         # the card is only as tall as the page being shown
            self.ctx_stack.widget(idx).setSizePolicy(QSizePolicy.Preferred,
                                                     QSizePolicy.Preferred if idx == cur else QSizePolicy.Ignored)
        self.ctx_stack.updateGeometry()
        if it is None:
            self.ctx_title.setText("Furniture")
            return
        names = {rgb: n for n, rgb in PALETTE}
        colour = names.get(it.color, "custom") if it.color else "original"
        self.ctx_title.setText(CATALOG[it.kind]["label"])
        self.sel_detail.setText(f"Rotation {it.rotation:.0f}°  ·  size {it.scale:.2f}×  ·  {colour} colour")
        for sw in self.swatches:
            sw.set_selected(it.color is not None and tuple(it.color) == tuple(sw.rgb))
        self.gloss_btn.setText("Glossy finish: on" if it.glossy else "Matte finish")

    # ---- hand tracking ----------------------------------------------------------
    def _toggle_tracking(self):
        if self.worker is not None:
            self._stop_tracking()
            return
        if not settings.calibrated and not settings.calibration_prompted:
            settings.set("calibration_prompted", True)
            ans = QMessageBox.question(self, "Quick calibration",
                                       "Calibrate hand tracking to your hand? It takes about 20 seconds and makes "
                                       "pinching and reaching feel right. You can also do it later in Settings.")
            if ans == QMessageBox.Yes:
                run_calibration(self)
        self.view.set_fallback(None)
        self.status.setStyleSheet("")
        self.worker = HandWorker(self)
        self.worker.frame_ready.connect(self._on_frame)
        self.worker.gestures.connect(self._on_gesture)
        self.worker.status.connect(self._on_status)
        self.worker.finished.connect(self._on_worker_finished)
        self.track_btn.setText("Stop hand tracking")
        self.status.setText("Starting camera...")
        self.preview.show()
        self.mode.show()
        self.state_chip.setText("Starting")
        self.worker.start()
        self.view.assist.start_session()                 # the adaptive assistant learns while tracking is on
        self._track_minutes = 0
        self._break_timer.start()
        self.watchdog.start()

    def _on_status(self, text):
        if self.worker is not None:
            if is_failure(text):
                self._fail(text)
            else:
                self.status.setText(text)

    def _fail(self, text):
        """Camera or model problem: stop tracking, explain it plainly and keep the mouse fully usable."""
        if self.worker is None:
            return
        self._stop_tracking()
        self.status.setStyleSheet("color:#FBBF24;font-size:13px;")
        self.status.setText(friendly(text))
        self.state_chip.setText("Unavailable")
        self.view.set_fallback("Hand tracking unavailable - the mouse works for everything")

    def _break_tick(self):
        self._track_minutes += 1
        limit = settings.break_minutes
        if limit and self._track_minutes >= limit:
            self._track_minutes = 0
            self.view.overlay.toast(f"{limit} min of gesture control - rest your arm for a moment", 6000)

    def _on_frame(self, img):
        self.watchdog.frame_seen()
        if self.worker is not None:
            self.preview.setPixmap(QPixmap.fromImage(img).scaled(
                self.preview.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation))

    def _on_gesture(self, gf):
        if self.worker is None:
            return
        self.view.apply_gesture(gf)
        words = {"idle": "ready", "pinching": "pinching", "rotating": "turning two fingers", "resizing": "two hands",
                 "paused": "paused", "lost": "no hand visible"}
        self.mode.setText(f"Gesture: {words.get(gf.state, gf.state)}")
        self.state_chip.setText("Paused" if gf.paused else ("No hand" if gf.hands == 0 else "Active"))

    def _on_worker_finished(self):
        if self.worker is not None and self.sender() is self.worker:
            self._stop_tracking()

    def _stop_tracking(self):
        w, self.worker = self.worker, None
        if w is not None:
            w.stop()
            w.wait(4000)
            w.deleteLater()
            self.view.assist.end_session()               # saves what was learned to profile.json
        self.track_btn.setText("Enable hand tracking")
        self.preview.clear()
        self.preview.hide()
        self.mode.setText("Gesture: -")
        self.mode.hide()
        self.state_chip.setText("Off")
        self.status.setText(self.OFF_TEXT)                                 # no stale "active" message
        self._break_timer.stop()
        self.watchdog.stop()
        self.view.tracking_stopped()

    def shutdown(self):
        self._stop_tracking()

    def hideEvent(self, e):
        if not e.spontaneous() and self.worker is not None:
            self._stop_tracking()
        super().hideEvent(e)
