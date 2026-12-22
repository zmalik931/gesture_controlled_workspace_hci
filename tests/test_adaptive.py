"""Automated tests for the adaptive assistant (tracking/adaptive.py) and the user profile (core/profile.py).
Run:  python tests/test_adaptive.py"""
import math
import pathlib
import random
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from core.profile import UserProfile
from core.settings import Settings
from tracking.adaptive import Adaptation, Assistant, Suggestion
from tracking.gesture_engine import GestureFrame

TMP = pathlib.Path(tempfile.mkdtemp())
DT = 1 / 30
random.seed(4)


def make():
    s = Settings.load(TMP / "missing.json")
    s._path = TMP / "s.json"
    p = UserProfile(path=TMP / "p.json")
    t = [0.0]
    a = Assistant(s, p, clock=lambda: t[0])
    return a, s, p, t


def frame(ratio=1.0, state="idle", wrist_y=0.8, shake=0.0, size=0.2, hands=1, **kw):
    x = 0.5 + random.gauss(0, shake)
    y = 0.6 + random.gauss(0, shake)
    return GestureFrame(hands=hands, mode={"pinching": "pinch"}.get(state, state), state=state, pinch_ratio=ratio,
                        wrist=(0.5, wrist_y), hand_size=size, raw_point=(x, y), **kw)


def run(a, t, frames):
    out = []
    for f in frames:
        t[0] += DT
        out += a.observe(f, t[0])
    return out


def near_miss(s):
    """Open hand -> fingers close to just above the threshold for ~0.5 s -> open again (no pinch)."""
    hover = s.pinch_on + 0.03
    return [frame(1.0)] * 10 + [frame(hover)] * 15 + [frame(1.0)] * 10


def check(name, cond, detail=""):
    print(("ok   " if cond else "FAIL ") + name + (f"   ({detail})" if detail else ""))
    if not cond:
        raise SystemExit(1)


# 1. near misses make pinching a little easier, with a stated reason
a, s, p, t = make()
start = s.pinch_on
out = []
for _ in range(4):
    out += run(a, t, near_miss(s))
ads = [o for o in out if isinstance(o, Adaptation)]
check("near misses ease the pinch", len(ads) == 1 and s.pinch_on > start, f"{start:.3f} -> {s.pinch_on:.3f}")
check("adaptation explains itself", "almost registering" in ads[0].reason)

# 2. it is rate-limited and bounded
for _ in range(60):
    run(a, t, near_miss(s))
    t[0] += 5
check("total drift is bounded", s.pinch_on <= start + 0.08 + 1e-9, f"after many near misses: {s.pinch_on:.3f}")

# 3. undo restores the value and stops the assistant pushing that way again
a, s, p, t = make()
start = s.pinch_on
for _ in range(4):
    run(a, t, near_miss(s))
a.undo()
check("undo restores the setting", abs(s.pinch_on - start) < 1e-9)
t[0] += 60
for _ in range(8):
    run(a, t, near_miss(s))
check("no re-adapting after the user said no", abs(s.pinch_on - start) < 1e-9)

# 4. brief pinches on empty space make it stricter; undo right after a gesture move counts too
a, s, p, t = make()
start = s.pinch_on
for i in range(3):
    run(a, t, [frame(1.0)] * 5 + [frame(0.1, "pinching", pinch_started=True)])
    a.event("miss", t[0])
    run(a, t, [frame(0.1, "pinching")] * 3 + [frame(1.0, pinch_ended=True)] + [frame(1.0)] * 20)
check("accidental pinches make it stricter", s.pinch_on < start, f"{start:.3f} -> {s.pinch_on:.3f}")

# 5. a setting the user changes by hand is never touched again in that session
a, s, p, t = make()
for _ in range(4):
    run(a, t, near_miss(s))
s.set("pinch_on", 0.25)
t[0] += 60
for _ in range(8):
    run(a, t, near_miss(s))
check("user override is respected", abs(s.pinch_on - 0.25) < 1e-9)

# 6. a steady, fresh user is not called tired
a, s, p, t = make()
out = run(a, t, [frame(1.0, shake=0.002) for _ in range(int(240 / DT))])           # 4 minutes
check("no fatigue false alarm in 4 steady minutes", not out, f"score {a.fatigue.score:.2f}")

