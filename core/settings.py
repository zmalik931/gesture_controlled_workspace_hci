"""User-adjustable interaction settings, saved to settings.json next to main.py.

Everything that changes how gestures *feel* lives here, so the Settings page can change it live
(the gesture engine, 3D view and practice pads read these values on every frame)."""
from __future__ import annotations

import json
from dataclasses import dataclass, fields
from pathlib import Path

PATH = Path(__file__).resolve().parent.parent / "settings.json"

LIMITS = {
    "pinch_on": (0.18, 0.45),
    "cursor_smooth": (0.15, 1.0),
    "rotate_gain": (0.3, 2.0),
    "rotate_deadzone": (0.0, 3.0),
    "cursor_margin": (0.04, 0.25),
    "grid_size": (0.1, 0.5),
    "break_minutes": (0, 30),
    "dwell_seconds": (0.5, 2.5),
    "sound_volume": (0.0, 1.0),
}


BOOLS = ("rotate_reverse", "snap_grid", "snap_rotation", "show_hints", "avoid_overlap", "dwell_click",
         "calibrated", "calibration_prompted", "show_welcome", "reduce_motion", "large_ui", "high_contrast",
         "sound_feedback", "adaptive_pinch", "adaptive_smoothing", "wellbeing_tips", "adaptive_hints", "calm_mode", "autosave")


def _clean(name, value):
    if name in BOOLS:
        return bool(value)
    if name == "dominant_hand":
        return value if value in ("left", "right") else "right"
    lo, hi = LIMITS[name]
    value = max(lo, min(hi, float(value)))
    return int(round(value)) if name == "break_minutes" else value


@dataclass
class Settings:
    pinch_on: float = 0.30          # higher = pinch triggers more easily
    cursor_smooth: float = 0.55     # higher = cursor follows the hand faster (but shakier)
    rotate_gain: float = 1.0        # rotation speed multiplier
    rotate_reverse: bool = False    # flip rotation direction
    rotate_deadzone: float = 0.4    # ignore hand turns smaller than this (degrees per frame)
    cursor_margin: float = 0.10     # camera-edge margin: higher = smaller arm movements reach the edges
    dominant_hand: str = "right"    # which hand wins when two hands are visible
    snap_grid: bool = False
    grid_size: float = 0.25
    snap_rotation: bool = False     # snap rotation to 15 degree steps
    break_minutes: int = 10         # 0 = no break reminders
    show_hints: bool = True
    avoid_overlap: bool = True      # furniture cannot be pushed through other furniture
    dwell_click: bool = False       # hold the hand cursor on a button instead of pinching it
    dwell_seconds: float = 1.0      # how long the hold takes
    calibrated: bool = False        # the quick calibration has been done
    calibration_prompted: bool = False
    show_welcome: bool = True       # show the welcome screen when the app starts
    reduce_motion: bool = False     # turn off fades and animations (accessibility)
    large_ui: bool = False          # bigger text everywhere (applies at the next start)
    high_contrast: bool = False     # stronger text and border colours (applies at the next start)
    sound_feedback: bool = True     # short sounds for grab, drop, undo, blocked moves...
    sound_volume: float = 0.5       # 0 = silent, 1 = loudest
    # intelligent assistance (tracking/adaptive.py) - every part can be switched off
    adaptive_pinch: bool = True     # tune pinch sensitivity to your hand while you work
    adaptive_smoothing: bool = True  # steady the cursor when your arm seems tired
    wellbeing_tips: bool = True     # suggest breaks / help when you seem tired or stuck
    adaptive_hints: bool = True     # hints fade once you master a gesture
    calm_mode: bool = True          # when you seem stuck, grabbing is made easier for a minute
    autosave: bool = True           # saved projects are saved again every minute while they change

    def __post_init__(self):
        self._listeners = []
        self._path = PATH

    # derived values -------------------------------------------------------------
    @property
    def pinch_off(self):
        return self.pinch_on + 0.15      # release threshold (hysteresis)

    @property
    def rotation_sign(self):
        return -1.0 if self.rotate_reverse else 1.0

    # change handling ------------------------------------------------------------
    def on_change(self, callback):
        self._listeners.append(callback)

    def set(self, name, value, save=True):
        if name not in {f.name for f in fields(self)}:
            raise KeyError(name)
        value = _clean(name, value)
        if getattr(self, name) == value:
            return
        setattr(self, name, value)
        if save:
            self.save()
        for cb in list(self._listeners):
            cb()

    def reset(self):
        for f in fields(self):
            setattr(self, f.name, f.default)
        self.save()
        for cb in list(self._listeners):
            cb()

    def save(self):
        try:
            data = {f.name: getattr(self, f.name) for f in fields(self)}
            self._path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        except OSError:
            pass

    @classmethod
    def load(cls, path=PATH):
        values = {}
        try:
            raw = json.loads(Path(path).read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                names = {f.name for f in fields(cls)}
                for key, val in raw.items():
                    if key in names:
                        try:
                            values[key] = _clean(key, val)
                        except (TypeError, ValueError):
                            pass
        except (OSError, ValueError):
            pass
        s = cls(**values)
        s._path = Path(path)
        return s


settings = Settings.load()
