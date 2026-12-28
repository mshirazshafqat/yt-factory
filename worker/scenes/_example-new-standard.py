# Worked example of the new standard (29 Dec 2026). Run via _run_build.py, which provides BASE and JOB.
import sys
sys.path.insert(0, BASE + "/worker")
import bpy
from scenekit import core, mat, flow, assets, geo

S = core.Short("machine", "example", JOB, prefix="EX_")   # EEVEE, native 1080x1920, studio HDRI

# 1) Real CC BY model; the credit goes into the YouTube description automatically.
root, parts = assets.import_model(S, BASE + "/assets/models/basic_turbo_charger.glb", "Turbo", size=2.4, centre=(0, 0, 1.2),
    credit='"Basic Turbo Charger" by Angus Whitburn (Sketchfab, CC BY 4.0) https://sketchfab.com/3d-models/basic-turbo-charger-414dd8615bb24b798807fd187cedfe73')
wheel = [o for n, o in parts.items() if n.startswith("Compressor_Turbine")][0]
piv = assets.spin_pivot(S, wheel, "WheelPivot")
def spin(fr, t):
    piv.rotation_euler.x = t * 9.0
    piv.keyframe_insert("rotation_euler", index=0, frame=fr)
S.bake(spin)

# 2) Airflow streaks, never glowing balls.
c = wheel.matrix_world.translation
paths = flow.funnel_paths((c.x + 2.6, c.y, c.z), (c.x + 0.15, c.y, c.z), n=26, start_radius=1.1, end_radius=0.18, axis=(-1, 0, 0))
flow.streaks(S, "Intake", paths, colour=(0.45, 0.72, 1.0), t0=0.0, t1=3.0)

# 3) Water/ice set in Cycles: open water seen from above at a low angle, no reflected lights.
S.stage((12, 0, 1.2), "Ice", in_reflections=False)
geo.box(S, "Water", (8, 8, 1.2), mat.water_real(), loc=(12, 0, 0.6))      # wide surface, edges out of frame
bpy.ops.mesh.primitive_cube_add(size=0.6, location=(12, 0, 1.12))
ice = bpy.context.active_object
ice.name = S.P + "Ice"; ice.data.materials.append(mat.ice_real()); ice.rotation_euler = (0.1, 0.15, 0.5)
b = ice.modifiers.new("bev", "BEVEL"); b.width = 0.06; b.segments = 4
S.cycles_shot(3.0, S.duration)    # keep Cycles to 8 s or less per Short

S.shots([(0, (5.2, -4.2, 2.4), (0.2, 0, 1.2), 50), (2.9, (4.6, -3.6, 1.9), (0.3, 0, 1.2), 55),
         (3.0, (13.6, -2.6, 2.4), (12, 0, 1.15), 60), (S.duration, (13.3, -2.3, 2.2), (12, 0, 1.15), 65)])
S.save()
