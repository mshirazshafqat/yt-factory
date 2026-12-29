"""The Shorts formula (Shiraz, 29 Dec 2026), Blender side.

30-40 s, 6 shots: hook (<=4 s), inside, force, best shot, follow-through, payoff.
One hero object filling half the frame, dark backdrop with a glossy floor, one glowing
accent colour for the force, at most 6 thin leader-line labels, slow smooth camera,
word-by-word captions, synthesised sound effects. See RUNBOOK "Shorts formula".
"""
import json
import bpy
import mathutils
from bpy_extras.object_utils import world_to_camera_view

ACCENTS = {"air": (0.1, 0.75, 1.0), "hot": (1.0, 0.42, 0.08), "fuel": (1.0, 0.82, 0.15),
           "electric": (0.55, 0.45, 1.0), "water": (0.15, 0.55, 1.0)}


def bounds(objs):
    lo = mathutils.Vector((1e9,) * 3); hi = -lo
    for o in objs:
        for c in o.bound_box:
            w = o.matrix_world @ mathutils.Vector(c)
            lo = mathutils.Vector(map(min, lo, w)); hi = mathutils.Vector(map(max, hi, w))
    return lo, hi


def look(scene, floor_z=None):
    """Dark backdrop, glossy reflective floor, punchy colour, ray-traced reflections."""
    e = scene.eevee
    try:
        e.use_raytracing = True
    except Exception:
        pass
    for o in scene.objects:
        if "Backdrop" in o.name:
            o.hide_render = True
    hero = [o for o in scene.objects if o.type == "MESH" and not o.hide_render]
    lo, hi = bounds(hero)
    z = lo.z - 0.01 if floor_z is None else floor_z
    bpy.ops.mesh.primitive_plane_add(size=300, location=((lo.x + hi.x) / 2, (lo.y + hi.y) / 2, z))
    fl = bpy.context.active_object; fl.name = "F_Floor"
    m = bpy.data.materials.new("F_Gloss"); m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (0.010, 0.011, 0.014, 1)
    b.inputs["Roughness"].default_value = 0.07
    b.inputs["Specular IOR Level"].default_value = 0.7
    fl.data.materials.append(m)
    looks = [l.identifier for l in bpy.types.ColorManagedViewSettings.bl_rna.properties["look"].enum_items]
    if "AgX - Punchy" in looks:
        scene.view_settings.look = "AgX - Punchy"
    return fl


def accent(name_keys, kind="air", strength=9.0):
    """Recolour glowing flow materials whose name contains any key to one accent colour."""
    col = ACCENTS[kind] + (1,)
    for mat in bpy.data.materials:
        if not mat.use_nodes or not any(k.lower() in mat.name.lower() for k in name_keys):
            continue
        for n in mat.node_tree.nodes:
            if n.type == "EMISSION":
                n.inputs[0].default_value = col; n.inputs[1].default_value = strength
            elif n.type == "BSDF_PRINCIPLED" and "Emission Color" in n.inputs:
                n.inputs["Emission Color"].default_value = col; n.inputs["Emission Strength"].default_value = strength


def track(scene, labels, frames, out_path):
    """Project each label's target onto the frame for every frame, so pointers land on the part.
    labels: [{"text", "obj" (name or prefix), "offset": [x,y,z] in world units (optional),
              "t0", "t1" seconds, "side": "left"|"right"|"auto", "dy": label height vs the part in px (default -200)}]"""
    cam = scene.camera; res_x = scene.render.resolution_x; res_y = scene.render.resolution_y
    fps = scene.render.fps
    targets = []
    for lb in labels:
        objs = [o for o in scene.objects if o.name == lb["obj"] or o.name.startswith(lb["obj"])]
        objs = [o for o in objs if o.type in ("MESH", "CURVE")] or objs
        targets.append(objs)
    out = {}
    for f in frames:
        scene.frame_set(f)
        t = (f - scene.frame_start) / fps
        items = []
        for lb, objs in zip(labels, targets):
            if not objs or not (lb.get("t0", 0) <= t <= lb.get("t1", 1e9)):
                continue
            lo, hi = bounds(objs)
            p = (lo + hi) / 2 + mathutils.Vector(lb.get("offset", (0, 0, 0)))
            v = world_to_camera_view(scene, cam, p)
            if v.z <= 0:
                continue
            items.append({"text": lb["text"], "x": round(v.x * res_x), "y": round((1 - v.y) * res_y),
                          "side": lb.get("side", "auto"), "dy": lb.get("dy", -200), "age": round(t - lb.get("t0", 0), 3)})
        out[f] = items
    json.dump(out, open(out_path, "w"))
    return out
