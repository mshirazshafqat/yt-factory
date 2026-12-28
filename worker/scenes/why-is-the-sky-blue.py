# Why Is the Sky Blue? New standard (29 Dec 2026): EEVEE, studio light, light as moving streaks.
import math
import random
import sys

sys.path.insert(0, BASE + "/worker")
import bpy
from mathutils import Vector
from scenekit import core, mat, flow, geo, mol

S = core.Short("ordinary", "why-is-the-sky-blue", JOB, prefix="SK_")
rng = random.Random(4)
try:
    S.sc.view_settings.look = "AgX - Punchy"   # keep the spectrum colours saturated
except Exception:
    pass
SPECTRUM = [(1.0, 0.08, 0.05), (1.0, 0.42, 0.04), (1.0, 0.85, 0.1), (0.2, 1.0, 0.25), (0.15, 0.55, 1.0), (0.25, 0.2, 1.0), (0.55, 0.15, 1.0)]
BLUE, RED, WHITE = (0.2, 0.55, 1.0), (1.0, 0.18, 0.06), (1.0, 0.97, 0.9)

def line(a, b, n=30, wob=0.0, seed=0):
    a, b = Vector(a), Vector(b)
    r = random.Random(seed)
    return [a.lerp(b, k / n) + Vector((0, r.uniform(-wob, wob), r.uniform(-wob, wob))) * (0 < k < n) for k in range(n + 1)]

# ===== Set 1 (beat 1): sunlight through a prism becomes every colour =====
sun = geo.sphere(S, "Sun", 0.55, mat.emissive((1.0, 0.92, 0.75), 9.0, name="SunGlow"), loc=(-1.3, 0.6, 3.9))
prism_m = mat.glass_fake((0.85, 0.92, 1.0), alpha=0.28)
bpy.ops.mesh.primitive_cylinder_add(vertices=3, radius=0.55, depth=0.9, location=(0.0, 0, 1.6), rotation=(math.pi / 2, 0, 0))
prism = bpy.context.active_object; prism.name = S.P + "Prism"; prism.data.materials.append(prism_m)
geo.tube_path(S, "PrismEdge", [Vector((0.0 + 0.55 * math.cos(a), -0.46, 1.6 + 0.55 * math.sin(a))) for a in (math.pi / 2, math.pi / 2 + 2.094, math.pi / 2 + 4.189, math.pi / 2)],
              0.008, mat.emissive((0.9, 0.95, 1.0), 2.0, name="EdgeGlow"))
flow.streaks(S, "White1", [line((-1.15, dy, 3.6 + dz), (-0.25, dy, 1.75 + dz)) for dy in (-0.05, 0, 0.05) for dz in (-0.05, 0, 0.05)],
             colour=WHITE, strength=4.0, r=0.012, dashes=3, speed=1.6, t0=0.0, t1=6.6)
fan = []
for i, c in enumerate(SPECTRUM):
    ang = math.radians(-38 - i * 4.0)
    end = Vector((0.35, 0, 1.45)) + Vector((math.cos(ang), 0, math.sin(ang))) * 3.2
    fan.append((c, [line((0.35, dy, 1.45), end, 30) for dy in (-0.05, -0.017, 0.017, 0.05)]))
for i, (c, paths) in enumerate(fan):
    flow.streaks(S, f"Fan{i}", paths, colour=c, strength=2.2, r=0.02, dashes=3, speed=1.6, t0=1.6, t1=6.6)

# ===== Set 2 (beat 2): long red waves, short blue waves =====
W = Vector((14, 0, 1.2)); S.stage(tuple(W), "Waves")
def wave(z, lam, amp, n=220, L=9.0):
    return [Vector((W.x - L / 2 + L * k / n, W.y, W.z + z + amp * math.sin(2 * math.pi * (L * k / n) / lam))) for k in range(n + 1)]
red_w = geo.tube_path(S, "RedWave", wave(0.55, 1.6, 0.32), 0.05, mat.emissive(RED, 1.4, name="RedWave"))
blue_w = geo.tube_path(S, "BlueWave", wave(-0.55, 0.42, 0.32), 0.05, mat.emissive((0.1, 0.4, 1.0), 1.4, name="BlueWave"))
for o, lam in ((red_w, 1.6), (blue_w, 0.42)):  # waves travel to the right; loop by one wavelength
    def go(fr, t, o=o, lam=lam):
        o.location.x = (t * 0.9) % lam
        o.keyframe_insert("location", index=0, frame=fr)
    S.bake(go)

# ===== Set 3 (beats 3-5): white light meets nitrogen and oxygen; blue scatters everywhere =====
M = Vector((28, 0, 1.2)); S.stage(tuple(M), "Mol")
mols = []
for k in range(14):
    loc = M + Vector((rng.uniform(-1.6, 1.6), rng.uniform(-0.6, 1.4), rng.uniform(-1.4, 1.4)))
    el = "N" if k % 5 else "O"   # air is about 78 % nitrogen, 21 % oxygen
    mols.append(mol.molecule(S, f"Air{k}", [(el, (-0.11, 0, 0)), (el, (0.11, 0, 0))], [(0, 1)], loc=tuple(loc), scale=1.0))
