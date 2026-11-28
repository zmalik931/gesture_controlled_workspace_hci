import sys, math, random, tempfile, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from core.settings import Settings
from tracking.gesture_engine import GestureEngine, FIST_HOLD

tmp = pathlib.Path(tempfile.mkdtemp()) / "s.json"
def eng():
    s = Settings.load(tmp); s._path = tmp
    s.set("dominant_hand", "right", save=False)
    return GestureEngine(s)

def hand(pinch=False, fist=False, two=False, x=0.5, y=0.8, rot=0.0, noise=0.0, gap=None):
    pts = [(x, y)] * 21
    pts = list(pts)
    m = {5: (x - .06, y - .2), 9: (x, y - .22), 13: (x + .05, y - .2), 17: (x + .09, y - .17)}
    for k, v in m.items(): pts[k] = v
    def tip(mcp, ext):
        mx, my = m[mcp]; f = 2.0 if ext else 1.0
        return (x + (mx - x) * f, y + (my - y) * f)
    for t, mc, e in ((8, 5, not fist), (12, 9, not fist), (16, 13, not fist and not two), (20, 17, not fist and not two)):
        pts[t] = tip(mc, e)
    if two: pts[16] = tip(13, False); pts[20] = tip(17, False)
    if gap is not None:
        pts[4] = (pts[8][0] - gap, pts[8][1] + gap)
    else:
        pts[4] = (pts[8][0] + .01, pts[8][1] + .01) if pinch else (x - .15, y - .1)
    if rot:
        a = math.radians(rot); c, s = math.cos(a), math.sin(a)
        pts = [(x + (px - x) * c - (py - y) * s, y + (px - x) * s + (py - y) * c) for px, py in pts]
    if noise:
        pts = [(px + random.gauss(0, noise), py + random.gauss(0, noise)) for px, py in pts]
    return pts

DT = 1 / 30
class Clock:
    t = 0.0
    def tick(self): self.t += DT; return self.t
ck = Clock()
def run(e, frames_fn, n):
    out = []
    for i in range(n):
        out.append(e.update(frames_fn(i), now=ck.tick()))
    return out

# 1 -- single noisy frame never selects; confirmed pinch starts once ---------------------------------
e = eng(); run(e, lambda i: [hand()], 10)
fs = run(e, lambda i: [hand(pinch=(i == 3))], 8)
assert not any(f.pinch_started for f in fs), "one noisy pinch frame must not select"
fs = run(e, lambda i: [hand()], 6)
fs = run(e, lambda i: [hand(pinch=True)], 40)
assert sum(f.pinch_started for f in fs) == 1, [f.pinch_started for f in fs]
first = next(i for i, f in enumerate(fs) if f.pinch_started)
assert first <= 3, first
assert all(f.mode == "pinch" for f in fs[first:]), "held pinch stays pinching"
fs = run(e, lambda i: [hand()], 6)
assert sum(f.pinch_ended for f in fs) == 1
print("1 debounce ok")

# 2 -- hysteresis: noise around the threshold must not chatter --------------------------------------------
random.seed(1)
e = eng(); run(e, lambda i: [hand()], 10)
def borderline(i):
    # ratio hovering around pinch_on (0.30) with noise
    target = 0.30 + random.uniform(-0.03, 0.03)
    return [hand(gap=target * 0.22 / math.sqrt(2))]
fs = run(e, borderline, 200)
starts = sum(f.pinch_started for f in fs); ends = sum(f.pinch_ended for f in fs)
print("   borderline chatter: starts", starts, "ends", ends)
assert starts <= 3 and ends <= 3
print("2 hysteresis ok")

# 3 -- dropped frames keep the drag; real loss ends it; reappearing pinched does nothing ---------------------------
e = eng(); run(e, lambda i: [hand()], 8); run(e, lambda i: [hand(pinch=True)], 6)
last = run(e, lambda i: [hand(pinch=True)], 1)[0]
fs = run(e, lambda i: [], 4)                                    # 4 frames = 133 ms < grace
assert not any(f.pinch_ended for f in fs) and all(f.mode == "pinch" and f.lost for f in fs), [(f.mode, f.pinch_ended) for f in fs]
assert fs[-1].cursor == last.cursor or fs[-1].cursor is not None
fs = run(e, lambda i: [hand(pinch=True)], 3)
assert not any(f.pinch_started for f in fs), "recovering after a dropped frame is not a new pinch"
fs = run(e, lambda i: [], 15)                                   # 500 ms: real loss
assert sum(f.pinch_ended for f in fs) == 1 and fs[-1].state == "lost" and fs[-1].mode == "idle"
fs = run(e, lambda i: [hand(pinch=True)], 30)
assert not any(f.pinch_started for f in fs), "reappearing already pinched must not grab"
fs = run(e, lambda i: [hand()], 20)
fs = run(e, lambda i: [hand(pinch=True)], 6)
assert sum(f.pinch_started for f in fs) == 1, "after opening the hand, pinching works again"
print("3 tracking loss ok")

# 4 -- no cursor jump when the pinch closes ----------------------------------------------------------------------------
e = eng(); run(e, lambda i: [hand(x=0.4)], 30)
closing = [0.60, 0.50, 0.40, 0.30, 0.22, 0.10, 0.06, 0.06]
fs = []
for r in closing:
    fs += run(e, lambda i, r=r: [hand(x=0.4, gap=r * 0.22 / math.sqrt(2))], 1)
