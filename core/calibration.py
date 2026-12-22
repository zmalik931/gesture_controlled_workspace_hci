"""Quick first-run calibration (about 20 seconds) - pure Python so it can be tested without a camera.

Steps (each lasts STEP_SECONDS):
  1. PINCH  - pinch and open your thumb and finger a few times  -> sets how strict the pinch detector is
  2. REACH  - sweep your hand to the edges you can comfortably reach -> sets the reach margin
Feed every GestureFrame to Calibrator.feed(); read .result() when done()."""
from __future__ import annotations

from dataclasses import dataclass

from core.settings import LIMITS

STEP_SECONDS = 8.0
STEPS = ("pinch", "reach")
MIN_FRAMES = 25


def _pct(values, q):
    v = sorted(values)
    return v[min(len(v) - 1, max(0, int(q * (len(v) - 1))))]


@dataclass
class CalibrationResult:
    ok: bool
    message: str
    pinch_on: float | None = None
    cursor_margin: float | None = None


class Calibrator:
    def __init__(self):
        self.step = 0
        self._t0 = None
        self.ratios, self.xs, self.ys = [], [], []
        self.messages = []
        self.pinch_on = self.cursor_margin = None

    @property
    def current(self):
        return STEPS[self.step] if self.step < len(STEPS) else None

    def done(self):
        return self.step >= len(STEPS)

    def progress(self, now):
        if self._t0 is None or self.done():
            return 0.0
        return min(1.0, (now - self._t0) / STEP_SECONDS)

    def feed(self, ratio, cursor, now):
        """ratio: thumb-index distance / palm size (None when no hand); cursor: (x, y) in 0..1 or None."""
        if self.done():
            return
        if self._t0 is None:
            self._t0 = now
        if self.current == "pinch" and ratio is not None:
            self.ratios.append(ratio)
        if self.current == "reach" and cursor is not None:
            self.xs.append(cursor[0])
            self.ys.append(cursor[1])
        if now - self._t0 >= STEP_SECONDS:
            self._finish_step()
            self._t0 = now

    def _finish_step(self):
        if self.current == "pinch":
            if len(self.ratios) < MIN_FRAMES:
                self.messages.append("Not enough hand data for the pinch step - is your hand in view?")
            else:
                closed, opened = _pct(self.ratios, 0.10), _pct(self.ratios, 0.90)
                if opened < closed * 1.5 or opened - closed < 0.15:
                    self.messages.append("I could not see a clear pinch - open and close thumb and finger fully.")
                else:
                    lo, hi = LIMITS["pinch_on"]
                    self.pinch_on = max(lo, min(hi, closed + 0.4 * (opened - closed)))
        else:
            if len(self.xs) < MIN_FRAMES:
                self.messages.append("Not enough hand data for the reach step - is your hand in view?")
            else:
                reach = min(_pct(self.xs, 0.05), _pct(self.ys, 0.05), 1 - _pct(self.xs, 0.95), 1 - _pct(self.ys, 0.95))
                lo, hi = LIMITS["cursor_margin"]
                self.cursor_margin = max(lo, min(hi, reach))
        self.step += 1

    def result(self) -> CalibrationResult:
        if self.pinch_on is None and self.cursor_margin is None:
            return CalibrationResult(False, " ".join(self.messages) or "Nothing could be measured.")
        parts = []
        if self.pinch_on is not None:
            parts.append(f"pinch sensitivity {self.pinch_on:.2f}")
        if self.cursor_margin is not None:
            parts.append(f"reach margin {self.cursor_margin:.2f}")
        msg = "Measured " + " and ".join(parts) + "."
        if self.messages:
            msg += " " + " ".join(self.messages)
        return CalibrationResult(True, msg, self.pinch_on, self.cursor_margin)
