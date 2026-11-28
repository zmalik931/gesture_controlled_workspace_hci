"""Camera + ray maths shared by the 3D view (mouse and hand cursor use the same code)."""
import math

import numpy as np

CAMERA_EYE = (0.0, 6.2, 8.2)
CAMERA_TARGET = (0.0, 0.4, 0.2)
FOV = 45.0


def screen_ray(ndc_x, ndc_y, aspect, eye=CAMERA_EYE, target=CAMERA_TARGET, fov=FOV):
    eye = np.array(eye, float)
    f = np.array(target, float) - eye
    f /= np.linalg.norm(f)
    r = np.cross(f, (0.0, 1.0, 0.0)); r /= np.linalg.norm(r)
    u = np.cross(r, f)
    t = math.tan(math.radians(fov) / 2)
    d = f + r * (ndc_x * t * aspect) + u * (ndc_y * t)
    return eye, d / np.linalg.norm(d)


def ray_plane_y(o, d, y=0.0):
    if abs(d[1]) < 1e-9:
        return None
    t = (y - o[1]) / d[1]
    return None if t < 0 else o + d * t


def ray_item_distance(o, d, x, z, rotation_deg, scale, hx, height, hz):
    """Distance along the ray to the item's (rotated, scaled) box, or None."""
    a = math.radians(rotation_deg)
    c, s = math.cos(a), math.sin(a)
    p = (o[0] - x, o[1], o[2] - z)

    def local(v):  # inverse of glRotatef(rotation, 0, 1, 0), then undo scale
        return np.array([v[0] * c - v[2] * s, v[1], v[0] * s + v[2] * c]) / scale

    lo_, ld = local(p), local(d)
    tmin, tmax = -math.inf, math.inf
    for k, (lo, hi) in enumerate(((-hx, hx), (0.0, height), (-hz, hz))):
        if abs(ld[k]) < 1e-9:
            if lo_[k] < lo or lo_[k] > hi:
                return None
        else:
            t1, t2 = (lo - lo_[k]) / ld[k], (hi - lo_[k]) / ld[k]
            if t1 > t2:
                t1, t2 = t2, t1
            tmin, tmax = max(tmin, t1), min(tmax, t2)
            if tmin > tmax:
                return None
    return None if tmax < 0 else max(tmin, 0.0)


# ---- orbit camera --------------------------------------------------------------------
DEFAULT_YAW, DEFAULT_PITCH, DEFAULT_DIST = 0.0, 36.0, 10.6
YAW_LIMIT, PITCH_RANGE, DIST_RANGE = 80.0, (18.0, 70.0), (6.5, 17.0)


def orbit_eye(yaw_deg, pitch_deg, dist, target=CAMERA_TARGET):
    """Camera position on a sphere around the room, looking at `target`."""
    y, p = math.radians(yaw_deg), math.radians(pitch_deg)
    return (target[0] + dist * math.sin(y) * math.cos(p),
            target[1] + dist * math.sin(p),
            target[2] + dist * math.cos(y) * math.cos(p))
