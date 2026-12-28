# How a Car Engine Works. New standard (29 Dec 2026): real animated CC BY V8 for the hook and finale,
# a cutaway cylinder for the four strokes, gases as streaks and glows.
import math
import sys

sys.path.insert(0, BASE + "/worker")
import bpy
from mathutils import Vector
from scenekit import core, mat, flow, geo, mech, assets

S = core.Short("machine", "how-a-car-engine-works", JOB, prefix="EN_")
try:
    S.sc.view_settings.look = "AgX - Punchy"
except Exception:
    pass
root, P = assets.import_model(S, BASE + "/assets/models/engine_v8_animated.glb", "V8", size=2.6, centre=(0, 0, 1.2),
    credit='"Animated Engine V8" by meeww (Sketchfab, CC BY 4.0) https://sketchfab.com/3d-models/animated-engine-v8-b0dbf778b81e4afba4edf11336e2a099')

# loop the model's own animation (pistons, crank, cams) for the whole Short
for o in list(bpy.data.objects):
    ad = o.animation_data
    if ad and ad.action:
        act, slot = ad.action, getattr(ad, "action_slot", None)
        a0, a1 = act.frame_range
        tr = ad.nla_tracks.new()
        st = tr.strips.new(act.name, int(a0), act)
        if slot is not None and hasattr(st, "action_slot"):
            try:
                st.action_slot = slot
            except Exception:
                pass
        st.frame_start = 1
        st.scale = S.f(6.6) / max(1.0, a1 - a0)   # the engine assembles itself during the hook, then holds
        st.extrapolation = "HOLD"
        ad.action = None

# ===== cutaway cylinder at X = 14 =====
X = 14.0
S.stage((X, 0, 1.0), "Cyl")
rig = mech.cylinder_rig(S, "C", x=X)
deck = rig["deck"]
alu, cut = mat.alu(), mat.cut((1.0, 0.1, 0.007))
geo.box(S, "Head", (1.25, 0.66, 0.42), alu, offset=(X, 0.33, deck + 0.31), cut_mat=cut)
valve_m = mat.steel()
valves = {}
for name, dx in (("In", -0.17), ("Ex", 0.17)):
    v = S.empty("Valve" + name, (X + dx, 0, deck))
    geo.cyl(S, f"VHead{name}", 0.12, 0.03, valve_m, parent=v)
    geo.cyl(S, f"VStem{name}", 0.025, 0.55, valve_m, offset=(0, 0, 0.3), parent=v)
    valves[name] = v
plug = geo.cyl(S, "Plug", 0.04, 0.4, mat.ceramic(), loc=(X, 0, deck + 0.42))
spark = geo.sphere(S, "Spark", 0.05, mat.emissive((0.6, 0.8, 1.0), 0.0, name="SparkGlow", unique=True), loc=(X, 0, deck - 0.02))
port_in = [Vector((X - 1.3, 0, deck + 0.75)), Vector((X - 0.7, 0, deck + 0.55)), Vector((X - 0.25, 0, deck + 0.2)), Vector((X - 0.17, 0, deck - 0.05))]
port_ex = [Vector((X + 0.17, 0, deck - 0.05)), Vector((X + 0.25, 0, deck + 0.2)), Vector((X + 0.7, 0, deck + 0.55)), Vector((X + 1.3, 0, deck + 0.75))]
geo.tube_path(S, "PortIn", port_in[:-1], 0.13, mat.glass_fake((0.6, 0.8, 1.0), alpha=0.08, name="PortGlassIn"))
geo.tube_path(S, "PortEx", port_ex[1:], 0.13, mat.glass_fake((1.0, 0.7, 0.6), alpha=0.08, name="PortGlassEx"))

# gas inside the cylinder: a glowing column between the piston crown and the head
gas_m = mat.principled("Gas", (0.05, 0.05, 0.06), 0, 0.5, emit=(0.4, 0.6, 1.0), estr=0.0, alpha=0.7, unique=True)
try:
    gas_m.surface_render_method = "BLENDED"
except Exception:
    gas_m.blend_method = "BLEND"
gas = geo.cyl(S, "Gas", 0.4, 1.0, gas_m, loc=(X, 0, 0))
gb = mat.bsdf(gas_m)

# crank angle per frame: one slow stroke per narrated beat, then fast running
STROKES = [(7.1, 0), (14.6, 180), (21.4, 360), (29.1, 540), (34.6, 720)]
def theta(t):
    if t < 7.1:
        return 0.0
    for (ta, a), (tb, b) in zip(STROKES, STROKES[1:]):
        if t <= tb:
            return a + (b - a) * (t - ta) / (tb - ta)
    return 720 + (t - 34.6) * 720 / 1.2   # one full cycle every 1.2 s
