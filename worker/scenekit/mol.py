"""Molecules: atoms, bonds, water, hydrogen bonds, linked-duplicate instancing for crowds and lattices."""
import math

import bpy
from mathutils import Vector

from . import geo, mat

RADIUS = {"H": 0.12, "O": 0.2, "C": 0.2, "N": 0.19, "Na": 0.26, "Cl": 0.25, "Fe": 0.24, "S": 0.22}


def bond(S, name, p1, p2, r=0.04, m=None, parent=None):
    p1, p2 = Vector(p1), Vector(p2)
    d = p2 - p1
    o = geo.cyl(S, name, r, d.length, m or mat.principled("Bond", (0.75, 0.75, 0.78), 0, 0.3), seg=16, parent=parent)
    o.location = (p1 + p2) / 2
    o.rotation_euler = d.to_track_quat("Z", "Y").to_euler()
    return o


def molecule(S, name, atoms, bonds=(), loc=(0, 0, 0), scale=1.0):
    """atoms: [(element, (x, y, z)), ...]; bonds: [(i, j), ...]. Returns the parent empty."""
    root = S.empty(name, loc)
    for i, (el, p) in enumerate(atoms):
        geo.sphere(S, f"{name}_{el}{i}", RADIUS.get(el, 0.2) * scale, mat.atom(el), loc=Vector(p) * scale, seg=24, parent=root)
    for k, (i, j) in enumerate(bonds):
        bond(S, f"{name}_b{k}", Vector(atoms[i][1]) * scale, Vector(atoms[j][1]) * scale, 0.04 * scale, parent=root)
    return root


def water(S, name, loc=(0, 0, 0), scale=1.0):
    """H2O with the real 104.5 degree angle; O at the origin, Hs below."""
    a = math.radians(104.5 / 2)
    d = 0.3
    return molecule(S, name, [("O", (0, 0, 0)), ("H", (d * math.sin(a), 0, -d * math.cos(a))),
                              ("H", (-d * math.sin(a), 0, -d * math.cos(a)))], [(0, 1), (0, 2)], loc, scale)


def co2(S, name, loc=(0, 0, 0), scale=1.0):
    return molecule(S, name, [("C", (0, 0, 0)), ("O", (0.36, 0, 0)), ("O", (-0.36, 0, 0))], [(0, 1), (0, 2)], loc, scale)


def dashed(S, name, p1, p2, m, dashes=6, r=0.018, parent=None):
    """Dashed glowing line (hydrogen bonds, field lines). Returns list of dash objects."""
    p1, p2 = Vector(p1), Vector(p2)
    out = []
    for i in range(dashes):
        a, b = p1.lerp(p2, (i + 0.15) / dashes), p1.lerp(p2, (i + 0.85) / dashes)
        out.append(bond(S, f"{name}_{i}", a, b, r, m, parent))
    return out


def instance(S, src_root, name, positions, rotations=None):
    """Linked duplicates of a molecule (shares meshes: fast to build and light in memory)."""
    out = []
    kids = [c for c in src_root.children]
    for i, p in enumerate(positions):
        r = S.empty(f"{name}{i}", p)
        if rotations:
            r.rotation_euler = rotations[i]
        for c in kids:
            o = c.copy()
            o.name = f"{S.P}{name}{i}_{c.name[len(S.P):]}"
            o.parent = r
            S.link(o)
        out.append(r)
    return out


def jitter(S, objs, amp=0.05, speed=1.0, seed=1, t0=0.0, t1=None, rot=True):
    """Brownian-looking wobble (thermal motion) baked per frame between t0 and t1."""
    import random
    rng = random.Random(seed)
    base = [(Vector(o.location), tuple(rng.uniform(0, 6.28) for _ in range(6))) for o in objs]
    t1 = S.duration if t1 is None else t1

    def step(fr, t):
        if not (t0 <= t <= t1):
            return
        for o, (b, ph) in zip(objs, base):
            o.location = b + Vector([amp * math.sin(speed * (1.3 + k * 0.4) * t * 6.28 + ph[k]) for k in range(3)])
            o.keyframe_insert("location", frame=fr)
            if rot:
                o.rotation_euler = [0.4 * math.sin(speed * t * 3 + ph[3 + k]) for k in range(3)]
                o.keyframe_insert("rotation_euler", frame=fr)
    S.bake(step)
