"""Footprint maths so furniture cannot be pushed through other furniture or walls (pure Python, no Qt)."""
from __future__ import annotations

import math

from core.furniture_catalog import half_extents

FLOOR_X, FLOOR_Z = 3.95, 2.95       # usable floor (the walls stand just outside this)
MARGIN = 0.03


def footprint(kind, x, z, rotation, scale):
    hx, _h, hz = half_extents(kind)
    return x, z, hx * scale, hz * scale, math.radians(rotation)


def _axes(angle):
    c, s = math.cos(angle), math.sin(angle)
    # glRotatef(angle, 0, 1, 0) turns local +x towards -z
    return (c, -s), (s, c)


def _corners(fp):
    cx, cz, hx, hz, a = fp
    ax, az = _axes(a)
    return [(cx + sx * hx * ax[0] + sz * hz * az[0], cz + sx * hx * ax[1] + sz * hz * az[1])
            for sx in (-1, 1) for sz in (-1, 1)]


def overlap(a, b, margin=MARGIN):
    """Separating-axis test for two oriented rectangles."""
    for fp in (a, b):
        for axis in _axes(fp[4]):
            pa = [p[0] * axis[0] + p[1] * axis[1] for p in _corners(a)]
            pb = [p[0] * axis[0] + p[1] * axis[1] for p in _corners(b)]
            if max(pa) + margin <= min(pb) or max(pb) + margin <= min(pa):
                return False
    return True


def inside_floor(fp):
    return all(abs(x) <= FLOOR_X and abs(z) <= FLOOR_Z for x, z in _corners(fp))


def fits(items, kind, x, z, rotation, scale, ignore=None):
    """True when the footprint is on the floor and touches no other item (except `ignore`)."""
    fp = footprint(kind, x, z, rotation, scale)
    if not inside_floor(fp):
        return False
    return not any(overlap(fp, footprint(o.kind, o.x, o.z, o.rotation, o.scale))
                   for o in items if o is not ignore)


def find_free_spot(items, kind, rotation=0.0, scale=1.0, prefer=(0.0, 0.8)):
    """Nearest free floor position to `prefer`; falls back to `prefer` when the room is full."""
    spots = [(x / 10, z / 10) for x in range(-35, 36, 4) for z in range(-25, 26, 4)]
    spots.sort(key=lambda p: (p[0] - prefer[0]) ** 2 + (p[1] - prefer[1]) ** 2)
    for x, z in spots:
        if fits(items, kind, x, z, rotation, scale):
            return x, z
    return prefer
