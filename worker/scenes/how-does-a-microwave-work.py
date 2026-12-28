# How Does a Microwave Work? New standard (29 Dec 2026): real CC BY model, EEVEE, waves as moving streaks.
import math
import random
import sys

sys.path.insert(0, BASE + "/worker")
import bpy
from mathutils import Vector
from scenekit import core, mat, flow, geo, mol, assets

S = core.Short("ordinary", "how-does-a-microwave-work", JOB, prefix="MW_")
rng = random.Random(9)
try:
    S.sc.view_settings.look = "AgX - Punchy"
except Exception:
    pass
root, P = assets.import_model(S, BASE + "/assets/models/microwave_xyz.glb", "Oven", size=2.4, centre=(0, 0, 1.2),
    credit='"Microwave [XYZ School Homework]" by Maria Savelyeva (Sketchfab, CC BY 4.0) https://sketchfab.com/3d-models/microwave-xyz-school-homework-6e4cc39012504c99b7841314f2218e0e')
part = lambda *keys: [o for n, o in P.items() if n.startswith(keys)]
WAVE = (0.62, 0.25, 1.0)   # microwaves are invisible: shown as violet waves
mat.repaint(part("Box", "Back"), (0.42, 0.43, 0.45), metallic=0.85, rough=0.32)

# kitchen counter
geo.box(S, "Counter", (6.0, 3.4, 0.12), mat.principled("Oak", (0.36, 0.22, 0.12), 0.0, 0.45), loc=(0, 0.25, 0.57))

# ---- door closes at the start, opens again at the end (hinge on the left) ----
door = part("Door ", "Door_", "Door part", "Door side", "Door Box", "Glass", "Handle", "Lock", "Parts")
hinge = S.empty("Hinge", (-0.82, -0.37, 1.2))
bpy.context.view_layer.update()
for o in door:
    mw = o.matrix_world.copy(); o.parent = hinge; o.matrix_world = mw
for t, a in ((0, 0.0), (0.6, 0.0), (1.6, 0.50), (45.6, 0.50), (46.8, 0.0)):
    hinge.rotation_euler.z = a
    hinge.keyframe_insert("rotation_euler", index=2, frame=S.f(t))

# ---- soup bowl on the turntable; the plate turns while it cooks ----
plate = part("Plate", "Wheels")
tt = S.empty("Turntable", (-0.06, 0.13, 0.84))
bpy.context.view_layer.update()
for o in plate:
    mw = o.matrix_world.copy(); o.parent = tt; o.matrix_world = mw
bowl = geo.cyl(S, "Bowl", 0.3, 0.22, mat.ceramic(), loc=(0.0, 0.0, 0.11), r2=0.2, parent=tt)
soup = geo.cyl(S, "Soup", 0.27, 0.02, mat.principled("Soup", (0.85, 0.35, 0.08), 0.0, 0.25, coat=0.6), loc=(0.0, 0.0, 0.2), parent=tt)
spoon = geo.box(S, "Spoon", (0.04, 0.5, 0.02), mat.steel(), loc=(0.0, 0.08, 0.32), parent=tt)
spoon.rotation_euler = (0.9, 0, 0)
def turn(fr, t):
    on = 2.0 <= t <= 45.0
    tt.rotation_euler.z = (t - 2.0) * 0.9 if on else (0 if t < 2.0 else 43.0 * 0.9)
    tt.keyframe_insert("rotation_euler", index=2, frame=fr)
S.bake(turn, step=6)
lamp = part("Light ")
mat.heat(S, part("Light_", "Light Glass"), [(0, 0), (1.8, 0), (2.1, 1), (45.0, 1), (45.3, 0)], colour=(1.0, 0.85, 0.55), max_strength=12)
cl = S.point_light("CavityLamp", (-0.06, 0.2, 1.55), color=(1.0, 0.85, 0.6))
for t, e in ((0, 0), (1.8, 0), (2.1, 40), (45.0, 40), (45.3, 0)):
    cl.data.energy = e
    cl.data.keyframe_insert("energy", frame=S.f(t))

# ---- magnetron in the side compartment, waveguide into the cavity ----
MG = Vector((0.86, 0.3, 1.3))
geo.cyl(S, "Magnetron", 0.12, 0.34, mat.copper(), loc=tuple(MG))
for k in range(9):
    geo.box(S, f"Fin{k}", (0.3, 0.3, 0.012), mat.alu(), loc=(MG.x, MG.y, MG.z - 0.14 + k * 0.035))
core_glow = geo.cyl(S, "MagCore", 0.045, 0.36, mat.emissive((1.0, 0.45, 0.15), 3.0, name="MagCore"), loc=tuple(MG))
geo.box(S, "Waveguide", (0.42, 0.2, 0.12), mat.alu(), loc=(0.62, 0.3, 1.6))
mat.ghost(S, part("Box", "Back", "Menu", "Switch", "Display", "Screws", "Cord"),
          [(0, 1), (5.4, 1), (6.4, 0.12), (23.6, 0.12), (24.4, 1), (37.8, 1), (38.4, 0.25), (42.6, 0.25), (43.2, 1)])

