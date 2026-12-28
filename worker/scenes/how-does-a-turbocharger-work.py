# How Does a Turbocharger Work? New standard (29 Dec 2026): real CC BY model, EEVEE, airflow streaks.
import math
import sys

sys.path.insert(0, BASE + "/worker")
import bpy
from mathutils import Vector
from scenekit import core, mat, flow, assets, geo

S = core.Short("machine", "how-does-a-turbocharger-work", JOB, prefix="TB_")
root, P = assets.import_model(S, BASE + "/assets/models/basic_turbo_charger.glb", "Turbo", size=2.4, centre=(0, 0, 1.2),
    credit='"Basic Turbo Charger" by Angus Whitburn (Sketchfab, CC BY 4.0) https://sketchfab.com/3d-models/basic-turbo-charger-414dd8615bb24b798807fd187cedfe73')
part = lambda key: [o for n, o in P.items() if n.startswith(key)]
comp_w, turb_w = part("Compressor_Turbine")[0], part("Exhaust_Turbine")[0]
ex_house, comp_house = part("Exhaust_Housing") + part("Dump_Piping"), part("Compressor_Housing") + part("Clip") + part("Bolt")

AX = 1.11  # shaft height; the shaft runs along X
TC, CC = Vector((-0.56, 0.01, AX)), Vector((0.45, 0.02, AX))

# ---- both wheels spin on one shaft (spin-up in beat 1, flat out after) ----
pt, pc = assets.spin_pivot(S, turb_w, "TurbPiv"), assets.spin_pivot(S, comp_w, "CompPiv")
ang = [0.0]
def spin(fr, t):
    rate = 6 + 30 * min(1.0, t / 6.0)  # rad/s
    if t > 41.8:
        rate = 36
    ang[0] += rate / core.FPS
    for p in (pt, pc):
        p.rotation_euler.x = ang[0]
        p.keyframe_insert("rotation_euler", index=0, frame=fr)
S.bake(spin)

# ---- the shaft, glowing in beat 3 ----
shaft = geo.cyl(S, "Shaft", 0.055, 1.05, mat.emissive((0.3, 0.85, 1.0), 2.4, name="ShaftGlow"), axis="X", loc=(-0.06, 0.015, AX))
for t, s in ((0, 0.0), (15.2, 0.0), (15.6, 1.0), (20.8, 1.0), (21.3, 0.0)):
    shaft.scale = (s, s, s) if s else (0.001, 0.001, 0.001)
    shaft.keyframe_insert("scale", frame=S.f(t))

# ---- housings fade to show the wheels ----
mat.ghost(S, ex_house, [(0, 1), (7.4, 1), (8.4, 0.12), (20.9, 0.12), (21.8, 1), (36.0, 1), (36.8, 0.2), (41.6, 0.2), (42.4, 1)])
mat.ghost(S, comp_house, [(0, 1), (15.2, 1), (16.0, 0.15), (30.6, 0.15), (31.4, 1)])


# ---- flow paths ----
def around_x(c, r0, r1, a0, a1, x0, x1, n=60):
    pts = []
    for k in range(n + 1):
        q = k / n
        a, r, x = a0 + (a1 - a0) * q, r0 + (r1 - r0) * q, x0 + (x1 - x0) * q
        pts.append(Vector((x, c.y + r * math.cos(a), c.z + r * math.sin(a))))
    return pts

def exhaust_paths(n=18, seed=0):
    out = []
    for i in range(n):
        y0 = -0.55 + 0.25 * ((i * 7 + seed) % 5) / 4
        inlet = [Vector((-0.62 + 0.1 * ((i % 3) - 1), y0, -0.35 + 0.05 * (i % 4))), Vector((-0.6, y0 * 0.9, 0.2))]
        spiral = around_x(TC, 0.78, 0.12, -math.pi / 2 - 0.3, -math.pi / 2 + 2 * math.pi * 1.1 + i * 0.35, -0.62, -0.58)
        outlet = [Vector((-0.85 - 0.45 * k / 6, TC.y + 0.1 * math.cos(i), AX + 0.1 * math.sin(i))) for k in range(7)]
        out.append(inlet + spiral + outlet)
    return out

def intake_paths(n=22):
    return flow.funnel_paths((CC.x + 2.4, CC.y, CC.z), (CC.x + 0.1, CC.y, CC.z), n=n, start_radius=1.0, end_radius=0.16, axis=(-1, 0, 0))

def boost_paths(n=16):
    out = []
    for i in range(n):
        sp = around_x(CC, 0.25, 0.92, i * 0.4, i * 0.4 + 2 * math.pi * 0.9, 0.62, 0.66)
        end = sp[-1]
        rise = [Vector((end.x, end.y * (1 - k / 8) + 0.55 * k / 8, end.z + 0.9 * k / 8)) for k in range(1, 9)]
        out.append(sp + rise)
    return out

