"""Turns MediaPipe hand landmarks into GESTURA gestures. Pure Python - no Qt/OpenCV.

Gestures:  pinch = select/move | two fingers (index+middle) + turn hand = rotate
           both hands pinching, change distance = resize
           closed fist held ~1 s = pause / resume all gestures (prevents accidental changes)

State machine (GestureFrame.state):
    idle -> pinching -> (resizing) -> idle          one hand pinches; a second pinching hand starts a resize
    idle -> rotating -> idle                        two-finger pose held, then the hand is turned
    any  -> paused -> idle                          closed fist held for FIST_HOLD seconds
    any  -> lost -> idle                            no hand for longer than LOSS_GRACE seconds
The view adds two UI-only states on top: HOVERING (idle over furniture) and DRAGGING (pinching a selected item).

Reliability rules (each one fixes a specific failure seen with real webcams):
  * a pinch needs PINCH_CONFIRM consecutive frames, so one noisy frame never selects anything;
  * pinch closeness is smoothed before it is compared with the (hysteresis) thresholds;
  * a hand that disappears for less than LOSS_GRACE seconds (MediaPipe often drops a frame or two) does NOT drop
    the furniture - the drag simply holds its last position;
  * after a real tracking loss, after a resume, and after a resize, no new pinch can start until the hand has been
    open again, so re-appearing in a pinched pose never grabs anything by surprise;
  * the cursor uses an adaptive (speed-dependent) filter: steady when the hand rests, fast when it moves;
  * rotation needs ROT_CONFIRM seconds of the two-finger pose, is smoothed and limited per frame; a misread frame
    or two (ROT_GRACE) does not interrupt it;
  * letting go also needs confirmation (RELEASE_CONFIRM), so one misread frame never drops the furniture;
  * the cursor stands still while the fingers open, so a piece stays exactly where it was put down;
  * each hand keeps its own memory while it moves: a second hand entering the picture does not disturb the first;
  * distances and angles are measured in the real proportions of the camera picture (aspect). Landmarks come as
    0..1 in both directions, so on a 4:3 camera a plain distance would change when the hand merely tilts.
Thresholds that depend on the person (pinch strictness, smoothing, rotation steadiness, dominant hand)
come from core.settings and can be changed live on the Settings page."""
from __future__ import annotations

import math
import time
from dataclasses import dataclass

from core.settings import Settings

EXT_RATIO = 1.6       # fingertip distance from wrist / knuckle distance: above = finger extended
FOLD_RATIO = 1.35     # below = finger folded (used by the two-finger rotate gesture)
FIST_RATIO = 1.15     # all four fingertips this close to the palm = closed fist
FIST_HOLD = 0.9       # seconds a fist must be held to toggle pause
FIST_CONFIRM = 0.12   # a fist pose must last this long before it counts at all (ignores flicker)

PINCH_CONFIRM = 2     # consecutive frames below the threshold before a pinch starts
RELEASE_CONFIRM = 2   # consecutive open frames before a pinch counts as released
RELEASE_FREEZE = 0.07 # fingers this much wider than a pinch = opening, the cursor stops following
SETTLE_BACK = 0.12    # seconds: where the cursor was just before the fingers started to open...
SETTLE_MAX = 0.03     # ...used only for small differences, so letting go while moving fast does not jump back
RATIO_ALPHA = 0.7     # smoothing of the pinch closeness (1 = no smoothing)
LOSS_GRACE = 0.30     # seconds a vanished hand is tolerated while pinching / resizing
REACQUIRE_LOCK = 0.40  # seconds after a real tracking loss during which nothing can start
ROT_CONFIRM = 0.12    # seconds the two-finger pose must be held before turning starts to rotate
ROT_GRACE = 0.18      # seconds the two-finger pose may be misread while rotating
ROT_ALPHA = 0.6       # smoothing of the hand angle
MAX_ROT_STEP = 20.0   # largest rotation accepted in a single frame (degrees)
SCALE_ALPHA = 0.5     # smoothing of the two-hand distance ratio
SCALE_DEADBAND = 0.012
SCALE_LIMITS = (0.2, 5.0)


