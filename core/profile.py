"""What GESTURA has learned about the person using it (pure Python, no Qt).

Saved to profile.json next to main.py. Privacy by design:
  * only aggregate numbers are stored (averages, counts, a short log of adaptations) - never camera images,
    never landmark recordings;
  * the file stays on this computer;
  * the user can see everything on the "What GESTURA has learned" screen and reset it with one button.

The adaptive assistant (tracking/adaptive.py) reads and updates this profile, so what it learns carries over
from one session to the next: how this person pinches, which gestures they have mastered, and how long they
usually work before their arm gets tired."""
from __future__ import annotations

import json
import time
from pathlib import Path

PATH = Path(__file__).resolve().parent.parent / "profile.json"
GESTURE_NAMES = ("pinch", "move", "rotate", "resize")
LOG_LIMIT = 40
ONSET_LIMIT = 10
VERSION = 1


def _blank():
    return {
        "version": VERSION,
        "created": time.time(),
        "sessions": 0,
        "tracked_minutes": 0.0,
        # typical pinch closeness when the hand is open / pinched (thumb-index distance / hand size)
        "pinch": {"open": None, "closed": None, "samples": 0},
        # per gesture: successful uses and failed attempts, accumulated over all sessions
        "gestures": {g: {"ok": 0, "fail": 0} for g in GESTURE_NAMES},
        # minutes of continuous gesturing before the fatigue monitor saw signs of tiredness
        "fatigue_onsets": [],
        # what the assistant changed and why (newest last)
        "log": [],
    }


class UserProfile:
    def __init__(self, data=None, path=PATH):
        self.path = Path(path)
        self.data = _blank()
        if isinstance(data, dict):
            self._merge(data)

    # ---- persistence ------------------------------------------------------------------------
    @classmethod
    def load(cls, path=PATH):
        try:
            raw = json.loads(Path(path).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raw = None
        return cls(raw, path)

    def save(self):
        try:
            self.path.write_text(json.dumps(self.data, indent=2), encoding="utf-8")
        except OSError:
            pass

    def reset(self):
        """Forget everything (the user's right to erase what was learned)."""
        self.data = _blank()
        self.save()

    def _merge(self, raw):
        """Copy known keys from a saved file, ignoring anything malformed (never crash on a bad file)."""
        d = self.data
        for key in ("created", "sessions", "tracked_minutes"):
            if isinstance(raw.get(key), (int, float)):
                d[key] = raw[key]
        p = raw.get("pinch")
        if isinstance(p, dict):
            for k in ("open", "closed"):
                if isinstance(p.get(k), (int, float)):
                    d["pinch"][k] = float(p[k])
            if isinstance(p.get("samples"), int):
                d["pinch"]["samples"] = p["samples"]
        g = raw.get("gestures")
        if isinstance(g, dict):
            for name in GESTURE_NAMES:
                rec = g.get(name)
                if isinstance(rec, dict):
                    for k in ("ok", "fail"):
                        if isinstance(rec.get(k), int):
                            d["gestures"][name][k] = rec[k]
        if isinstance(raw.get("fatigue_onsets"), list):
            d["fatigue_onsets"] = [float(v) for v in raw["fatigue_onsets"] if isinstance(v, (int, float))][-ONSET_LIMIT:]
        if isinstance(raw.get("log"), list):
            d["log"] = [e for e in raw["log"] if isinstance(e, dict) and "text" in e][-LOG_LIMIT:]

    # ---- updates ------------------------------------------------------------------------------
    def start_session(self):
        self.data["sessions"] += 1

    def add_minutes(self, minutes):
        self.data["tracked_minutes"] += minutes

    def update_pinch(self, open_ratio=None, closed_ratio=None, weight=0.05):
        """Slow running average of this person's open and pinched hand (survives between sessions)."""
        p = self.data["pinch"]
        for key, value in (("open", open_ratio), ("closed", closed_ratio)):
            if value is None:
                continue
            p[key] = value if p[key] is None else (1 - weight) * p[key] + weight * value
        p["samples"] += 1

    def gesture_result(self, name, ok):
        if name in self.data["gestures"]:
            self.data["gestures"][name]["ok" if ok else "fail"] += 1

    def add_fatigue_onset(self, minutes):
        self.data["fatigue_onsets"] = (self.data["fatigue_onsets"] + [round(minutes, 1)])[-ONSET_LIMIT:]

    def log(self, text, setting=None, old=None, new=None):
        self.data["log"] = (self.data["log"] + [{"time": time.time(), "text": text, "setting": setting,
                                                 "old": old, "new": new}])[-LOG_LIMIT:]

    # ---- derived ------------------------------------------------------------------------------
    def mastery(self, name):
        """0..1 confidence that the person has mastered a gesture (a Beta(1, 1) prior keeps early guesses modest)."""
        rec = self.data["gestures"].get(name, {"ok": 0, "fail": 0})
        return (rec["ok"] + 1) / (rec["ok"] + rec["fail"] + 2)

    def mastered(self, name, min_uses=8, rate=0.8):
        rec = self.data["gestures"].get(name, {"ok": 0, "fail": 0})
        return rec["ok"] >= min_uses and self.mastery(name) >= rate

    def typical_fatigue_minutes(self):
        v = sorted(self.data["fatigue_onsets"])
        return v[len(v) // 2] if v else None

    def summary(self):
        """Plain-language lines for the 'What GESTURA has learned' screen."""
        d, out = self.data, []
        out.append(f"Sessions with hand tracking: {d['sessions']}  ·  time gesturing: {d['tracked_minutes']:.0f} min")
        p = d["pinch"]
        if p["open"] is not None and p["closed"] is not None:
            out.append(f"Your pinch: fingers {p['closed']:.2f} apart when pinched, {p['open']:.2f} when open "
                       "(relative to your hand size)")
        else:
            out.append("Your pinch: not learned yet")
        for name in GESTURE_NAMES:
            rec = d["gestures"][name]
            state = "mastered" if self.mastered(name) else ("learning" if rec["ok"] or rec["fail"] else "not used yet")
            out.append(f"{name.capitalize()}: {rec['ok']} successful, {rec['fail']} missed  -  {state}")
        t = self.typical_fatigue_minutes()
        out.append(f"Your arm usually gets tired after about {t:.0f} min of gesturing" if t is not None
                   else "Arm fatigue: no pattern yet")
        return out


profile = UserProfile.load()
