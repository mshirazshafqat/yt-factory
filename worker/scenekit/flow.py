"""Flows: particles streaming along a path (air, fuel, water, electrons, heat)."""
import random

from mathutils import Vector

from . import geo, mech


def _along(pts, u):
    """Point at fraction u along a polyline."""
    segs = [(a, b, (b - a).length) for a, b in zip(pts, pts[1:])]
    total = sum(s[2] for s in segs)
    d = u * total
    for a, b, L in segs:
        if d <= L:
            return a.lerp(b, d / L if L else 0)
        d -= L
    return pts[-1]


def stream(S, name, path, m, n=16, r=0.035, windows=None, travel=0.4, seed=7, spread=0.0, phase_fn=None):
    """n particles move along path (list of points).
    windows: [(t_start, t_end), ...] when the stream runs; or phase_fn(t) -> 0..1 progress (None = idle).
    Each particle starts at its own offset and takes `travel` of the window to cross; hidden otherwise."""
    rng = random.Random(seed)
    pts = [Vector(p) for p in path]
    parts = []
    for i in range(n):
        o = geo.sphere(S, f"{name}{i}", r * (0.8 + 0.4 * rng.random()), m, seg=12)
        off = Vector((rng.uniform(-spread, spread), rng.uniform(-spread, spread), rng.uniform(-spread, spread)))
        parts.append((o, (1 - travel) * i / n, off))

    def progress(t):
        if phase_fn:
            return phase_fn(t)
        for a, b in windows or []:
            if a <= t <= b:
                return (t - a) / (b - a)
        return None

    def step(fr, t):
        q = progress(t)
        for o, q0, off in parts:
            u = None if q is None else (q - q0) / travel
            if u is not None and 0 < u < 1:
                mech.key_loc(o, _along(pts, u) + off, fr)
                mech.key_scale(o, 1.0, fr)
            else:
                mech.key_loc(o, pts[0], fr)
                mech.key_scale(o, 0.001, fr)
    S.bake(step)
    return [p[0] for p in parts]


def loop(S, name, path, m, n=24, period=2.0, r=0.03, t0=0.0, t1=None, seed=3, spread=0.0, scale_fn=None):
    """Continuous flow: n particles evenly spaced along path, each taking `period` seconds to travel it,
    looping between t0 and t1 (hidden outside). scale_fn(t) -> 0..1 thins or fades the flow."""
    rng = random.Random(seed)
    pts = [Vector(p) for p in path]
    t1 = S.duration if t1 is None else t1
    parts = []
    for i in range(n):
        o = geo.sphere(S, f"{name}{i}", r * (0.8 + 0.4 * rng.random()), m, seg=12)
        off = Vector((rng.uniform(-spread, spread), rng.uniform(-spread, spread), rng.uniform(-spread, spread)))
        parts.append((o, i / n, off, rng.random()))

    def step(fr, t):
        live = t0 <= t <= t1
        k = 1.0 if scale_fn is None else scale_fn(t)
        for o, q0, off, keep in parts:
            u = ((t - t0) / period + q0) % 1.0
            vis = live and keep < k
            mech.key_loc(o, _along(pts, u) + off, fr)
            mech.key_scale(o, 1.0 if vis else 0.001, fr)
    S.bake(step)
    return [p[0] for p in parts]
