# Why Does Ice Float? New standard (29 Dec 2026): real ice in Cycles for the hook, EEVEE molecules after.
import math
import random
import sys

sys.path.insert(0, BASE + "/worker")
import bpy
from mathutils import Vector
from scenekit import core, mat, geo, mol

S = core.Short("ordinary", "why-does-ice-float", JOB, prefix="IC_")
rng = random.Random(11)
CYAN = (0.3, 0.85, 1.0)
bond_m = mat.emissive(CYAN, 2.2, name="HBond")

# ===== Set 1 (beat 1, Cycles): a real ice cube floating in open water =====
S.stage((0, 0, 1.2), "Ice", in_reflections=False)
geo.box(S, "Water", (9, 9, 1.2), mat.water_real(), loc=(0, 0, 0.6))
cubes = []
for k, (x, y, r) in enumerate(((0.0, 0.0, 0.5), (0.85, 0.6, 1.1), (-0.8, 0.9, 2.0))):
    bpy.ops.mesh.primitive_cube_add(size=0.6 if k == 0 else 0.42, location=(x, y, 1.12 if k == 0 else 1.14))
    c = bpy.context.active_object
    c.name = f"{S.P}Cube{k}"; c.data.materials.append(mat.ice_real()); c.rotation_euler = (0.08, 0.12, r)
    b = c.modifiers.new("bev", "BEVEL"); b.width = 0.05; b.segments = 4
    cubes.append(c)
for k, c in enumerate(cubes):   # gentle bob on the surface
    z0 = c.location.z
    def bob(fr, t, c=c, z0=z0, k=k):
        c.location.z = z0 + 0.015 * math.sin(t * 1.6 + k)
        c.rotation_euler.z += 0.0
        c.keyframe_insert("location", index=2, frame=fr)
    S.bake(bob, step=3)
S.cycles_shot(0.0, 5.5)

# ===== Set 2 (beat 2): one molecule, and the hydrogen bond to the next =====
A = Vector((14, 0, 1.2)); S.stage(tuple(A), "One")
w1 = mol.water(S, "W1", loc=tuple(A + Vector((-0.6, 0, 0.2))), scale=2.6)
w2 = mol.water(S, "W2", loc=tuple(A + Vector((2.8, 0, -1.6))), scale=2.6)
for t, p in ((0, A + Vector((2.8, 0, -1.6))), (10.0, A + Vector((2.8, 0, -1.6))), (12.4, A + Vector((0.95, 0, -1.25)))):
    w2.location = p; w2.keyframe_insert("location", frame=S.f(t))
for t, r in ((0, 0.0), (17.9, 0.6)):
    w1.rotation_euler.y = r; w1.keyframe_insert("rotation_euler", index=1, frame=S.f(t))
h_pos = A + Vector((-0.6, 0, 0.2)) + Vector((0.3 * math.sin(math.radians(52.25)), 0, -0.3 * math.cos(math.radians(52.25)))) * 2.6
dash = mol.dashed(S, "HB", h_pos + Vector((0.12, 0, -0.08)), A + Vector((0.95, 0, -1.25)) + Vector((-0.2, 0, 0.12)), bond_m, dashes=5, r=0.035)
for d in dash:
    for t, v in ((0, False), (12.8, True)):
        d.hide_render = not v; d.keyframe_insert("hide_render", frame=S.f(t))

# ===== Set 3 (beats 3-5): liquid tumbling, then freezing into rings of six =====
L = Vector((30, 0, 1.2)); S.stage(tuple(L), "Many")
a = 0.62   # honeycomb spacing
sites = []
for i in range(-3, 4):          # honeycomb: hexagon centres on a triangular grid, molecules on the corners
    for j in range(-3, 4):
        c = Vector((i * a * 1.5, 0, (j + 0.5 * (i % 2)) * a * math.sqrt(3)))
        for k in range(6):
            p = c + Vector((a * math.cos(math.radians(60 * k)), 0, a * math.sin(math.radians(60 * k))))
            if all((p - q).length > 0.05 for q in sites):
                sites.append(p)
sites = sorted(sites, key=lambda p: p.length)[:24]
liquid = [Vector((rng.uniform(-1.25, 1.25), rng.uniform(-0.35, 0.35), rng.uniform(-1.4, 1.4))) for _ in sites]
mols = [mol.water(S, f"M{k}", loc=tuple(L + liquid[k]), scale=1.0) for k in range(len(sites))]
phase = [tuple(rng.uniform(0, 6.3) for _ in range(6)) for _ in mols]
ease = lambda x: 0 if x <= 0 else 1 if x >= 1 else x * x * (3 - 2 * x)
def move(fr, t):
    f = ease((t - 26.2) / 3.0)
    rise = 0.9 * ease((t - 38.0) / 3.5)
    for k, m in enumerate(mols):
        ph = phase[k]
        amp = 0.14 * (1 - f) + 0.015 * f
        j = Vector((amp * math.sin(t * 2.3 + ph[0]), amp * math.sin(t * 2.0 + ph[1]), amp * math.sin(t * 2.6 + ph[2])))
        m.location = L + liquid[k].lerp(sites[k], f) + j + Vector((0, 0, rise))
        spinr = 1 - f
        m.rotation_euler = (ph[3] + t * 1.5 * spinr, ph[4] + t * 1.2 * spinr, ph[5])
        m.keyframe_insert("location", frame=fr); m.keyframe_insert("rotation_euler", frame=fr)
