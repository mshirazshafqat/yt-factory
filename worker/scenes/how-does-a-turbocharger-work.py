# Scene build: How Does a Turbocharger Work? (run inside Blender; JOB is set by the caller)
import math
import sys

import bpy
from mathutils import Vector

sys.path.insert(0, BASE + "/worker")
import importlib
for _m in [m for m in list(sys.modules) if m.startswith("scenekit")]:
    importlib.reload(sys.modules[_m])
import scenekit as sk

S = sk.Short("machine", "how-does-a-turbocharger-work", JOB, prefix="TB_")
G, M, mech, flow = sk.geo, sk.mat, sk.mech, sk.flow
cut = M.cut()
iron = M.principled("CastIron", (0.16, 0.15, 0.14), 0.8, 0.55, bump=0.3)
hot = M.principled("HotTurbine", (0.55, 0.22, 0.08), 1, 0.35, emit=(1.0, 0.22, 0.04), estr=1.6)
alu, steel = M.alu(), M.steel()
B = S.beats
Z = 2.0
TX, CX = -0.75, 0.75

# ---- turbo core ----
tvol = G.volute(S, "TurbVolute", 0.58, 0.72, 0.30, iron, cut, axis="X", loc=(TX, 0, Z))
tvol.rotation_euler = (0, 0, math.pi)          # open side faces -X
cvol = G.volute(S, "CompVolute", 0.58, 0.72, 0.30, alu, cut, axis="X", loc=(CX, 0, Z))
twheel = G.impeller(S, "TurbWheel", 11, 0.11, 0.34, 0.30, hot, axis="X", twist=40, loc=(TX - 0.02, 0, Z))
cwheel = G.impeller(S, "CompWheel", 12, 0.10, 0.36, 0.34, alu, axis="X", twist=-45, loc=(CX + 0.02, 0, Z))
shaft = G.cyl(S, "Shaft", 0.045, 1.75, steel, axis="X", loc=(0, 0, Z))
core = G.half_tube(S, "CoreHousing", 0.11, 0.24, -0.5, 0.5, alu, cut)
core.rotation_euler = (0, math.pi / 2, 0)
core.location = (0, 0, Z)
bpy.context.view_layer.update()


def vpath(vol, reverse=False, inset=0.08, outlet=0.6, n=40):
    """Centreline of a volute (local) -> world points, from the small end to the outlet."""
    r0, r1 = 0.58, 0.72
    pts = []
    for i in range(n + 1):
        u = i / n
        a = 2 * math.pi * 0.92 * u
        R = r0 + (r1 - r0) * u
        pts.append(Vector((R * math.cos(a), R * math.sin(a), -inset)))
    a = 2 * math.pi * 0.92
    tang = Vector((-math.sin(a), math.cos(a), 0))
    pts.append(pts[-1] + tang * outlet)
    pts.append(pts[-1] + tang * 0.6)
    w = [vol.matrix_world @ p for p in pts]
    return list(reversed(w)) if reverse else w


# ---- engine block and plumbing ----
block = G.box(S, "Block", (2.3, 0.9, 0.85), alu, offset=(0, 0.35, 0.45), cut_mat=cut, bevel=0.02)
for i in range(4):
    G.cyl(S, f"Bore{i}", 0.16, 0.02, M.dark_steel(), axis="Y", offset=(-0.84 + 0.56 * i, -0.105, 0.5))
turb_in = vpath(tvol)[-1]
comp_out = vpath(cvol)[-1]
manifold = [Vector((-0.9, -0.05, 0.9)), Vector((-1.25, -0.05, 1.25)), Vector((-1.35, -0.05, 1.7)), turb_in]
G.tube_path(S, "Manifold", manifold, 0.11, iron)
cooler_c = Vector((1.75, -0.05, 0.95))
ic = G.box(S, "Intercooler", (0.5, 0.35, 0.9), alu, offset=cooler_c, bevel=0.02)
for k in range(9):
    G.box(S, f"Fin{k}", (0.52, 0.37, 0.02), M.dark_steel(), offset=(cooler_c.x, cooler_c.y, cooler_c.z - 0.4 + 0.1 * k))