# 7. arm dropping + tremor rising -> steadier cursor and a break suggestion; rest -> cursor given back
a, s, p, t = make()
smooth0 = s.cursor_smooth
run(a, t, [frame(1.0, shake=0.002) for _ in range(int(50 / DT))])                 # baseline
out = []
for k in range(int(240 / DT)):                                                     # getting tired
    out += run(a, t, [frame(1.0, wrist_y=0.8 + 0.2 * min(1, k * DT / 60), shake=0.008)])
kinds = [o.kind for o in out if isinstance(o, Suggestion)]
check("fatigue detected", "break" in kinds and s.cursor_smooth < smooth0,
      f"score {a.fatigue.score:.2f}, smoothing {smooth0:.2f} -> {s.cursor_smooth:.2f}")
check("fatigue onset saved to the profile", len(p.data["fatigue_onsets"]) == 1, f"{p.data['fatigue_onsets']}")
run(a, t, [frame(hands=0, ratio=None) for _ in range(int(120 / DT))])               # rest, hand away
out = run(a, t, [frame(1.0, shake=0.002) for _ in range(int(150 / DT))])          # fresh again
check("rested -> cursor speed restored", abs(s.cursor_smooth - smooth0) < 1e-9, f"score {a.fatigue.score:.2f}")

# 8. repeated blocked moves -> help for that gesture, then a cooldown
a, s, p, t = make()
out = []
for _ in range(4):
    t[0] += 2
    out += a.event("blocked", t[0], gesture="move")
tips = [o for o in out if not isinstance(o, Adaptation)]
check("frustration offers help for the right gesture", [o.kind for o in tips] == ["help:move"])
check("frustration switches on calm mode, announced and undoable",
      [o.setting for o in out if isinstance(o, Adaptation)] == ["calm_mode"] and a.calm_active(t[0]))
a.undo(next(o for o in out if isinstance(o, Adaptation)))
check("undoing calm mode switches it off", not a.calm_active(t[0]))
t[0] += 5
out = []
for _ in range(4):
    out += a.event("blocked", t[0], gesture="move")
check("help is not repeated during the cooldown", not out)
for _ in range(5):
    t[0] += 1
    a.event("undo", t[0])
t[0] += 100
out = []
for _ in range(5):
    t[0] += 1
    out += a.event("undo", t[0])
check("lots of undo offers the tutorial", out and out[0].action == "open_tutorial")

# 9. hints fade once a gesture is mastered and return when it starts failing
a, s, p, t = make()
check("new user sees the pinch hint", "thumb and index" in (a.hint("idle", False) or ""))
for _ in range(10):
    a.event("grab", t[0])
check("pinch hint fades when mastered", "thumb and index" not in (a.hint("idle", False) or ""),
      f"next hint: {a.hint('idle', False)}")
for _ in range(4):
    a.event("miss", t[0])
check("pinch hint returns when grabs start failing", "thumb and index" in (a.hint("idle", False) or ""))
s.set("adaptive_hints", False, save=False)
check("hints can be switched off", a.hint("idle", False) is None)

# 10. profile: survives a round trip, tolerates a broken file, can be erased
p.add_fatigue_onset(9.0)
p.save()
q = UserProfile.load(TMP / "p.json")
check("profile round trip", q.data["gestures"]["pinch"]["ok"] == 10 and q.data["fatigue_onsets"] == [9.0])
(TMP / "bad.json").write_text("{ not json", encoding="utf-8")
check("broken profile file -> fresh profile", UserProfile.load(TMP / "bad.json").data["sessions"] == 0)
q.reset()
check("reset erases what was learned", UserProfile.load(TMP / "p.json").data["gestures"]["pinch"]["ok"] == 0)
check("summary is readable", any("Pinch:" in line for line in q.summary()))

# 11. end to end with the real gesture engine: wrist / hand size / tremor fields are filled in
from tracking.gesture_engine import GestureEngine
eng = GestureEngine(Settings.load(TMP / "missing.json"))
pts = [(0.5, 0.8)] * 21
pts[9] = (0.5, 0.58)
gf = eng.update([pts], now=1.0)
check("engine reports wrist and hand size", gf.wrist == (0.5, 0.8) and math.isclose(gf.hand_size, 0.22))

print("ADAPTIVE ALL OK")
