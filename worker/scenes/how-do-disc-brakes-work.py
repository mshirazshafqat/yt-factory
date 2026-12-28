# How Do Disc Brakes Work? New standard (29 Dec 2026): real CC BY model, EEVEE, fluid and air as streaks.
import math
import sys

sys.path.insert(0, BASE + "/worker")
import bpy
from mathutils import Vector
from scenekit import core, mat, flow, geo, assets, mech

S = core.Short("machine", "how-do-disc-brakes-work", JOB, prefix="DB_")
root, P = assets.import_model(S, BASE + "/assets/models/brake_disk_caliper.glb", "Brake", size=2.4, centre=(0, 0, 1.2),
    credit='"Brake Disk and Caliper" by Vladi (Sketchfab, CC BY 4.0) https://sketchfab.com/3d-models/brake-disk-and-caliper-5feda9dbf20a49cf9fd29d550e55e4b9')
part = lambda *k: [o for n, o in P.items() if n.startswith(k)]
caliper, disc = part("BrakeCalliper", "CalliperBrake"), part("polySurface")
mat.repaint(part("BrakeCalliper"), (0.75, 0.05, 0.04), metallic=0.3, rough=0.3)   # plain red paint, no lettering
C0 = Vector((-0.085, 0.09, 1.12))      # disc centre; the axle runs along X
FLUID, AIR = (1.0, 0.62, 0.1), (0.45, 0.72, 1.0)

# ---- hub with wheel studs, spinning with the disc ----
hub = S.empty("Hub", tuple(C0))
bpy.context.view_layer.update()
for o in disc:
    mw = o.matrix_world.copy(); o.parent = hub; o.matrix_world = mw
hubcap = geo.cyl(S, "HubFace", 0.3, 0.06, mat.dark_steel(), axis="X", loc=(0.2, 0, 0), parent=hub)
for k in range(5):
    a = k * 2 * math.pi / 5
    geo.cyl(S, f"Stud{k}", 0.035, 0.22, mat.chrome(), axis="X", loc=(0.3, 0.2 * math.cos(a), 0.2 * math.sin(a)), parent=hub)
ang = [0.0]
def rate(t):
    if t < 20.4: return 14.0                       # cruising
    if t < 35.7: return max(0.0, 14.0 - (t - 20.4) * 1.6)   # pads squeeze: the wheel slows to a stop
    return min(14.0, (t - 36.4) * 4.0) if t > 36.4 else 0.0  # released: spins free again
def spin(fr, t):
    ang[0] += rate(t) / core.FPS
    hub.rotation_euler.x = ang[0]
    hub.keyframe_insert("rotation_euler", index=0, frame=fr)
S.bake(spin)

# ---- pads and pistons inside the caliper (seen when the caliper fades) ----
PADC = C0 + Vector((0, -0.5, 0.68))
pad_m, pist_m = mat.principled("PadFriction", (0.12, 0.1, 0.09), 0.1, 0.85), mat.chrome()
pads = []
for side, x in ((-1, -0.40), (1, 0.24)):
    pad = geo.box(S, f"Pad{side}", (0.05, 0.5, 0.26), pad_m, loc=(x, PADC.y, PADC.z), bevel=0.01)
    pist = geo.cyl(S, f"Piston{side}", 0.11, 0.14, pist_m, axis="X", loc=(x + side * 0.095, PADC.y, PADC.z))
    pads.append((side, pad, pist, x))
for side, pad, pist, x in pads:
    for t, d in ((0, 0.06), (20.0, 0.06), (20.6, 0.0), (36.0, 0.0), (36.6, 0.06)):
        pad.location.x = x + side * d; pist.location.x = x + side * (d + 0.095)
        pad.keyframe_insert("location", index=0, frame=S.f(t)); pist.keyframe_insert("location", index=0, frame=S.f(t))
for side, pad, pist, x in pads:   # only visible while the caliper is see-through
    for o in [pad, pist]:
        for t, v in ((0, False), (18.2, True), (26.6, False), (35.7, True), (41.0, False)):
            o.hide_render = not v
            o.keyframe_insert("hide_render", frame=S.f(t))
mat.ghost(S, caliper, [(0, 1), (18.0, 1), (18.8, 0.14), (26.0, 0.14), (26.8, 1), (35.6, 1), (36.0, 0.14), (40.5, 0.14), (41.2, 1)])

# ---- heat: the disc glows as motion turns into heat, then cools ----
mat.heat(S, disc, [(0, 0), (21.0, 0), (27.5, 0.9), (31.0, 1.0), (36.0, 0.7), (43.0, 0.15)], colour=(1.0, 0.25, 0.03), max_strength=1.6)

# ---- cooling air pumped out through the vanes ----
vents = []
for k in range(24):
    a = k * 2 * math.pi / 24
    vents.append([C0 + Vector((-0.09, (0.45 + 1.0 * q) * math.cos(a + 0.6 * q), (0.45 + 1.0 * q) * math.sin(a + 0.6 * q))) for q in [i / 20 for i in range(21)]])
