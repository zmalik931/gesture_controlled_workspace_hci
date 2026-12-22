"""GESTURA's adaptive assistant: the "intelligent" layer on top of the gesture engine. Pure Python, no Qt.

It watches two streams and learns from them:
  * every GestureFrame from the gesture engine (pinch closeness, wrist height, fingertip tremor, timing);
  * interaction events from the 3D view (grabbed a piece, pinched empty space, move blocked, undo, ...).

Four parts:
  PinchAdapter      ADAPTIVE   - tunes pinch sensitivity to the person's hand while they work. A "near miss" (the
                                 fingers close almost far enough, hover there, then open again) is evidence the
                                 pinch is too strict; a brief pinch on empty space, or an undo straight after a
                                 gesture move, is evidence it is too easy. Changes are small, rate-limited, bounded
                                 by what was measured about this hand, and never fight the user.
  FatigueMonitor    AFFECTIVE  - estimates arm fatigue from behaviour (wrist slowly dropping, fingertip tremor
                                 rising compared with the start of the session, time with the arm raised, more
                                 missed grabs). When tired: steadier cursor, a break suggestion, then an offer of
                                 dwell-click. When rested again: the steadier cursor is given back.
  FrustrationMonitor AFFECTIVE - repeated blocked moves, missed grabs and undos in a short time raise a
                                 frustration score; above a threshold it offers help for the gesture that is
                                 causing trouble AND switches on "calm mode" for a minute: grabbing reaches
                                 further and a slipping pinch is forgiven for longer. Emotion is inferred from
                                 behaviour only - no face or voice analysis, so no extra personal data.
  MasteryTracker    ADAPTIVE   - counts successes and failures per gesture (saved in the profile) so on-screen
                                 hints fade once a gesture is mastered and come back if it starts failing again.

Mixed-initiative rules (the assistant suggests, the person decides):
  1. It never touches the furniture. It only changes interaction settings or shows suggestions.
  2. Every change is announced with the reason, and can be undone with one action.
  3. Undoing a change, or changing that setting yourself, stops the assistant adjusting it for the session.
  4. Every part can be switched off in Settings (adaptive_pinch, adaptive_smoothing, wellbeing_tips,
     adaptive_hints, calm_mode)."""
from __future__ import annotations

import math
import time
from collections import deque
from dataclasses import dataclass

# ---- pinch adapter ---------------------------------------------------------------------------------------------
NEAR_BAND = 0.07          # closeness this far above the pinch threshold counts as "almost a pinch"
NEAR_TIME = 0.35          # seconds the fingers must hover there for a near miss
FLICKER = 0.35            # a pinch on empty space shorter than this looks accidental
UNDO_AFTER_MOVE = 3.0     # an undo this soon after a gesture move suggests the move was accidental
EVIDENCE_WINDOW = 90.0    # seconds of evidence considered
NEAR_NEEDED, FALSE_NEEDED = 3, 2
PINCH_STEP = 0.015
PINCH_COOLDOWN = 25.0
PINCH_DRIFT = 0.08        # most the assistant may move pinch strictness away from where the session started
PROFILE_EVERY = 10.0

# ---- fatigue ---------------------------------------------------------------------------------------------
BASELINE_SECONDS = 45.0   # active seconds used to learn how steady/high the hand is when fresh
RECENT_SECONDS = 30.0
REST_AFTER = 5.0          # hand away this long = resting; fatigue recovers 3x faster than it builds
TIRED, VERY_TIRED, RESTED = 0.6, 0.8, 0.3
FATIGUE_COOLDOWN = 180.0
DEFAULT_ONSET_MIN = 12.0  # used until the profile has learned this person's own pattern
SMOOTH_STEP = 0.12