def sine_path(a, b, amp=0.04, cycles=6, n=80, phase=0.0, axis_up=(0, 0, 1)):
    a, b = Vector(a), Vector(b); up = Vector(axis_up)
    return [a.lerp(b, k / n) + up * amp * math.sin(2 * math.pi * cycles * k / n + phase) for k in range(n + 1)]

# waves leave the magnetron and enter the cavity
guide = [sine_path((MG.x, MG.y + dy, MG.z + 0.2), (0.4, MG.y + dy, 1.6), amp=0.035, cycles=5, phase=dy * 20) for dy in (-0.05, 0, 0.05)]
flow.streaks(S, "Guide", guide, colour=WAVE, strength=4.0, r=0.01, dashes=4, speed=2.5, t0=8.0, t1=23.8)

# waves bounce around the metal box (walls x -0.75..0.62, y -0.33..0.63, z 0.75..1.66)
def bounce(seed, n=7):
    r = random.Random(seed)
    p = Vector((0.4, 0.3, 1.6)); pts = [p.copy()]
    d = Vector((r.uniform(-1, -0.3), r.uniform(-1, 1), r.uniform(-1, -0.2))).normalized()
    lo, hi = Vector((-0.72, -0.31, 0.78)), Vector((0.6, 0.6, 1.64))
    for _ in range(n):
        ts = [((hi[i] if d[i] > 0 else lo[i]) - p[i]) / d[i] for i in range(3) if abs(d[i]) > 1e-4]
        tmin = min(t for t in ts if t > 1e-4)
        p = p + d * tmin; pts.append(p.copy())
        for i in range(3):
            if abs(p[i] - lo[i]) < 1e-3 or abs(p[i] - hi[i]) < 1e-3:
                d[i] = -d[i]
    out = []
    for a, b in zip(pts, pts[1:]):
        seg = sine_path(a, b, amp=0.025, cycles=max(2, int((b - a).length * 6)), n=24, axis_up=(0, 0, 1) if abs((b - a).normalized().z) < 0.8 else (1, 0, 0))
        out += seg[1:] if out else seg
    return out
flow.streaks(S, "Bounce", [bounce(i) for i in range(7)], colour=WAVE, strength=2.4, r=0.008, dashes=10, speed=2.0, t0=12.5, t1=31.3)

# door screen: holes smaller than the waves, so they bounce back off the door
grid = mat.principled("DoorMesh", (0.03, 0.03, 0.035), 0.9, 0.4)
mesh_objs = [geo.tube_path(S, f"MeshV{i}", [Vector((-0.62 + i * 0.07, -0.385, 0.86)), Vector((-0.62 + i * 0.07, -0.385, 1.54))], 0.004, grid) for i in range(13)]
mesh_objs += [geo.tube_path(S, f"MeshH{j}", [Vector((-0.64, -0.385, 0.88 + j * 0.073)), Vector((0.24, -0.385, 0.88 + j * 0.073))], 0.004, grid) for j in range(10)]
S.sc.frame_set(S.f(10.0))        # door closed: attach the screen to the door in this position
bpy.context.view_layer.update()
for o in mesh_objs:
    mw = o.matrix_world.copy(); o.parent = hinge; o.matrix_world = mw
S.sc.frame_set(1)
door_hits = []
for i in range(6):
    x = -0.5 + i * 0.13
    a, b, c = Vector((x, 0.4, 1.3 + 0.04 * i)), Vector((x + 0.08, -0.34, 1.2)), Vector((x + 0.16, 0.45, 1.1 - 0.03 * i))
    door_hits.append(sine_path(a, b, 0.025, 5, 30)[:-1] + sine_path(b, c, 0.025, 5, 30))
flow.streaks(S, "DoorHit", door_hits, colour=WAVE, strength=3.8, r=0.009, dashes=3, speed=2.0, t0=19.0, t1=23.8)

# ===== Set 2 (beat 4): water molecules shake and heat up =====
WM = Vector((14, 0, 1.2)); S.stage(tuple(WM), "Water")
waters = [mol.water(S, f"H2O{k}", loc=tuple(WM + Vector((rng.uniform(-1.3, 1.3), rng.uniform(-0.4, 1.2), rng.uniform(-1.2, 1.2)))), scale=1.3) for k in range(16)]
for k, w in enumerate(waters):
    base, ph = w.location.copy(), rng.uniform(0, 6.3)
    def shake(fr, t, w=w, base=base, ph=ph):
        amp = 0.015 if t < 24.5 else 0.06
        w.location = base + Vector((amp * math.sin(t * 40 + ph), amp * math.sin(t * 37 + 2 * ph), amp * math.sin(t * 43 + 3 * ph)))
        w.rotation_euler = (0.4 * math.sin(t * 30 + ph) * (amp / 0.06), t * 0.5 + ph, 0.4 * math.cos(t * 33 + ph) * (amp / 0.06))
        w.keyframe_insert("location", frame=fr); w.keyframe_insert("rotation_euler", frame=fr)
    S.bake(shake)
