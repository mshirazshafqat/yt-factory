# Generic "breathe with me" scene for the Relaxation channel. Reads JOB/timeline.json (written by worker/breathe.py).
# A glowing orb grows on the in-breath, holds, and shrinks on the out-breath; colour follows the phase.
# Box breathing adds a square whose glowing dot travels one side per phase. Soft particles drift upward.
import json
import math
import random
import sys

sys.path.insert(0, BASE + "/worker")
import bpy
from mathutils import Vector
from scenekit import core, mat, geo

tl = json.load(open(JOB + "/timeline.json"))
sp = json.load(open(JOB + "/spec.json"))
S = core.Short("relax", sp["slug"], JOB, prefix="BR_")
try:
    S.sc.view_settings.look = "AgX - Punchy"
except Exception:
    pass
C = Vector((0, 0, 1.2))
COL = {"in": (0.25, 0.9, 0.85), "in2": (0.35, 1.0, 0.9), "hold": (0.62, 0.52, 1.0), "hold2": (0.62, 0.52, 1.0), "out": (0.3, 0.55, 1.0)}
SMALL, BIG = 0.5, 1.0

core_m = mat.principled("OrbCore", (0.05, 0.25, 0.25), 0.0, 0.25, emit=COL["in"], estr=1.0, unique=True)
halo_m = mat.principled("OrbHalo", (0.1, 0.3, 0.3), 0.0, 0.5, emit=COL["in"], estr=0.8, alpha=0.12, unique=True)
try:
    halo_m.surface_render_method = "BLENDED"
except Exception:
    halo_m.blend_method = "BLEND"
orb = geo.sphere(S, "Orb", 0.62, core_m, loc=tuple(C), seg=64)
halo = geo.sphere(S, "Halo", 0.95, halo_m, loc=tuple(C), seg=48)
cb, hb = mat.bsdf(core_m), mat.bsdf(halo_m)

def scale_at(t):
    s = SMALL
    for ph in tl["phases"]:
        if t < ph["start"]:
            break
        q = min(1.0, (t - ph["start"]) / max(0.01, ph["end"] - ph["start"]))
        e = 0.5 - 0.5 * math.cos(math.pi * q)
        if ph["kind"] == "in":
            s = SMALL + (0.85 - SMALL) * e if tl["pattern"] == "sigh" else SMALL + (BIG - SMALL) * e
        elif ph["kind"] == "in2":
            s = 0.85 + (BIG - 0.85) * e
        elif ph["kind"] == "out":
            s = BIG - (BIG - SMALL) * e
        # holds keep the size they reached
    return s

def colour_at(t):
    cur = COL["in"]
    for ph in tl["phases"]:
        if t >= ph["start"]:
            cur = COL[ph["kind"]]
    return cur

def step(fr, t):
    s = scale_at(t) * (1 + 0.012 * math.sin(t * 2.1))
    orb.scale = (s, s, s); halo.scale = (s * 1.05, s * 1.05, s * 1.05)
    orb.keyframe_insert("scale", frame=fr); halo.keyframe_insert("scale", frame=fr)
    c = colour_at(t)
    for b, k in ((cb, 0.9 + 0.8 * (s - SMALL)), (hb, 0.5 + 0.5 * (s - SMALL))):
        b.inputs["Emission Color"].default_value = (*c, 1)
        b.inputs["Emission Strength"].default_value = k
        b.inputs["Emission Color"].keyframe_insert("default_value", frame=fr)
        b.inputs["Emission Strength"].keyframe_insert("default_value", frame=fr)
S.bake(step, step=2)

# box breathing: a square and a dot that walks one side per phase
if tl["pattern"] == "box":
    h = 1.35
    corners = [C + Vector((-h, 0.3, -h)), C + Vector((-h, 0.3, h)), C + Vector((h, 0.3, h)), C + Vector((h, 0.3, -h))]
    line_m = mat.emissive((0.5, 0.8, 0.85), 1.2, name="SquareLine")
    for i in range(4):   # one straight piece per side (a single curve would round the corners)
        geo.tube_path(S, f"Side{i}", [corners[i], corners[(i + 1) % 4]], 0.012, line_m)
    dot = geo.sphere(S, "Dot", 0.07, mat.emissive((1.0, 1.0, 1.0), 6.0, name="DotGlow"), loc=tuple(corners[0]))
    def walk(fr, t):
        p = corners[0]
        for i, ph in enumerate(tl["phases"]):
            if ph["start"] <= t < ph["end"]:
                q = (t - ph["start"]) / (ph["end"] - ph["start"])
                a, b = corners[i % 4], corners[(i + 1) % 4]
                p = a.lerp(b, q)
                break
            if t >= ph["end"]:
                p = corners[(i + 1) % 4]
        dot.location = p
        dot.keyframe_insert("location", frame=fr)
    S.bake(walk)

# calm particles drifting up behind the orb
rng = random.Random(5)
mote_m = mat.emissive((0.6, 0.85, 0.9), 1.4, name="Mote")
for k in range(70):
    x, y, z0 = rng.uniform(-2.6, 2.6), rng.uniform(1.2, 4.0), rng.uniform(-2.0, 4.4)
    m = geo.sphere(S, f"Mote{k}", rng.uniform(0.008, 0.022), mote_m, loc=(x, y, z0), seg=8)
    sp_, ph = rng.uniform(0.05, 0.14), rng.uniform(0, 6.3)
    def drift(fr, t, m=m, x=x, y=y, z0=z0, sp_=sp_, ph=ph):
        m.location = (x + 0.08 * math.sin(t * 0.4 + ph), y, ((z0 + t * sp_ + 2.0) % 6.4) - 2.0)
        m.keyframe_insert("location", frame=fr)
    S.bake(drift, step=6)

S.shots([(0.0, (0, -6.2, 1.2), tuple(C), 34), (S.duration, (0, -5.6, 1.2), tuple(C), 36)])
S.save()