# ---- frustration -------------------------------------------------------------------------------------------
HALF_LIFE = 25.0
FRUSTRATED = 3.0
HELP_COOLDOWN = 90.0
CALM_SECONDS = 60.0       # how long calm mode lasts
CALM_REACH = 1.7          # calm mode: grabbing reaches this much further
CALM_STICKY = 2.0         # calm mode: a slipping pinch is forgiven this much longer
WEIGHTS = {"blocked": 1.0, "miss": 0.8, "near_miss": 0.5, "undo": 0.7, "no_selection": 1.0}

HELP = {
    "pinch": "Grabs keep missing. Move until the piece's name appears next to the cursor, then pinch.",
    "move": "Something is in the way. Steer around the other piece, or make room first. Undo puts things back.",
    "rotate": "To rotate: select a piece, pinch the round handle above it, then move your hand left or right.",
    "resize": "To resize: select a piece first, then pinch with both hands and move them apart or together.",
    "undo": "Lots of undoing. The Gesture Tutorial has practice pads for every gesture.",
}
HINTS = {
    "pinch": "Tip: point at a piece, then touch thumb and index finger to grab it",
    "move": "Tip: keep pinching and move your hand - open your fingers to drop",
    "rotate": "Tip: pinch the round handle above the piece and move left or right to turn it",
    "resize": "Tip: pinch with both hands and move them apart or together to resize",
}


@dataclass
class Adaptation:
    """A setting the assistant changed. Always shown to the user and undoable."""
    setting: str
    old: float
    new: float
    reason: str


@dataclass
class Suggestion:
    """A tip or an offer. Nothing happens unless the user accepts the action."""
    kind: str                       # break | dwell | help:<gesture>
    text: str
    action: str | None = None       # e.g. "enable_dwell", "open_tutorial"
    action_label: str | None = None


def _clamp(v, lo, hi):
    return max(lo, min(hi, v))


def _pct(values, q):
    v = sorted(values)
    return v[min(len(v) - 1, max(0, int(q * (len(v) - 1))))] if v else None


def _median(values):
    return _pct(values, 0.5)


