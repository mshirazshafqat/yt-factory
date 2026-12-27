# Scene build: Why Is the Sky Blue? (run inside Blender; BASE and JOB are set by the caller)
import math
import random
import sys

import bpy
from mathutils import Vector

sys.path.insert(0, BASE + "/worker")
import importlib
for _m in [m for m in list(sys.modules) if m.startswith("scenekit")]:
    importlib.reload(sys.modules[_m])
import scenekit as sk

S = sk.Short("ordinary", "why-is-the-sky-blue", JOB, prefix="SB_")
G, M, mech, flow, mol = sk.geo, sk.mat, sk.mech, sk.flow, sk.mol
B = S.beats
rng = random.Random(11)
SPECTRUM = [(1.0, 0.03, 0.02), (1.0, 0.22, 0.0), (1.0, 0.75, 0.0), (0.1, 0.9, 0.15), (0.0, 0.6, 1.0), (0.02, 0.12, 1.0), (0.35, 0.02, 1.0)]
glow = lambda c, s=2.2: M.emissive(c, s, "Light")
WARM = [glow(SPECTRUM[0]), glow(SPECTRUM[1]), glow(SPECTRUM[2])]
BLUE, VIOLET = glow(SPECTRUM[5], 2.6), glow(SPECTRUM[6], 2.6)


def ray(name, start, direction, length, m, r=0.035):
    """Light ray as a cylinder whose origin is at its start, so scaling Z grows it."""
    o = G.cyl(S, name, r, length, m, offset=(0, 0, length / 2), seg=16)
    o.location = start
    o.rotation_euler = Vector(direction).to_track_quat("Z", "Y").to_euler()
    return o


def grow(o, t0, t1):
    S.bake(lambda fr, t: mech.key_scale(o, (1, 1, max(sk.ss((t - t0) / (t1 - t0)), 0.001)), fr))


# ---------- set A: sunlight is every colour; waves (x = 0) ----------
sun = G.sphere(S, "Sun", 0.5, M.emissive((1.0, 0.92, 0.75), 6, "Sun"), loc=(-1.3, 0, 3.5))
fan_pt = Vector((0.3, 0, 2.4))
white = ray("White", sun.location, fan_pt - sun.location, (fan_pt - sun.location).length, M.emissive((1, 1, 1), 4, "White"), 0.06)
grow(white, 0.2, 1.4)
for i, c in enumerate(SPECTRUM):
    a = math.radians(-18 - i * 6.5)
    r = ray(f"Ray{i}", fan_pt, (math.cos(a), 0, math.sin(a)), 2.4, glow(c, 2.4))
    grow(r, 2.2 + 0.12 * i, 3.4 + 0.12 * i)


def wave(name, lam, amp, z, m, x0=-4.0, x1=6.0):
    pts = []
    x = x0
    while x <= x1:
        pts.append(Vector((x, 0, z + amp * math.sin(2 * math.pi * x / lam))))
        x += lam / 16
    o = G.tube_path(S, name, pts, 0.04, m)
    S.bake(lambda fr, t: mech.key_loc(o, ((t * 0.9) % lam, 0, 0), fr, (0,)))
    return o


wave("WaveRed", 1.4, 0.3, 0.1, glow(SPECTRUM[0], 2.4))
wave("WaveBlue", 0.5, 0.3, -1.0, glow(SPECTRUM[5], 2.6))

# ---------- set B: air molecules scatter blue (x = 20) ----------
CX, CZ = 20.0, 1.5
S.stage((CX, 0, CZ), "B", key=1100, rim=900, fill=300)
mols = []
for i in range(26):
    el = "O" if i % 4 == 0 else "N"
    p = Vector((CX + rng.uniform(-1.6, 1.6), rng.uniform(-0.6, 1.2), CZ + rng.uniform(-1.1, 1.1)))
    m_ = mol.molecule(S, f"{el}2_{i}", [(el, (-0.12, 0, 0)), (el, (0.12, 0, 0))], [(0, 1)], loc=p, scale=0.9)
    m_.rotation_euler = (rng.uniform(0, 3), rng.uniform(0, 3), rng.uniform(0, 3))
    mols.append(m_)
mol.jitter(S, mols, amp=0.06, speed=0.6, seed=4)
src, sink = Vector((CX - 5, 0, CZ)), Vector((CX + 5, 0, CZ))
for k, m_ in enumerate(WARM):
    flow.loop(S, f"Warm{k}", [src + Vector((0, 0, 0.08 * (k - 1))), sink + Vector((0, 0, 0.08 * (k - 1)))], m_, n=9,
              period=2.2, r=0.04, t0=B[2][1] - 0.6 + 0.2 * k, seed=20 + k)