flow.streaks(S, "Vent", vents, colour=AIR, strength=2.2, r=0.01, dashes=3, speed=2.6, t0=31.0, t1=35.7)

# ===== Set 2 (beat 3): pedal, master cylinder, brake line =====
M = Vector((14, 0, 1.2)); S.stage(tuple(M), "Pedal")
pivot = S.empty("PedalPivot", (M.x - 1.2, M.y, M.z + 1.2))
bpy.context.view_layer.update()
arm = geo.box(S, "PedalArm", (0.08, 0.08, 1.4), mat.dark_steel(), loc=(0, 0, -0.7), parent=pivot)
geo.box(S, "PedalPad", (0.36, 0.1, 0.2), mat.rubber(), loc=(0, -0.05, -1.42), parent=pivot)
for t, a in ((0, 0.0), (11.8, 0.0), (12.6, -0.42), (18.1, -0.42), (18.6, 0.0)):
    pivot.rotation_euler.y = a
    pivot.keyframe_insert("rotation_euler", index=1, frame=S.f(t))
mc = geo.cyl(S, "MasterCyl", 0.18, 1.1, mat.alu(), axis="X", loc=(M.x + 0.1, M.y, M.z + 0.9))
geo.box(S, "Reservoir", (0.5, 0.32, 0.36), mat.plastic((0.9, 0.85, 0.7)), loc=(M.x + 0.15, M.y, M.z + 1.28), bevel=0.04)
rod = geo.cyl(S, "PushRod", 0.035, 0.7, mat.chrome(), axis="X", loc=(M.x - 0.75, M.y, M.z + 0.9))
for t, dx in ((0, 0.0), (11.8, 0.0), (12.6, 0.35), (18.1, 0.35), (18.6, 0.0)):
    rod.location.x = M.x - 0.75 + dx
    rod.keyframe_insert("location", index=0, frame=S.f(t))
line_pts = [Vector((M.x + 0.65, M.y, M.z + 0.9)), Vector((M.x + 1.3, M.y, M.z + 0.8)), Vector((M.x + 1.6, M.y, M.z + 0.1)),
            Vector((M.x + 1.6, M.y, M.z - 0.8)), Vector((M.x + 2.4, M.y, M.z - 1.2)), Vector((M.x + 3.4, M.y, M.z - 1.2))]
geo.tube_path(S, "BrakeLine", line_pts, 0.05, mat.glass_fake((0.9, 0.9, 0.95), alpha=0.25, name="LineGlass"))
def dense(pts, n=60):
    out = []
    for i in range(n + 1):
        u = i / n * (len(pts) - 1); j = min(int(u), len(pts) - 2)
        out.append(pts[j].lerp(pts[j + 1], u - j))
    return out
flow.streaks(S, "Fluid", [[p + Vector((0, 0.02 * math.sin(i * 2), 0.02 * math.cos(i * 2))) for p in dense(line_pts)] for i in range(4)],
             colour=FLUID, strength=2.6, r=0.02, dashes=6, speed=2.4, t0=12.4, t1=18.1)
# fluid arriving at the caliper pistons
feed = [[Vector((x - 0.0, PADC.y + 0.9 - 0.9 * q, PADC.z + 0.6 - 0.6 * q)) for q in [i / 20 for i in range(21)]] for x in (-0.5, 0.34)]
flow.streaks(S, "Feed", feed, colour=FLUID, strength=2.6, r=0.02, dashes=4, speed=2.4, t0=18.1, t1=21.5)

S.shots([
    (0.0, (3.6, -3.6, 2.2), tuple(C0 + Vector((0, 0, 0.2))), 36),
    (4.3, (3.2, -3.0, 1.9), tuple(C0 + Vector((0, 0, 0.2))), 40),
    (4.7, (4.4, -0.6, 1.4), tuple(C0), 40),
    (11.3, (4.0, -0.3, 1.3), tuple(C0), 44),
    (11.7, (M.x + 0.6, M.y - 5.6, M.z + 0.6), (M.x + 0.8, M.y, M.z), 30),
    (17.9, (M.x + 1.2, M.y - 5.0, M.z + 0.3), (M.x + 1.2, M.y, M.z - 0.2), 34),
    (18.2, (2.8, -3.2, 2.9), tuple(PADC), 36),
    (25.9, (2.5, -2.9, 2.7), tuple(PADC), 40),
    (26.2, (2.8, -3.4, 2.0), tuple(C0 + Vector((0, 0, 0.15))), 36),
    (30.8, (2.4, -3.0, 1.8), tuple(C0), 40),
    (31.1, (0.2, -4.6, 1.2), tuple(C0), 38),
    (35.5, (-0.2, -4.2, 1.1), tuple(C0), 40),
    (35.8, (2.8, -3.2, 2.9), tuple(PADC), 36),
    (40.6, (3.0, -3.4, 2.7), tuple(PADC), 38),
    (41.0, (3.8, -3.8, 2.3), tuple(C0 + Vector((0, 0, 0.2))), 36),
    (S.duration, (3.2, -4.2, 2.0), tuple(C0 + Vector((0, 0, 0.2))), 38),
])
S.save()