@dataclass
class GestureFrame:
    hands: int = 0
    mode: str = "idle"              # idle | pinch | rotate | resize | paused   (kept for older code)
    state: str = "idle"             # idle | pinching | rotating | resizing | paused | lost
    cursor: tuple | None = None     # normalised (x, y) in the mirrored camera image
    pinch_started: bool = False
    pinch_ended: bool = False
    rotate_delta: float = 0.0       # degrees since the previous frame
    scale_ratio: float | None = None  # hand distance now / when resize began
    resize_started: bool = False
    resize_ended: bool = False
    pinch_ratio: float | None = None  # debug
    paused: bool = False
    pause_toggled: bool = False
    fist_progress: float = 0.0      # 0..1 while a fist is being held (for the on-screen ring)
    brightness: float | None = None  # camera image brightness, filled in by the camera thread
    lost: bool = False              # no hand visible this frame (a drag may still be held during the grace period)
    wrist: tuple | None = None      # primary hand's wrist (x, y), unfiltered - used by the fatigue monitor
    hand_size: float | None = None  # wrist-to-middle-knuckle distance: makes measurements independent of distance
    raw_point: tuple | None = None  # primary hand's index fingertip, unfiltered - used to measure tremor


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _wrap(angle):
    return (angle + 180.0) % 360.0 - 180.0


class OneEuro:
    """Speed-adaptive low-pass filter (Casiez et al., CHI 2012): little lag when moving, little jitter at rest."""
    def __init__(self):
        self.reset()

    def reset(self):
        self.x = self.dx = self.t = None

    @staticmethod
    def _alpha(cutoff, dt):
        tau = 1.0 / (2 * math.pi * cutoff)
        return 1.0 / (1.0 + tau / dt)

    def __call__(self, value, now, min_cutoff, beta, d_cutoff=1.0):
        if self.x is None:
            self.x, self.dx, self.t = value, 0.0, now
            return value
        dt = max(now - self.t, 1 / 120)
        self.t = now
        deriv = (value - self.x) / dt
        self.dx += self._alpha(d_cutoff, dt) * (deriv - self.dx)
        cutoff = min_cutoff + beta * abs(self.dx)
        self.x += self._alpha(cutoff, dt) * (value - self.x)
        return self.x