class PinchAdapter:
    def __init__(self, a):
        self.a = a
        self.open = deque(maxlen=600)
        self.closed = deque(maxlen=300)
        self.near, self.false = deque(), deque()
        self._near_since = None
        self._was_open = False
        self._pinch_t0 = None
        self._pinch_hit = None
        self._last_change = -1e9
        self._last_profile = 0.0
        self._last_move_end = -1e9
        self.start_value = None

    def frame(self, gf, now):
        s = self.a.s
        if self.start_value is None:
            self.start_value = s.pinch_on
        if gf.pinch_started:
            self._pinch_t0, self._pinch_hit = now, None
            self._near_since = None
        if gf.pinch_ended and self._pinch_t0 is not None:
            if self._pinch_hit == "miss" and now - self._pinch_t0 < FLICKER:
                self.false.append(now)               # a blink of a pinch on nothing: probably accidental
            self._pinch_t0 = None
        r = gf.pinch_ratio
        if r is None or gf.hands == 0 or gf.paused:
            self._near_since = None
            return []
        if gf.state == "pinching" and gf.hands == 1:
            self.closed.append(r)
        elif gf.state in ("idle", "rotating") and r >= s.pinch_off:
            self.open.append(r)

        # near miss: fingers came from open, closed to just above the threshold, hovered, then opened again
        if gf.state == "idle":
            if r >= s.pinch_off:
                self._was_open = True
            if s.pinch_on <= r < s.pinch_on + NEAR_BAND and self._was_open:
                if self._near_since is None:
                    self._near_since = now
            elif r >= s.pinch_on + NEAR_BAND and self._near_since is not None:
                if now - self._near_since >= NEAR_TIME:
                    self.near.append(now)
                    self.a._gesture_result("pinch", False)
                    self.a.frustration.add("near_miss", now, "pinch")
                self._near_since = None
                self._was_open = r >= s.pinch_off
        else:
            self._near_since = None
            self._was_open = False

        if now - self._last_profile > PROFILE_EVERY and len(self.open) > 30 and len(self.closed) > 15:
            self._last_profile = now
            self.a.profile.update_pinch(_median(self.open), _median(self.closed))
        return self._decide(now)

    def event(self, name, now):
        if name in ("grab", "miss", "button") and self._pinch_t0 is not None and self._pinch_hit is None:
            self._pinch_hit = name
        elif name == "move_done":
            self._last_move_end = now
        elif name == "undo" and now - self._last_move_end < UNDO_AFTER_MOVE:
            self.false.append(now)                   # undid a gesture move straight away: it was not wanted
            self._last_move_end = -1e9

    def _decide(self, now):
        a, s = self.a, self.a.s
        for q in (self.near, self.false):
            while q and now - q[0] > EVIDENCE_WINDOW:
                q.popleft()
        if not s.adaptive_pinch or now - self._last_change < PINCH_COOLDOWN or a.locked("pinch_on"):
            return []
        n, f = len(self.near), len(self.false)
        direction = 0
        if n >= NEAR_NEEDED and n > f:
            direction = +1                           # easier: a larger threshold
        elif f >= FALSE_NEEDED and f > n:
            direction = -1                           # stricter
        if not direction or a.blocked_direction("pinch_on", direction):
            return []
        old = s.pinch_on
        new = old + direction * PINCH_STEP
        new = _clamp(new, self.start_value - PINCH_DRIFT, self.start_value + PINCH_DRIFT)
        # stay inside what was measured about this hand
        closed_hi = _pct(self.closed, 0.9) if len(self.closed) >= 15 else None
        open_lo = _pct(self.open, 0.1) if len(self.open) >= 30 else None
        if direction < 0 and closed_hi is not None:
            new = max(new, closed_hi + 0.02)         # a normal pinch must still register
        if direction > 0 and open_lo is not None:
            new = min(new, open_lo - 0.15 - 0.02)    # an open hand must still clearly release
        if abs(new - old) < 0.004:
            return []
        self._last_change = now
        self.near.clear()
        self.false.clear()
        reason = ("pinches were almost registering" if direction > 0 else "accidental grabs were happening")
        word = "easier" if direction > 0 else "stricter"
        return [a.change("pinch_on", new, f"Pinch made a little {word} - {reason}")]


