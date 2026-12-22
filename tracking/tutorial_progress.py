"""Tracks which of the four gestures the user has performed (pure Python, no Qt - easy to test).

Feed it every GestureFrame from the gesture engine with update(); it reports newly learned steps.
Tune the constants below if a gesture is too easy or too hard to "complete" in the tutorial.
"""
import math

STEPS = ("pinch", "move", "rotate", "resize")

PINCH_FRAMES = 8        # frames (~0.3 s) the pinch must be held
MOVE_DISTANCE = 0.12    # how far the pinched hand must travel (fraction of the camera image)
ROTATE_TOTAL = 30.0     # total degrees turned, with the handle or with two fingers
RESIZE_CHANGE = 0.25    # hand distance must change by 25 % (bigger or smaller)


class TutorialProgress:
    def __init__(self):
        self.reset()

    def reset(self):
        self.done = set()
        self._pinch_frames = 0
        self._start = None
        self._rotated = 0.0

    @property
    def complete(self):
        return len(self.done) == len(STEPS)

    @property
    def next_step(self):
        for step in STEPS:
            if step not in self.done:
                return step
        return None

    def update(self, gf, on_handle=False, handle_turn=0.0):
        """Returns the list of steps completed by this frame (usually empty).
        on_handle: the hand is holding the rotate handle; handle_turn: degrees turned with it in this frame."""
        newly = []

        def finish(step):
            if step not in self.done:
                self.done.add(step)
                newly.append(step)

        if gf.mode == "pinch" and not on_handle:
            self._pinch_frames += 1
            if self._pinch_frames >= PINCH_FRAMES:
                finish("pinch")
            if gf.cursor is not None:
                if self._start is None or gf.pinch_started:
                    self._start = gf.cursor
                elif math.dist(gf.cursor, self._start) >= MOVE_DISTANCE:
                    finish("move")
        else:
            self._pinch_frames = 0
            self._start = None

        turned = abs(gf.rotate_delta) if gf.mode == "rotate" else abs(handle_turn)
        if gf.mode == "rotate" or on_handle:
            self._rotated += turned
            if self._rotated >= ROTATE_TOTAL:
                finish("rotate")
        else:
            self._rotated = 0.0

        if gf.mode == "resize" and gf.scale_ratio is not None and abs(gf.scale_ratio - 1.0) >= RESIZE_CHANGE:
            finish("resize")

        return newly