class GestureEngine:
    def __init__(self, settings=None):
        self.s = settings or Settings()
        self.paused = False
        self.reset()

    # ---- state ------------------------------------------------------------------------
    def reset(self):
        self._fx, self._fy = OneEuro(), OneEuro()
        self._fist_pose_since = None
        self._fist_latched = False
        self._lost_since = None
        self._lock_until = 0.0
        self._need_release = True        # a hand that first appears already pinched must open before it can grab
        self._last_cursor = None
        self._trail = []                 # recent cursor positions while pinching
        self._opening = False
        self._wrists = []                # where each hand was in the last frame, to recognise it in the next one
        self._release_all()

    def _release_all(self):
        self._pinched = [False, False]
        self._on_count = [0, 0]
        self._off_count = [0, 0]
        self._ratio_s = [None, None]
        self._angle_s = None
        self._rot_since = None
        self._rot_seen = None
        self._resize_base = None
        self._scale_s = None
        self._scale_out = 1.0
        self._was_pinching = False

    # ---- helpers ------------------------------------------------------------------------
    def _smooth(self, pt, now):
        s = max(0.15, min(1.0, self.s.cursor_smooth))
        min_cutoff, beta = 0.5 + 7.0 * s * s, 4.0
        self._last_cursor = (self._fx(pt[0], now, min_cutoff, beta), self._fy(pt[1], now, min_cutoff, beta))
        return self._last_cursor

    @staticmethod
    def _two_finger(h):
        w = h[0]
        ext = lambda tip, mcp: _d(w, h[tip]) > EXT_RATIO * _d(w, h[mcp])
        fold = lambda tip, mcp: _d(w, h[tip]) < FOLD_RATIO * _d(w, h[mcp])
        return ext(8, 5) and ext(12, 9) and fold(16, 13) and fold(20, 17)

    @staticmethod
    def _fist(h):
        w = h[0]
        return all(_d(w, h[tip]) < FIST_RATIO * _d(w, h[mcp]) for tip, mcp in ((8, 5), (12, 9), (16, 13), (20, 17)))

    def _cursor_point(self, h, ratio):
        """Index fingertip while the hand is open, sliding to the thumb/index midpoint as the pinch closes, so the
        cursor never jumps at the moment of pinching."""
        mid = ((h[4][0] + h[8][0]) / 2, (h[4][1] + h[8][1]) / 2)
        k = 1.0 - max(0.0, min(1.0, (ratio - self.s.pinch_on) / 0.35))
        return (h[8][0] + (mid[0] - h[8][0]) * k, h[8][1] + (mid[1] - h[8][1]) * k)

    def _finish(self, gf):
        """Common exit for frames where nothing may be manipulated."""
        gf.pinch_ended = self._was_pinching
        gf.resize_ended = self._resize_base is not None
        self._release_all()
        return gf

    def _follow_hands(self, hands):
        """Hands are sorted by position, so their order can change when a second hand appears, leaves or crosses.
        Move each hand's memory along with the hand (matched by the nearest wrist)."""
        wrists = [h[0] for h in hands]
        old = self._wrists
        source = [None] * len(wrists)
        for _dist, i, j in sorted((_d(w, o), i, j) for i, w in enumerate(wrists) for j, o in enumerate(old)):
            if source[i] is None and j not in source:
                source[i] = j
        for name, empty in (("_pinched", False), ("_on_count", 0), ("_off_count", 0), ("_ratio_s", None)):
            before = getattr(self, name)
            now = [empty if j is None else before[j] for j in source]
            setattr(self, name, now + [empty] * (2 - len(now)))
        self._wrists = wrists

    # ---- main entry ---------------------------------------------------------------------------
    def update(self, hands, now=None, aspect=1.0):
        """hands: list of 21-landmark lists of (x, y) in 0..1. aspect: width / height of the camera picture.
        Returns a GestureFrame."""
        now = time.monotonic() if now is None else now
        s = self.s
        gf = GestureFrame(hands=len(hands), paused=self.paused)
        gf.mode = gf.state = "paused" if self.paused else "idle"

        if not hands:
            return self._no_hands(gf, now)

        if self._lost_since is not None:                 # a hand is back
            if now - self._lost_since >= LOSS_GRACE:     # ...after a real loss: nothing may start for a moment
                self._lock_until = now + REACQUIRE_LOCK
                self._need_release = True
            self._lost_since = None

        # the dominant hand is looked at first (in the mirrored image your right hand is on the right)
        hands = sorted(hands[:2], key=lambda h: h[0][0], reverse=(s.dominant_hand == "right"))
        self._follow_hands(hands)
        real = [[(x * aspect, y) for x, y in h] for h in hands]      # true proportions: for distances and angles
        gf.wrist, gf.hand_size, gf.raw_point = hands[0][0], _d(hands[0][0], hands[0][9]), hands[0][8]

        # --- pause / resume with a held fist ----------------------------------------------------
        fist_pose = any(self._fist(h) for h in real)
        confirmed = False
        if fist_pose:
            if self._fist_pose_since is None:
                self._fist_pose_since = now
            held = now - self._fist_pose_since
            confirmed = held >= FIST_CONFIRM
            if confirmed:
                gf.fist_progress = min(1.0, held / FIST_HOLD)
                if gf.fist_progress >= 1.0 and not self._fist_latched:
                    self._fist_latched = True
                    self.paused = not self.paused
                    self._need_release = True
                    gf.paused, gf.pause_toggled = self.paused, True
                    gf.mode = gf.state = "paused" if self.paused else "idle"
        else:
            self._fist_pose_since, self._fist_latched = None, False

        if self.paused or confirmed:                     # no gestures while paused or while a fist is shown
            return self._finish(gf)

        # --- pinch state per hand (smoothed closeness, hysteresis, frame confirmation) ------------------
        states, pts, ratios = [], [], []
        for i, h in enumerate(hands):
            q = real[i]
            raw = _d(q[4], q[8]) / max(_d(q[0], q[9]), 1e-6)
            prev = self._ratio_s[i]
            r = raw if prev is None else RATIO_ALPHA * raw + (1 - RATIO_ALPHA) * prev
            self._ratio_s[i] = r
            if self._pinched[i]:
                self._off_count[i] = self._off_count[i] + 1 if r >= s.pinch_off else 0
                if self._off_count[i] >= RELEASE_CONFIRM:
                    self._pinched[i], self._on_count[i], self._off_count[i] = False, 0, 0
            else:
                self._on_count[i] = self._on_count[i] + 1 if r < s.pinch_on else 0
                if self._on_count[i] >= PINCH_CONFIRM:
                    self._pinched[i], self._off_count[i] = True, 0
            states.append(self._pinched[i])
            ratios.append(r)
            pts.append(((h[4][0] + h[8][0]) / 2, (h[4][1] + h[8][1]) / 2))
        for j in range(len(hands), 2):
            self._pinched[j], self._on_count[j], self._off_count[j], self._ratio_s[j] = False, 0, 0, None
        gf.pinch_ratio = ratios[0]

        engaged = self._was_pinching or self._resize_base is not None
        if all(r >= s.pinch_off for r in ratios):
            self._need_release = False                   # every visible hand is clearly open again
        may_start = now >= self._lock_until and not self._need_release and not (fist_pose and not confirmed)
        if not engaged and not may_start:
            states = [False] * len(states)               # a pinch may not START right now

        if len(hands) == 2 and all(states):              # --- resize
            dist = _d((pts[0][0] * aspect, pts[0][1]), (pts[1][0] * aspect, pts[1][1]))
            if self._resize_base is None:
                self._resize_base = max(dist, 1e-3)
                self._scale_s, self._scale_out = 1.0, 1.0
                gf.resize_started = True
            ratio = dist / self._resize_base
            self._scale_s = SCALE_ALPHA * ratio + (1 - SCALE_ALPHA) * self._scale_s
            if abs(self._scale_s - self._scale_out) > SCALE_DEADBAND:
                self._scale_out = self._scale_s
            gf.scale_ratio = max(SCALE_LIMITS[0], min(SCALE_LIMITS[1], self._scale_out))
            gf.mode, gf.state = "resize", "resizing"
            gf.cursor = self._smooth(((pts[0][0] + pts[1][0]) / 2, (pts[0][1] + pts[1][1]) / 2), now)
            if self._was_pinching:
                gf.pinch_ended, self._was_pinching = True, False
            self._angle_s, self._rot_since = None, None
            return gf

        if self._resize_base is not None:                # a resize just ended
            gf.resize_ended, self._resize_base = True, None
            self._need_release = True                    # the remaining pinching hand must NOT start dragging
            states = [False] * len(states)

        pinch_idx = next((i for i, st in enumerate(states) if st), None)
        if pinch_idx is not None:                        # --- pinch / move
            h, opening = hands[pinch_idx], ratios[pinch_idx] - s.pinch_on
            grip = ((h[4][0] + h[8][0]) / 2, (h[4][1] + h[8][1]) / 2)        # held between the fingertips
            if opening > RELEASE_FREEZE and self._was_pinching and self._last_cursor is not None:
                if not self._opening:                    # letting go: opening the fingers must not push the piece
                    self._opening = True
                    before = next((c for t, c in self._trail if now - t <= SETTLE_BACK), self._last_cursor)
                    if _d(before, self._last_cursor) < SETTLE_MAX:
                        self._last_cursor = before
                gf.cursor = self._last_cursor
            else:
                if not self._was_pinching:
                    self._trail = []
                self._opening = False
                gf.cursor = self._smooth(grip, now)
                self._trail = [(t, c) for t, c in self._trail if now - t <= SETTLE_BACK] + [(now, gf.cursor)]
            gf.mode, gf.state = "pinch", "pinching"
            if not self._was_pinching:
                gf.pinch_started, self._was_pinching = True, True
            self._angle_s, self._rot_since = None, None
            return gf

        if self._was_pinching:
            gf.pinch_ended, self._was_pinching = True, False
        gf.cursor = self._smooth(self._cursor_point(hands[0], ratios[0]), now)

        # --- rotate -----------------------------------------------------------------------------------
        rot = next((h for h in real if self._two_finger(h)), None) if now >= self._lock_until else None
        if rot is None:
            if self._angle_s is not None and now - self._rot_seen <= ROT_GRACE:
                gf.mode, gf.state = "rotate", "rotating"         # misread for a moment: wait, do not stop
            elif self._rot_seen is None or now - self._rot_seen > ROT_GRACE:
                self._angle_s, self._rot_since = None, None
            return gf
        self._rot_seen = now
        if self._rot_since is None:
            self._rot_since = now
        if now - self._rot_since < ROT_CONFIRM:
            return gf                                    # pose not held long enough yet
        ang = math.degrees(math.atan2(rot[9][1] - rot[0][1], rot[9][0] - rot[0][0]))
        if self._angle_s is None:
            self._angle_s = ang                          # rotation starts from where the hand IS: no jump
        else:
            step = ROT_ALPHA * _wrap(ang - self._angle_s)
            self._angle_s = _wrap(self._angle_s + step)
            if abs(step) > s.rotate_deadzone:
                gf.rotate_delta = max(-MAX_ROT_STEP, min(MAX_ROT_STEP, step))
        gf.mode, gf.state = "rotate", "rotating"
        return gf

    def _no_hands(self, gf, now):
        if self._lost_since is None:
            self._lost_since = now
        gf.lost = True
        engaged = self._was_pinching or self._resize_base is not None
        if not self.paused and engaged and now - self._lost_since < LOSS_GRACE:
            # a dropped frame or two: keep holding the object where it is instead of dropping it
            if self._resize_base is not None:
                gf.mode, gf.state, gf.scale_ratio = "resize", "resizing", max(SCALE_LIMITS[0], min(SCALE_LIMITS[1], self._scale_out))
            else:
                gf.mode, gf.state = "pinch", "pinching"
            gf.cursor = self._last_cursor
            return gf
        self._finish(gf)
        self._wrists = []
        self._fx.reset(); self._fy.reset()
        self._last_cursor = None
        self._fist_pose_since, self._fist_latched = None, False
        if not self.paused:
            gf.state = "lost"
        return gf