for k in range(10):
    a = 2 * math.pi * k / 10 + rng.uniform(-0.2, 0.2)
    hit = Vector((CX + rng.uniform(-1.0, 1.0), rng.uniform(-0.3, 0.5), CZ + rng.uniform(-0.6, 0.6)))
    out = hit + Vector((3.2 * math.cos(a), rng.uniform(-1.5, 0.5), 3.2 * math.sin(a)))
    flow.loop(S, f"Blue{k}", [src, hit, out], BLUE, n=5, period=2.6, r=0.04, t0=B[3][0] + 0.3 * (k % 4), seed=40 + k)
for k in range(4):
    a = 2 * math.pi * k / 4 + 0.6
    hit = Vector((CX + rng.uniform(-0.8, 0.8), 0.1, CZ + rng.uniform(-0.5, 0.5)))
    out = hit + Vector((3.0 * math.cos(a), -0.6, 3.0 * math.sin(a)))
    flow.loop(S, f"Violet{k}", [src, hit, out], VIOLET, n=2, period=2.6, r=0.04, t0=B[4][0] + 0.2 * k, seed=60 + k)

# ---------- set C: sunset across the curve of the Earth (x = 40) ----------
EX, R = 40.0, 6.0
S.stage((EX + 2.0, 0, 0.8), "C", key=700, rim=500, fill=200)
earth_c = Vector((EX, 1.0, -R + 0.4))
G.sphere(S, "Earth", R, M.principled("Earth", (0.03, 0.1, 0.28), 0, 0.45, emit=(0.02, 0.08, 0.2), estr=0.4), loc=earth_c, seg=96)
G.sphere(S, "Atmos", R + 0.9, M.emissive((0.15, 0.4, 1.0), 0.5, "Atmos", alpha=0.12), loc=earth_c, seg=96)
obs = earth_c + Vector((0, -0.9, R)).normalized() * R
G.cyl(S, "Observer", 0.06, 0.3, M.emissive((1.0, 0.8, 0.2), 3, "Observer"), loc=obs + Vector((0, 0, 0.15)))
# noon: short path straight down; sunset: long grazing path
noon = [obs + Vector((0, 0, 3.2)), obs]
dusk = [obs + Vector((7.5, 0, 0.6)), obs + Vector((3.5, 0, 0.35)), obs]
t6 = B[5][0]
flow.loop(S, "Noon", noon, glow((1, 1, 1), 2.2), n=6, period=1.6, r=0.05, t0=t6 + 0.2, t1=t6 + 3.2)
for k, m_ in enumerate(WARM):
    flow.loop(S, f"Dusk{k}", [p + Vector((0, 0, 0.07 * (k - 1))) for p in dusk], m_, n=8, period=2.4, r=0.045, t0=t6 + 2.6 + 0.2 * k, seed=80 + k)
for k in range(6):
    start = dusk[0] + Vector((-0.5 - 0.6 * k, 0, 0.55 - 0.04 * k))
    flow.loop(S, f"DuskBlue{k}", [dusk[0], start, start + Vector((rng.uniform(-1.5, 1.5), rng.uniform(-1, 1), rng.uniform(1.5, 2.8)))],
              BLUE, n=3, period=2.0, r=0.04, t0=t6 + 2.6 + 0.15 * k, seed=90 + k)

# sky turns from navy to sunset orange during the last beat
ramp = next(n for n in S.backdrop.data.materials[0].node_tree.nodes if n.type == "VALTORGB").color_ramp
for t, col in ((t6 + 2.0, (0.02, 0.035, 0.06, 1)), (t6 + 5.0, (0.35, 0.09, 0.02, 1))):
    ramp.elements[1].color = col
    ramp.elements[1].keyframe_insert("color", frame=S.f(t))

# ---------- camera ----------
S.shots([
    (0.0, (-0.4, -6.4, 2.9), (-0.1, 0, 2.4), 40), (B[0][1] - 0.5, (0.2, -5.6, 2.5), (0.4, 0, 2.1), 42),
    (B[1][0] + 0.7, (1.0, -5.8, -0.4), (1.0, 0, -0.45), 40), (B[1][1] - 0.4, (1.4, -5.4, -0.4), (1.3, 0, -0.45), 42),
    (B[2][0] + 0.6, (CX - 0.5, -6.8, 1.9), (CX, 0, CZ), 38), (B[2][1] - 0.3, (CX, -6.2, 1.8), (CX, 0, CZ), 40),
    (B[3][1] - 0.5, (CX + 1.6, -6.0, 2.2), (CX + 0.2, 0, CZ), 38),
    (B[4][0] + 0.6, (CX - 0.4, -4.8, 1.7), (CX, 0, CZ), 42), (B[4][1] - 0.3, (CX - 0.8, -4.6, 1.8), (CX - 0.2, 0, CZ), 42),
    (B[5][0] + 0.8, (EX + 2.6, -10.5, 2.2), (EX + 2.4, 0, 0.9), 40), (S.duration, (EX + 3.2, -9.5, 1.8), (EX + 2.6, 0, 0.8), 42)])
S.save()