for k, m in enumerate(mols):
    base = m.location.copy(); ph = rng.uniform(0, 6.28)
    def drift(fr, t, m=m, base=base, ph=ph):
        m.location = base + Vector((0.05 * math.sin(t * 1.3 + ph), 0.05 * math.cos(t * 1.1 + ph), 0.05 * math.sin(t * 0.9 + 2 * ph)))
        m.rotation_euler = (t * 0.6 + ph, t * 0.4, 0)
        m.keyframe_insert("location", frame=fr); m.keyframe_insert("rotation_euler", frame=fr)
    S.bake(drift, step=4)
beam = [line((M.x - 6, dy, M.z + dz), (M.x + 0.0, dy, M.z + dz)) for dy in (-0.06, 0, 0.06) for dz in (-0.06, 0, 0.06)]
flow.streaks(S, "WhiteIn", beam, colour=WHITE, strength=4.0, r=0.013, dashes=3, speed=1.6, t0=13.6, t1=39.5)
# red and orange carry on almost straight
flow.streaks(S, "RedOn", [line((M.x, dy, M.z), (M.x + 6, dy * 3, M.z - 0.2), wob=0.02, seed=i) for i, dy in enumerate((-0.05, 0, 0.05))],
             colour=(1.0, 0.35, 0.08), strength=2.0, r=0.013, dashes=3, speed=1.6, t0=20.2, t1=39.5)
# blue bounces off in every direction
burst = []
for i in range(40):
    d = Vector((rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-1, 1))).normalized()
    burst.append(line(tuple(M), tuple(M + d * rng.uniform(2.2, 3.4)), 24))
flow.streaks(S, "BlueOut", burst, colour=BLUE, strength=2.0, r=0.011, dashes=2, speed=1.4, t0=21.0, t1=39.5)
violet = []
for i in range(10):
    d = Vector((rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-1, 1))).normalized()
    violet.append(line(tuple(M), tuple(M + d * 2.6), 24))
flow.streaks(S, "VioletOut", violet, colour=(0.55, 0.15, 1.0), strength=1.8, r=0.009, dashes=2, speed=1.4, t0=31.9, t1=39.5)

# ===== Set 4 (beat 6): sunset, light crosses much more air =====
X0 = 150.0
E = Vector((X0, 0, -38.0)); S.stage((X0, 0, 1.2), "Earth", backdrop=False, key=60, rim=80, fill=0)
earth = geo.sphere(S, "Earth", 38.0, mat.principled("Ocean", (0.004, 0.012, 0.03), 0.0, 0.85), loc=tuple(E), seg=128)
atmo = geo.sphere(S, "Atmo", 39.2, mat.emissive((0.25, 0.5, 1.0), 0.6, name="AtmoGlow", alpha=0.10), loc=tuple(E), seg=128)
am = atmo.material_slots[0].material
try:
    am.surface_render_method = "BLENDED"
except Exception:
    am.blend_method = "BLEND"
viewer = Vector((X0, 0, 0.05))
geo.sphere(S, "You", 0.08, mat.emissive((1, 1, 1), 3.0, name="YouDot"), loc=tuple(viewer))
sun2 = geo.sphere(S, "Sun2", 0.6, mat.emissive((1.0, 0.3, 0.04), 5.0, name="SunsetGlow"), loc=(X0 + 6.5, 3.0, 0.55))
low = line((X0 + 6.0, 2.77, 0.55), tuple(viewer + Vector((0, 0, 0.03))), 40)
flow.streaks(S, "LowBeam", [[p + Vector((0, dy, 0)) for p in low] for dy in (-0.04, 0, 0.04)], colour=(1.0, 0.4, 0.1), strength=2.4, r=0.014,
             dashes=3, speed=1.6, t0=39.5, t1=S.duration)
peel = []
for k in range(14):
    p = Vector(low[3 + k * 2])
    d = Vector((rng.uniform(-0.3, 0.3), rng.uniform(-1, 1), rng.uniform(0.3, 1))).normalized()
    peel.append(line(tuple(p), tuple(p + d * 1.4), 12))
flow.streaks(S, "BluePeel", peel, colour=BLUE, strength=2.0, r=0.009, dashes=2, speed=1.4, t0=40.5, t1=S.duration)

# ===== camera =====
S.shots([
    (0.0, (0.2, -7.4, 2.0), (-0.1, 0, 1.9), 30),
    (6.2, (0.5, -6.4, 1.8), (0.0, 0, 1.7), 33),
    (6.5, (W.x, W.y - 7.5, W.z + 0.4), tuple(W), 34),
    (13.4, (W.x + 0.5, W.y - 6.8, W.z + 0.3), tuple(W), 36),
    (13.7, (M.x - 4.0, M.y - 5.0, M.z + 1.0), tuple(M + Vector((-1.5, 0, 0))), 32),
    (20.0, (M.x - 2.6, M.y - 4.4, M.z + 0.8), tuple(M), 36),
    (20.3, (M.x - 1.0, M.y - 6.4, M.z + 1.8), tuple(M), 30),
    (31.7, (M.x + 1.2, M.y - 6.0, M.z + 1.2), tuple(M), 32),
    (39.3, (M.x + 0.6, M.y - 5.4, M.z + 0.8), tuple(M), 34),
    (39.6, (X0 - 1.8, -3.4, 1.0), (X0 + 3.0, 1.4, 0.5), 28),
    (S.duration, (X0 - 1.2, -2.8, 0.7), (X0 + 3.2, 1.6, 0.5), 32),
])
S.save()