intake_a = [comp_out, Vector((1.75, -0.05, 2.25)), cooler_c + Vector((0, 0, 0.45))]
intake_b = [cooler_c - Vector((0, 0, 0.45)), Vector((1.55, -0.05, 0.25)), Vector((0.9, -0.05, 0.95))]
G.tube_path(S, "PipeHot", intake_a, 0.1, alu)
G.tube_path(S, "PipeCool", intake_b, 0.1, alu)
# wastegate: flap on the manifold with a bypass pipe
wg_root = Vector((-1.35, -0.05, 1.55))
bypass = [wg_root, Vector((-1.85, -0.05, 1.45)), Vector((-2.0, -0.05, 2.0)), Vector((-2.0, -0.05, 2.9))]
G.tube_path(S, "Bypass", bypass, 0.06, iron)
flap = G.box(S, "Wastegate", (0.16, 0.16, 0.025), M.brass(), offset=(0, 0, 0))
flap.location = wg_root + Vector((-0.12, -0.12, 0))
turb_out = [Vector((TX - 0.2, 0, Z)), Vector((TX - 0.9, 0, Z)), Vector((TX - 1.4, 0, Z + 0.4)), Vector((TX - 1.6, 0, Z + 1.2))]

# ---- motion ----
t_spool = B[1][0]


def rps(t):  # visible shaft speed (real turbos are far too fast to see)
    return 0.6 + 2.6 * sk.ss((t - t_spool) / 3.0)


ang = [0.0]


def spin(fr, t):
    if fr > 1:
        ang[0] += 360 * rps(t) / sk.core.FPS
    for o in (twheel, cwheel, shaft):
        mech.key_rot(o, 0, math.radians(ang[0]), fr)
    open_ = sk.ss((t - (B[4][0] + 5.0)) / 1.0)
    mech.key_rot(flap, 1, math.radians(-70 * open_), fr)


S.bake(spin)
exh = M.emissive((1.0, 0.22, 0.02), 2.2, "Exhaust")
air_cool = M.emissive((0.08, 0.4, 1.0), 2.2, "AirCool")
air_hot = M.emissive((1.0, 0.42, 0.18), 1.8, "AirHot")
exh_path = manifold[:-1] + vpath(tvol, reverse=True)[1:] + turb_out
air_path = [Vector((CX + 1.6, 0, Z)), Vector((CX + 0.25, 0, Z))] + vpath(cvol)
flow.loop(S, "Ex", exh_path, exh, n=36, period=2.4, r=0.035, spread=0.03)
flow.loop(S, "AirIn", air_path + intake_a[1:], air_hot, n=34, period=2.6, r=0.032, spread=0.03, t0=B[3][0] - 1.0)
flow.loop(S, "AirOut", intake_b, air_cool, n=12, period=1.4, r=0.032, spread=0.03, t0=B[3][0] + 1.0)
flow.loop(S, "WG", manifold[:2] + [wg_root] + bypass[1:], exh, n=10, period=1.6, r=0.03, t0=B[4][0] + 5.6)

# ---- camera ----
S.shots([
    (0.0, (3.0, -7.4, 3.0), (0, 0, 1.5), 34), (B[0][1] - 0.8, (2.0, -6.4, 2.6), (0, 0, 1.6), 36),
    (B[1][0] + 0.9, (-4.3, -1.6, 2.4), (TX, 0, Z), 44), (B[1][1] - 0.6, (-3.9, -2.0, 2.2), (TX, 0, Z), 46),
    (B[2][0] + 0.8, (0.2, -3.4, 2.5), (0, 0, Z), 40), (B[2][1] - 0.5, (-0.2, -3.2, 2.35), (0, 0, Z), 42),
    (B[3][0] + 0.9, (4.3, -1.6, 2.4), (CX, 0, Z), 44), (B[3][0] + 5.0, (4.0, -2.4, 2.1), (CX + 0.4, 0, 1.8), 42),
    (B[3][1] - 0.4, (3.4, -4.2, 1.4), (1.2, 0, 1.0), 40),
    (B[4][0] + 1.0, (3.2, -4.4, 1.2), (1.5, 0, 1.0), 42), (B[4][0] + 4.6, (2.6, -4.6, 1.3), (1.4, 0, 1.0), 42),
    (B[4][0] + 6.0, (-3.0, -4.0, 2.0), (-1.4, 0, 1.6), 42), (B[4][1] - 0.4, (-2.6, -4.2, 2.2), (-1.5, 0, 1.8), 44),
    (B[5][0] + 1.2, (1.0, -8.2, 2.4), (0, 0, 1.4), 33), (S.duration, (-0.6, -8.6, 2.5), (0, 0, 1.4), 32)])
S.save()