S.bake(move, step=2)
# liquid: bonds flicker on and off
for k in range(16):
    i, j = rng.sample(range(len(mols)), 2)
    pa, pb = L + liquid[i], L + liquid[j]
    if (pa - pb).length > 1.0:
        pb = pa + (pb - pa).normalized() * 0.7
    ds = mol.dashed(S, f"LB{k}", pa, pb, bond_m, dashes=3, r=0.02)
    t_on = rng.uniform(18.0, 24.5)
    for d in ds:
        for t, v in ((0, False), (t_on, True), (t_on + 0.6, False)):
            d.hide_render = not v; d.keyframe_insert("hide_render", frame=S.f(t))
# ice: bonds lock between neighbours, then the whole lattice rises (less dense, it floats)
lattice = S.empty("Lattice", tuple(L))
bpy.context.view_layer.update()
for k, p in enumerate(sites):
    for q in sites[k + 1:]:
        if abs((p - q).length - a) < 0.05:
            for d in mol.dashed(S, f"IB{k}_{sites.index(q)}", L + p, L + q, bond_m, dashes=3, r=0.03):
                for t, v in ((0, False), (29.4, True)):
                    d.hide_render = not v; d.keyframe_insert("hide_render", frame=S.f(t))
                mw = d.matrix_world.copy(); d.parent = lattice; d.matrix_world = mw
bpy.context.view_layer.update()
for t, z in ((0, L.z), (38.0, L.z), (41.5, L.z + 0.9)):
    lattice.location.z = z; lattice.keyframe_insert("location", index=2, frame=S.f(t))
# the open space in one ring of six
ring = [L + Vector((a * math.cos(math.radians(60 * i)), -0.02, a * math.sin(math.radians(60 * i)))) for i in range(7)]
hexo = geo.tube_path(S, "Hex", ring, 0.025, mat.emissive((1.0, 0.9, 0.4), 2.0, name="HexGlow"))
for t, v in ((0, False), (31.0, True), (36.0, False)):
    hexo.hide_render = not v; hexo.keyframe_insert("hide_render", frame=S.f(t))
# the same amount of liquid next to it, packed tighter
src = mol.water(S, "Src", loc=(0, 0, -50))
dense = mol.instance(S, src, "D", [tuple(L + Vector((-3.6, 0, 0)) + Vector((rng.uniform(-0.9, 0.9), rng.uniform(-0.3, 0.3), rng.uniform(-1.1, 1.1)))) for _ in sites])
mol.jitter(S, dense, amp=0.08, speed=1.5, seed=5, t0=35.9, t1=43.6)
for d in dense:
    for c in d.children:
        for t, v in ((0, False), (35.8, True), (43.7, False)):
            c.hide_render = not v; c.keyframe_insert("hide_render", frame=S.f(t))

# ===== Set 4 (beat 6): a lake freezes from the top; fish swim below =====
K = Vector((60, 0, 1.0)); S.stage(tuple(K + Vector((0, 0, 0.4))), "Lake")
geo.box(S, "LakeWater", (6.0, 3.0, 2.4), mat.water_fake((0.06, 0.25, 0.55), alpha=0.55), loc=tuple(K))
geo.box(S, "LakeIce", (6.0, 3.0, 0.35), mat.ice_fake(), loc=tuple(K + Vector((0, 0, 1.38))))
geo.box(S, "LakeBed", (6.0, 3.0, 0.2), mat.principled("Mud", (0.12, 0.09, 0.06), 0, 0.9), loc=tuple(K + Vector((0, 0, -1.3))))
fish_m = mat.principled("Fish", (0.85, 0.55, 0.2), 0.3, 0.35)
for k in range(3):
    fish = S.empty(f"Fish{k}", tuple(K))
    geo.sphere(S, f"FishBody{k}", 0.16, fish_m, parent=fish).scale = (2.2, 0.8, 1.0)
    tail = geo.box(S, f"FishTail{k}", (0.12, 0.02, 0.2), fish_m, loc=(-0.42, 0, 0), parent=fish)
    z, sp, ph = -0.6 + k * 0.45, 0.5 + 0.15 * k, k * 2.0
    def swim(fr, t, fish=fish, z=z, sp=sp, ph=ph, tail=tail):
        x = ((t * sp + ph) % 5.0) - 2.5
        fish.location = K + Vector((x, 0.2 * math.sin(t + ph), z + 0.08 * math.sin(t * 2 + ph)))
        tail.rotation_euler.z = 0.5 * math.sin(t * 9 + ph)
        fish.keyframe_insert("location", frame=fr); tail.keyframe_insert("rotation_euler", index=2, frame=fr)
    S.bake(swim, step=2)

S.shots([
    (0.0, (1.6, -3.4, 1.5), (0.0, 0.0, 1.05), 44),
    (5.4, (1.2, -3.0, 1.35), (0.0, 0.0, 1.05), 48),
    (5.6, (A.x + 0.4, -6.0, A.z + 0.2), tuple(A + Vector((0.2, 0, -0.4))), 36),
    (17.8, (A.x + 0.8, -5.4, A.z), tuple(A + Vector((0.2, 0, -0.5))), 40),
    (18.0, (L.x + 0.3, -6.6, L.z + 0.6), tuple(L), 34),
    (35.8, (L.x - 0.3, -6.2, L.z + 0.4), tuple(L), 36),
    (36.0, (L.x - 1.8, -8.6, L.z + 1.2), tuple(L + Vector((-1.8, 0, 0.3))), 32),
    (43.5, (L.x - 1.8, -8.2, L.z + 1.4), tuple(L + Vector((-1.8, 0, 0.5))), 34),
    (43.7, (K.x + 0.8, -6.8, K.z + 1.0), tuple(K), 34),
    (S.duration, (K.x - 0.6, -6.2, K.z + 0.8), tuple(K), 36),
])
S.save()