waves2 = [sine_path((WM.x - 3.2, WM.y + rng.uniform(-0.3, 0.8), WM.z + z), (WM.x + 3.2, WM.y, WM.z + z), 0.08, 9, 140) for z in (-0.9, -0.3, 0.3, 0.9)]
flow.streaks(S, "Waves2", waves2, colour=WAVE, strength=3.4, r=0.012, dashes=5, speed=2.2, t0=23.8, t1=31.3)
for w in waters:   # molecules warm up as they shake
    mat.heat(S, [c for c in w.children], [(0, 0), (25.5, 0), (30.5, 1)], colour=(1.0, 0.3, 0.05), max_strength=1.2)

# ===== Set 3 (beat 5): only the outer inch heats; the centre warms later =====
F = Vector((28, 0, 1.0)); S.stage(tuple(F + Vector((0, 0, 0.2))), "Food")
rings = []
for i in range(6):
    r = 1.2 - i * 0.2
    rings.append(geo.cyl(S, f"Food{i}", r, 0.5 + i * 0.012, mat.principled(f"FoodRing{i}", (0.42, 0.36, 0.25), 0.0, 0.6, unique=True), loc=tuple(F)))
for i, rg in enumerate(rings):
    t_hot = 31.8 + (1.2 if i < 2 else 2.5 + i * 1.3)   # outer rings heat fast, the middle only by conduction
    mat.heat(S, [rg], [(0, 0), (t_hot - 0.6, 0), (t_hot + 0.8, 1), (42.8, 1)], colour=(1.0, 0.22, 0.02), max_strength=3.5)
inch = geo.arrow(S, "Inch", (F.x - 1.2, F.y - 1.3, F.z + 0.35), (F.x - 0.8, F.y - 1.3, F.z + 0.35), 0.02, mat.emissive((1, 1, 1), 3.0, name="InchArrow"))
food_waves = [sine_path((F.x - 2.6, F.y + dy, F.z + 0.3), (F.x - 0.85, F.y + dy, F.z + 0.3), 0.05, 6, 60) for dy in (-0.6, -0.2, 0.2, 0.6)]
flow.streaks(S, "FoodWaves", food_waves, colour=WAVE, strength=3.6, r=0.012, dashes=4, speed=2.2, t0=31.3, t1=37.8)

# ===== beat 6: done; steam rises from the soup =====
steam = []
for i in range(12):
    a = i * 0.52; x0, y0 = -0.06 + 0.15 * math.cos(a), 0.13 + 0.15 * math.sin(a)
    steam.append([Vector((x0 + 0.08 * math.sin(k * 0.5 + i), y0 + 0.05 * math.cos(k * 0.4 + i), 1.07 + k * 0.06)) for k in range(14)])
flow.streaks(S, "Steam", steam, colour=(0.9, 0.92, 0.95), strength=1.6, r=0.012, dashes=2, speed=0.8, t0=46.5, t1=S.duration)

S.shots([
    (0.0, (2.6, -4.4, 2.2), (0.0, 0.0, 1.15), 34),
    (5.2, (1.8, -3.6, 1.9), (0.0, 0.0, 1.2), 38),
    (5.6, (3.0, -2.6, 2.3), (0.6, 0.3, 1.3), 40),
    (15.2, (2.6, -2.2, 2.2), (0.5, 0.25, 1.35), 44),
    (15.6, (0.6, -3.6, 2.6), (-0.05, 0.15, 1.2), 36),
    (18.8, (0.4, -3.2, 2.3), (-0.05, 0.1, 1.2), 38),
    (19.1, (-0.6, -2.6, 1.3), (-0.2, -0.38, 1.2), 40),
    (23.6, (-0.4, -2.3, 1.25), (-0.2, -0.38, 1.2), 44),
    (23.9, (WM.x + 0.3, WM.y - 6.4, WM.z + 0.6), tuple(WM), 36),
    (31.1, (WM.x - 0.3, WM.y - 5.6, WM.z + 0.4), tuple(WM), 40),
    (31.4, (F.x - 1.0, F.y - 2.6, F.z + 4.4), tuple(F), 34),
    (37.8, (F.x + 0.4, F.y - 2.2, F.z + 4.2), tuple(F), 36),
    (38.1, (1.4, -3.0, 2.8), (-0.06, 0.13, 0.95), 40),
    (42.6, (0.8, -2.8, 2.6), (-0.06, 0.13, 0.95), 44),
    (42.9, (2.0, -4.2, 2.1), (0.0, 0.0, 1.15), 36),
    (S.duration, (2.6, -4.8, 2.3), (0.0, 0.0, 1.15), 34),
])
S.save()