GAS_COL = [(0.15, 0.5, 1.0), (1.0, 0.7, 0.05), (1.0, 0.3, 0.02), (0.45, 0.38, 0.3)]
def step(fr, t):
    th = theta(t)
    zp = rig["pose"](th, fr)
    crown = zp + rig["crown"]
    h = max(0.02, deck - crown)
    gas.location.z = crown + h / 2
    gas.scale = (1, 1, h)
    gas.keyframe_insert("location", index=2, frame=fr); gas.keyframe_insert("scale", index=2, frame=fr)
    ph = th % 720
    valves["In"].location.z = deck - mech.lift(ph, 0, 180, 0.14)
    valves["Ex"].location.z = deck - mech.lift(ph, 540, 720, 0.14)
    valves["In"].keyframe_insert("location", index=2, frame=fr); valves["Ex"].keyframe_insert("location", index=2, frame=fr)
    stroke = int(ph // 180) if t >= 7.1 else 0
    c = GAS_COL[stroke]
    if stroke == 0:
        k = 1.2
    elif stroke == 1:
        k = 1.2 + 2.0 * ((ph - 180) / 180)
    elif stroke == 2:
        k = 10.0 * math.exp(-((ph - 360) / 45.0)) + 2.0
    else:
        k = 1.4 * (1 - (ph - 540) / 180) + 0.2
    if t < 7.1:
        k = 0.0
    gb.inputs["Emission Color"].default_value = (*c, 1)
    gb.inputs["Emission Strength"].default_value = k
    gb.inputs["Emission Color"].keyframe_insert("default_value", frame=fr)
    gb.inputs["Emission Strength"].keyframe_insert("default_value", frame=fr)
    sb = mat.bsdf(spark.material_slots[0].material)
    sb.inputs["Emission Strength"].default_value = 40.0 if 355 <= ph <= 372 and t >= 7.1 else 0.0
    sb.inputs["Emission Strength"].keyframe_insert("default_value", frame=fr)
S.bake(step)

def along(pts, n=40, wob=0.03, seed=0):
    out = []
    for i in range(n + 1):
        u = i / n * (len(pts) - 1); j = min(int(u), len(pts) - 2)
        p = pts[j].lerp(pts[j + 1], u - j)
        out.append(p + Vector((0, wob * math.sin(i * 0.7 + seed), wob * math.cos(i * 0.5 + seed))))
    return out
intake = [along(port_in + [Vector((X - 0.1, 0, deck - 0.5))], seed=s) for s in range(6)]
flow.streaks(S, "Air", intake[:4], colour=(0.45, 0.72, 1.0), strength=3.0, r=0.028, dashes=4, speed=1.8, t0=7.6, t1=14.4)
flow.streaks(S, "Fuel", intake[4:], colour=(1.0, 0.8, 0.2), strength=3.0, r=0.028, dashes=4, speed=1.8, t0=7.6, t1=14.4)
exhaust = [along([Vector((X + 0.1, 0, deck - 0.5))] + port_ex, seed=s) for s in range(6)]
flow.streaks(S, "Exhaust", exhaust, colour=(0.75, 0.62, 0.5), strength=2.2, r=0.028, dashes=4, speed=1.8, t0=29.4, t1=34.6)

S.shots([
    (0.0, (4.4, -5.2, 3.0), (0.0, 0.0, 1.1), 36),
    (6.9, (3.6, -4.6, 2.6), (0.0, 0.0, 1.1), 40),
    (7.2, (X + 0.2, -4.6, 1.6), (X, 0, 1.3), 34),
    (14.4, (X - 0.4, -4.2, 1.8), (X, 0, 1.4), 38),
    (14.7, (X + 0.3, -3.6, 1.9), (X, 0, 1.55), 42),
    (21.2, (X + 0.1, -3.3, 2.0), (X, 0, 1.6), 46),
    (21.5, (X - 0.2, -3.4, 2.0), (X, 0, 1.6), 44),
    (29.0, (X + 0.4, -4.0, 1.6), (X, 0, 1.3), 38),
    (29.2, (X + 0.8, -4.0, 2.2), (X + 0.3, 0, 1.7), 38),
    (34.4, (X + 1.0, -3.6, 2.4), (X + 0.3, 0, 1.7), 40),
    (34.7, (X + 0.0, -5.4, 1.5), (X, 0, 1.2), 32),
    (38.6, (X + 0.3, -5.0, 1.4), (X, 0, 1.2), 34),
    (38.9, (4.8, -4.6, 2.4), (0.0, 0.0, 1.1), 36),
    (S.duration, (4.0, -5.4, 2.8), (0.0, 0.0, 1.1), 38),
])
S.save()