class FatigueMonitor:
    def __init__(self, a):
        self.a = a
        self.active = 0.0                 # seconds with the arm raised (decays while resting)
        self.total_active = 0.0
        self.base_jit, self.base_y = [], []
        self.recent = deque()             # (t, jitter, wrist_y_norm)
        self.pts = deque(maxlen=3)
        self.last_t = None
        self.absent_since = None
        self.score = 0.0
        self.parts = {}
        self.tired = False
        self._last_prompt = -1e9
        self._dwell_offered = False
        self._smoothing_given = None      # (old, new) if the cursor was steadied because of fatigue

    def frame(self, gf, now):
        dt = 0.0 if self.last_t is None else _clamp(now - self.last_t, 0.0, 0.2)
        self.last_t = now
        if gf.hands == 0 or gf.wrist is None or not gf.hand_size:
            if self.absent_since is None:
                self.absent_since = now
            if now - self.absent_since > REST_AFTER:
                self.active = max(0.0, self.active - 3 * dt)
            self.pts.clear()
            return self._evaluate(now)
        self.absent_since = None
        if gf.paused:
            return []
        self.active += dt
        self.total_active += dt
        size = max(gf.hand_size, 1e-3)
        self.pts.append(gf.raw_point)
        jit = None
        if len(self.pts) == 3 and dt < 0.1:
            (x0, y0), (x1, y1), (x2, y2) = self.pts
            jit = math.hypot(x2 - 2 * x1 + x0, y2 - 2 * y1 + y0) / size   # high-frequency shake, not deliberate motion
        y = gf.wrist[1] / size
        if self.total_active < BASELINE_SECONDS:
            if jit is not None:
                self.base_jit.append(jit)
            self.base_y.append(y)
        else:
            self.recent.append((now, jit, y))
            while self.recent and now - self.recent[0][0] > RECENT_SECONDS:
                self.recent.popleft()
        return self._evaluate(now)

    def _evaluate(self, now):
        a, s = self.a, self.a.s
        if len(self.base_jit) < 30 or len(self.recent) < 60:
            return []
        jits = [j for _t, j, _y in self.recent if j is not None]
        bj = max(_median(self.base_jit), 1e-4)
        drop = (_median([y for _t, _j, y in self.recent]) - _median(self.base_y))   # in hand-lengths; down is +
        onset = a.profile.typical_fatigue_minutes() or DEFAULT_ONSET_MIN
        fails = a.frustration.count(("miss", "near_miss"), now, 60.0)
        self.parts = {
            "lower arm": _clamp(drop / 0.8, 0, 1),
            "shakier hand": _clamp((_median(jits) / bj - 1.0) / 1.0, 0, 1) if jits else 0.0,
            "time with arm raised": _clamp(self.active / 60.0 / onset, 0, 1),
            "missed grabs": _clamp(fails / 6.0, 0, 1),
        }
        w = {"lower arm": 0.3, "shakier hand": 0.3, "time with arm raised": 0.25, "missed grabs": 0.15}
        raw = sum(w[k] * v for k, v in self.parts.items())
        self.score += 0.003 * (raw - self.score)         # slow (~10 s time constant): fatigue is a trend
        out = []
        if not s.wellbeing_tips and not s.adaptive_smoothing:
            return out
        if self.score >= TIRED and not self.tired and now - self._last_prompt > FATIGUE_COOLDOWN:
            self.tired, self._last_prompt = True, now
            a.profile.add_fatigue_onset(self.total_active / 60.0)
            top = sorted(((v, k) for k, v in self.parts.items() if k != "time with arm raised"), reverse=True)[0][1]
            if s.adaptive_smoothing and not a.locked("cursor_smooth") and s.cursor_smooth > 0.3:
                old = s.cursor_smooth
                ad = a.change("cursor_smooth", old - SMOOTH_STEP, f"Cursor steadied - your arm seems tired ({top})")
                self._smoothing_given = (old, ad.new)
                out.append(ad)
            if s.wellbeing_tips:
                out.append(Suggestion("break", "Your arm seems tired. Rest it on the desk for a minute - "
                                               "tracking waits for you."))
        elif (self.score >= VERY_TIRED and not self._dwell_offered and not s.dwell_click and s.wellbeing_tips
              and now - self._last_prompt > 30):
            self._dwell_offered, self._last_prompt = True, now
            out.append(Suggestion("dwell", "Still tiring? Dwell-click presses buttons by holding the cursor still - "
                                           "no pinching needed.", "enable_dwell", "Turn on dwell-click"))
        elif self.score <= RESTED and self.tired:
            self.tired = False
            given = self._smoothing_given
            self._smoothing_given = None
            if given and abs(s.cursor_smooth - given[1]) < 1e-6 and not a.locked("cursor_smooth"):
                out.append(a.change("cursor_smooth", given[0], "Cursor speed restored - you seem rested"))
        return out