HOT, AIR, BOOST = (1.0, 0.36, 0.08), (0.45, 0.72, 1.0), (0.8, 0.93, 1.0)
flow.streaks(S, "Exh", exhaust_paths(), colour=HOT, strength=3.0, r=0.009, dashes=5, speed=3.2, t0=0.3, t1=20.9)
flow.streaks(S, "Exh2", exhaust_paths(12, 3), colour=HOT, strength=3.0, r=0.009, dashes=5, speed=3.2, t0=36.0, t1=S.duration)
flow.streaks(S, "Intake", intake_paths(), colour=AIR, strength=2.6, t0=0.3, t1=7.0)
flow.streaks(S, "Intake2", intake_paths(), colour=AIR, strength=2.6, t0=20.9, t1=30.8)
flow.streaks(S, "Boost", boost_paths(), colour=BOOST, strength=3.4, r=0.010, dashes=6, speed=4.0, t0=22.5, t1=30.8)
flow.streaks(S, "Intake3", intake_paths(16), colour=AIR, strength=2.6, t0=41.8, t1=S.duration)
flow.streaks(S, "Boost3", boost_paths(12), colour=BOOST, strength=3.4, r=0.010, dashes=6, speed=4.0, t0=41.8, t1=S.duration)

# ---- wastegate: a bypass pipe with a flap that opens at 37 s ----
steel = mat.steel()
wg_path = [Vector((-0.6, 0.45, 0.12)), Vector((-0.9, 0.95, 0.3)), Vector((-1.25, 1.05, 0.75)), Vector((-1.4, 0.6, 1.1)), Vector((-1.35, 0.1, 1.12))]
geo.tube_path(S, "Wastegate", wg_path, 0.06, steel)
flap = geo.box(S, "Flap", (0.03, 0.2, 0.2), mat.brass(), loc=(-0.9, 0.95, 0.3))
for t, a in ((0, 0.0), (36.8, 0.0), (37.4, 1.2), (41.6, 1.2), (42.2, 0.0)):
    flap.rotation_euler.z = a
    flap.keyframe_insert("rotation_euler", index=2, frame=S.f(t))
flow.streaks(S, "Bypass", [[p + Vector((0, 0.02 * math.sin(i), 0.02 * math.cos(i))) for p in wg_path] for i in range(6)],
             colour=HOT, strength=3.4, r=0.012, dashes=3, speed=3.5, t0=37.4, t1=41.6)

# ---- intercooler on its own set: hot air in, cool air out ----
IC = Vector((14, 0, 1.2))
S.stage(tuple(IC), "IC")
alu = mat.alu()
geo.box(S, "ICTankL", (0.35, 0.5, 1.4), alu, loc=(IC.x - 1.25, IC.y, IC.z), bevel=0.05)
geo.box(S, "ICTankR", (0.35, 0.5, 1.4), alu, loc=(IC.x + 1.25, IC.y, IC.z), bevel=0.05)
for k in range(26):
    geo.box(S, f"ICFin{k}", (2.15, 0.36, 0.012), alu, loc=(IC.x, IC.y, IC.z - 0.62 + k * 0.05))
ic_in = [[Vector((IC.x - 3.0 + k * 0.3, IC.y - 0.25, IC.z - 0.55 + i * 0.085)) for k in range(21)] for i in range(14)]
flow.streaks(S, "ICHot", [p[:10] for p in ic_in], colour=HOT, strength=4.0, r=0.014, t0=30.8, t1=36.0)
flow.streaks(S, "ICCool", [p[11:] for p in ic_in], colour=AIR, strength=3.5, r=0.014, t0=30.8, t1=36.0)
flow.streaks(S, "ICCore", [p[9:12] + [p[12]] for p in ic_in], colour=(0.9, 0.6, 0.5), strength=2.5, r=0.01, t0=30.8, t1=36.0)

# ---- camera: one clear view per beat ----
S.shots([
    (0.0, (4.6, -5.0, 2.7), (0.0, 0.0, 1.1), 42),
    (6.8, (3.6, -4.2, 2.2), (0.0, 0.0, 1.1), 46),
    (7.4, (-3.4, -3.3, 1.9), (-0.55, 0.0, 1.0), 48),
    (15.0, (-2.8, -2.7, 1.6), (-0.55, 0.0, 1.05), 52),
    (15.5, (0.4, -5.6, 1.9), (0.0, 0.0, 1.1), 40),
    (20.7, (0.1, -5.0, 1.7), (0.0, 0.0, 1.1), 44),
    (21.1, (4.6, -2.6, 2.0), (0.5, 0.1, 1.2), 44),
    (30.6, (4.0, -2.3, 2.4), (0.5, 0.2, 1.4), 46),
    (30.9, (IC.x - 2.8, IC.y - 4.4, IC.z + 2.2), tuple(IC), 38),
    (35.8, (IC.x + 1.6, IC.y - 4.4, IC.z + 1.8), tuple(IC), 40),
    (36.1, (-4.2, -3.2, 2.6), (-0.9, 0.4, 0.8), 40),
    (41.6, (-3.8, -2.6, 2.4), (-0.9, 0.4, 0.9), 42),
    (41.9, (5.2, -4.4, 2.6), (0.0, 0.0, 1.1), 40),
    (S.duration, (3.2, -5.6, 2.2), (0.0, 0.0, 1.1), 42),
])
S.save()