cur = [f.cursor for f in fs if f.cursor]
jumps = [math.hypot(a[0] - b[0], a[1] - b[1]) for a, b in zip(cur, cur[1:])]
print("   max cursor step while closing the pinch: %.4f" % max(jumps))
assert max(jumps) < 0.03
print("4 no jump ok")

# 5 -- cursor filter: steady at rest, quick when moving ------------------------------------------------------------------------
random.seed(2)
e = eng()
fs = run(e, lambda i: [hand(x=0.5, noise=0.004)], 120)
raw_std = 0.004
xs = [f.cursor[0] for f in fs[30:]]
mean = sum(xs) / len(xs); sd = math.sqrt(sum((v - mean) ** 2 for v in xs) / len(xs))
print("   resting jitter: input sd %.4f -> output sd %.4f" % (raw_std, sd))
assert sd < raw_std * 0.7
e = eng(); run(e, lambda i: [hand(x=0.3)], 30)
fs = run(e, lambda i: [hand(x=0.3 + min(0.3, 0.3 * (i + 1) / 6))], 12)          # 0.3 move in 0.2 s
tail = fs[-1].cursor[0]; target = 0.6 - 0.12
print("   after a fast 0.3 move: cursor x=%.3f (index tip target %.3f), lag after 0.4s" % (tail, target))
assert tail > 0.3 - 0.12 + 0.27
print("5 filter ok")

# 6 -- resize + the pinching hand left afterwards must not start dragging -----------------------------------------------------------------
e = eng(); run(e, lambda i: [hand(x=0.3), hand(x=0.7)], 10)
fs = run(e, lambda i: [hand(pinch=True, x=0.3), hand(pinch=True, x=0.7)], 6)
assert sum(f.resize_started for f in fs) == 1 and fs[-1].mode == "resize"
fs = run(e, lambda i: [hand(pinch=True, x=0.2 - 0.0 * i), hand(pinch=True, x=0.8)], 10)
print("   scale ratio after moving hands apart: %.2f" % fs[-1].scale_ratio)
assert 1.3 < fs[-1].scale_ratio < 1.5
fs = run(e, lambda i: [hand(pinch=True, x=0.3)], 30)             # second hand leaves; first keeps pinching
assert sum(f.resize_ended for f in fs) == 1
assert not any(f.pinch_started for f in fs) and all(f.mode != "pinch" for f in fs[5:]), "resize end must not drag"
run(e, lambda i: [hand(x=0.3)], 8)
fs = run(e, lambda i: [hand(pinch=True, x=0.3)], 6)
assert sum(f.pinch_started for f in fs) == 1
print("6 resize ok")

# 7 -- rotation: held pose required, no jump, smoothed, clamped --------------------------------------------------------------------------------------
e = eng(); run(e, lambda i: [hand()], 10)
fs = run(e, lambda i: [hand(two=True)], 3)
assert all(f.rotate_delta == 0 and f.mode != "rotate" for f in fs), "pose must be held first"
fs = run(e, lambda i: [hand(two=True)], 8)
assert fs[-1].mode == "rotate" and all(f.rotate_delta == 0 for f in fs), "no rotation without turning"
fs = run(e, lambda i: [hand(two=True, rot=3.0 * (i + 1))], 20)  # 3 degrees / frame
total = sum(f.rotate_delta for f in fs)
print("   turned 60 deg -> engine reports %.1f deg" % total)
assert 40 < total <= 62
big = run(e, lambda i: [hand(two=True, rot=60 + 150)], 1)[0]    # sudden 150 degree glitch
assert abs(big.rotate_delta) <= 20.0001
print("7 rotation ok")

# 8 -- pause: brief closure ignored, hold toggles, resume does not grab ---------------------------------------------------------------------------------------
e = eng(); run(e, lambda i: [hand()], 10)
fs = run(e, lambda i: [hand(fist=(i < 2))], 10)
assert not any(f.pause_toggled for f in fs) and not any(f.fist_progress for f in fs), "a 60 ms closure is ignored"
fs = run(e, lambda i: [hand(fist=True)], int(FIST_HOLD * 30) + 6)
assert sum(f.pause_toggled for f in fs) == 1 and e.paused and fs[-1].mode == "paused"
fs = run(e, lambda i: [hand(pinch=True)], 15)
assert all(f.mode == "paused" and f.cursor is None for f in fs), "paused = nothing moves"
fs = run(e, lambda i: [hand(fist=True)], int(FIST_HOLD * 30) + 6)
assert sum(f.pause_toggled for f in fs) == 1 and not e.paused
fs = run(e, lambda i: [hand(pinch=True)], 15)
assert not any(f.pinch_started for f in fs), "resuming with a pinched hand must not grab"
print("8 pause ok")

# 9 -- both hands: left and right pinch work ----------------------------------------------------------------------------------------------------------------------------
for dom in ("right", "left"):
    e = eng(); e.s.set("dominant_hand", dom, save=False)
    run(e, lambda i: [hand(x=0.7)], 8)
    fs = run(e, lambda i: [hand(pinch=True, x=0.7)], 6)
    assert sum(f.pinch_started for f in fs) == 1
print("9 both hands ok")
print("ENGINE ALL OK")