class FrustrationMonitor:
    def __init__(self, a):
        self.a = a
        self.events = deque()             # (t, name, gesture)
        self._last_help = -1e9

    def add(self, name, now, gesture=None):
        self.events.append((now, name, gesture))
        while self.events and now - self.events[0][0] > 6 * HALF_LIFE:
            self.events.popleft()

    def count(self, names, now, window):
        return sum(1 for t, n, _g in self.events if n in names and now - t <= window)

    def score(self, now):
        return sum(WEIGHTS.get(n, 0.5) * 0.5 ** ((now - t) / HALF_LIFE) for t, n, _g in self.events)

    def check(self, now):
        if not self.a.s.wellbeing_tips or now - self._last_help < HELP_COOLDOWN:
            return []
        if self.score(now) < FRUSTRATED:
            return []
        blame = {}
        for t, n, g in self.events:
            key = g or n
            blame[key] = blame.get(key, 0.0) + WEIGHTS.get(n, 0.5) * 0.5 ** ((now - t) / HALF_LIFE)
        top = max(blame, key=blame.get)
        self._last_help = now
        self.events.clear()
        if top == "undo":
            out = [Suggestion("help:undo", HELP["undo"], "open_tutorial", "Open tutorial")]
        else:
            out = [Suggestion(f"help:{top}", HELP.get(top, HELP["undo"]))]
        calm = self.a.start_calm(now)
        return out + ([calm] if calm else [])


class Assistant:
    """Facade used by the UI: feed it frames and events, show what it returns."""

    def __init__(self, settings, profile, clock=time.monotonic):
        self.s, self.profile, self.clock = settings, profile, clock
        self.recent = {g: deque(maxlen=10) for g in HINTS}
        self.history: list[Adaptation] = []
        self._expected = {}                  # values the assistant set; a different value = the user changed it
        self._locked = set()
        self._blocked = set()                # (setting, direction) the user rejected by undoing
        self.pinch = PinchAdapter(self)
        self.fatigue = FatigueMonitor(self)
        self.frustration = FrustrationMonitor(self)
        self._session_start = None
        self.calm_until = None               # calm mode is on until this time
        self.calm_count = 0
        self._rot_total = 0.0
        self._resize_from = None

    # ---- session -----------------------------------------------------------------------------------
    def start_session(self):
        self._session_start = self.clock()
        self.profile.start_session()

    def end_session(self):
        if self._session_start is not None:
            self.profile.add_minutes((self.clock() - self._session_start) / 60.0)
            self._session_start = None
        self.profile.save()

    # ---- inputs ---------------------------------------------------------------------------------------
    # ---- calm mode (affect-aware) ------------------------------------------------------------------------
    def start_calm(self, now):
        """The person seems frustrated: make grabbing easier for a minute. Announced, undoable, can be turned off."""
        if not self.s.calm_mode or self.blocked_direction("calm_mode", 1) or self.calm_active(now):
            return None
        self.calm_until, self.calm_count = now + CALM_SECONDS, self.calm_count + 1
        ad = Adaptation("calm_mode", 0.0, 1.0, "This looked frustrating, so grabbing is easier for a minute")
        self.history.append(ad)
        self.profile.log(ad.reason, "calm_mode", 0, 1)
        return ad

    def calm_active(self, now=None):
        now = self.clock() if now is None else now
        if self.calm_until is not None and (now >= self.calm_until or not self.s.calm_mode):
            self.calm_until = None
            self.profile.log("Calm mode ended - assistance back to normal", "calm_mode", 1, 0)
        return self.calm_until is not None

    def calm_left(self, now=None):
        now = self.clock() if now is None else now
        return max(0.0, self.calm_until - now) if self.calm_active(now) else 0.0

    def observe(self, gf, now=None):
        now = self.clock() if now is None else now
        self.calm_active(now)
        self._detect_user_changes()
        out = self.pinch.frame(gf, now)
        out += self.fatigue.frame(gf, now)
        out += self.frustration.check(now)
        return out

    def event(self, name, now=None, gesture=None, **info):
        """Interaction events from the view:
        grab / miss / button        what a pinch landed on
        move_done(moved=bool)       a gesture drag ended
        rotate_done(degrees=float)  a rotation gesture ended
        resize_done(changed=bool)   a two-hand resize ended
        blocked(gesture=...)        a move/rotate/resize was stopped by a collision
        no_selection(gesture=...)   rotate/resize attempted with nothing selected
        undo"""
        now = self.clock() if now is None else now
        self.pinch.event(name, now)
        if name == "grab":
            self._gesture_result("pinch", True)
        elif name == "miss":
            self._gesture_result("pinch", False)
            self.frustration.add("miss", now, "pinch")
        elif name == "move_done" and info.get("moved"):
            self._gesture_result("move", True)
        elif name == "rotate_done":
            if abs(info.get("degrees", 0.0)) >= 10:
                self._gesture_result("rotate", True)
        elif name == "resize_done":
            if info.get("changed"):
                self._gesture_result("resize", True)
        elif name == "blocked":
            self._gesture_result(gesture or "move", False)
            self.frustration.add("blocked", now, gesture or "move")
        elif name == "no_selection":
            self._gesture_result(gesture, False)
            self.frustration.add("no_selection", now, gesture)
        elif name == "undo":
            self.frustration.add("undo", now, None)
        return self.frustration.check(now)

    def _gesture_result(self, gesture, ok):
        if gesture in self.recent:
            self.recent[gesture].append(ok)
            self.profile.gesture_result(gesture, ok)

    # ---- adaptive hints ------------------------------------------------------------------------------
    def needs_help(self, gesture):
        """Show a hint while a gesture is not mastered yet, or when it recently started failing again."""
        recent = self.recent.get(gesture, ())
        struggling = len(recent) >= 4 and sum(1 for ok in list(recent)[-5:] if not ok) >= 3
        return struggling or not self.profile.mastered(gesture)

    def hint(self, state, has_selection, dragging=False):
        if not (self.s.adaptive_hints and self.s.show_hints):
            return None
        if state == "pinching" and dragging and self.needs_help("move"):
            return HINTS["move"]
        if state != "idle":
            return None
        order = ("pinch", "rotate", "resize") if not has_selection else ("rotate", "resize", "move")
        for g in order:
            if self.needs_help(g):
                return HINTS[g]
        return None

    # ---- settings changes (always reversible, never against the user) --------------------------------------
    def change(self, setting, value, reason):
        old = getattr(self.s, setting)
        self.s.set(setting, value)
        new = getattr(self.s, setting)
        self._expected[setting] = new
        ad = Adaptation(setting, old, new, reason)
        self.history.append(ad)
        self.profile.log(reason, setting, round(old, 3), round(new, 3))
        return ad

    def undo(self, ad=None):
        """Put a setting back. The assistant will not push that setting the same way again this session."""
        if ad is None:
            if not self.history:
                return None
            ad = self.history[-1]
        if ad in self.history:
            self.history.remove(ad)
        if ad.setting == "calm_mode":                # not a stored setting: just switch calm mode off
            self.calm_until = None
            self._blocked.add(("calm_mode", 1))
            self.profile.log(f"You undid: {ad.reason}", "calm_mode", 1, 0)
            return ad
        self.s.set(ad.setting, ad.old)
        self._expected[ad.setting] = getattr(self.s, ad.setting)
        self._blocked.add((ad.setting, 1 if ad.new > ad.old else -1))
        self.profile.log(f"You undid: {ad.reason}", ad.setting, round(ad.new, 3), round(ad.old, 3))
        if ad.setting == "cursor_smooth":
            self.fatigue._smoothing_given = None
        return ad

    def locked(self, setting):
        return setting in self._locked

    def blocked_direction(self, setting, direction):
        return (setting, direction) in self._blocked

    def _detect_user_changes(self):
        for setting, value in list(self._expected.items()):
            if abs(getattr(self.s, setting) - value) > 1e-6:
                self._locked.add(setting)            # the user set it themselves: hands off for this session
                del self._expected[setting]

    def accept(self, action):
        """The user accepted a suggestion's action button."""
        if action == "enable_dwell":
            self.s.set("dwell_click", True)
            self.profile.log("You turned on dwell-click after a fatigue suggestion")
            return True
        return False
