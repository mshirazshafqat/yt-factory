"""Real models and environment lights.

Models must be CC0 or CC BY. CC BY needs a credit: import_model() records it with S.credit(),
and the credit is added to the YouTube description automatically.
Sources:
  * Sketchfab (huge library): sketchfab_download(uid) needs secrets/sketchfab-token (Shiraz's API token).
    Search: https://api.sketchfab.com/v3/search?type=models&downloadable=true&q=<words> (no login needed);
    only use results whose license.slug is 'cc0' or 'by'; skip anything AI-generated or 'sci-fi' when realism is wanted.
  * Poly Haven (CC0, no login): https://polyhaven.com/models
Downloaded models live in assets/models/ and are listed with their credit in assets/LICENCES.txt.
"""
import json
import os
import urllib.request

import bpy
from mathutils import Vector

BASE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MODELS = os.path.join(BASE, "assets", "models")


def sketchfab_info(uid):
    with urllib.request.urlopen(f"https://api.sketchfab.com/v3/models/{uid}", timeout=30) as r:
        d = json.loads(r.read())
    lic = (d.get("license") or {}).get("slug", "")
    return {"name": d.get("name"), "author": (d.get("user") or {}).get("displayName") or (d.get("user") or {}).get("username"),
            "licence": lic, "faces": d.get("faceCount"), "url": d.get("viewerUrl"), "downloadable": d.get("isDownloadable")}


def sketchfab_download(uid, filename):
    """Download a CC0 / CC BY Sketchfab model as GLB into assets/models. Returns (path, credit or None)."""
    info = sketchfab_info(uid)
    if info["licence"] not in ("cc0", "by"):
        raise RuntimeError(f"licence {info['licence']} not allowed (CC0 or CC BY only)")
    path = os.path.join(MODELS, filename)
    credit = None if info["licence"] == "cc0" else f"\"{info['name']}\" by {info['author']} (Sketchfab, CC BY 4.0) {info['url']}"
    if not os.path.exists(path):
        tok = open(os.path.join(BASE, "secrets", "sketchfab-token")).read().strip()
        req = urllib.request.Request(f"https://api.sketchfab.com/v3/models/{uid}/download", headers={"Authorization": "Token " + tok})
        with urllib.request.urlopen(req, timeout=30) as r:
            links = json.loads(r.read())
        url = (links.get("glb") or {}).get("url")
        if not url:
            raise RuntimeError("no GLB download offered for this model")
        os.makedirs(MODELS, exist_ok=True)
        urllib.request.urlretrieve(url, path)
        with open(os.path.join(BASE, "assets", "LICENCES.txt"), "a") as f:
            f.write(f"{filename}: {credit or info['name'] + ' (CC0)'} \n")
    return path, credit


def import_model(S, path, name, size=2.4, centre=(0, 0, 1.2), credit=None):
    """Import a GLB/GLTF/FBX/OBJ, scale it so its largest side is `size`, centre it on `centre`.
    Returns (root_empty, {mesh_name: object}). Records the credit for the description."""
    before = set(bpy.data.objects)
    ext = os.path.splitext(path)[1].lower()
    if ext in (".glb", ".gltf"):
        bpy.ops.import_scene.gltf(filepath=path)
    elif ext == ".fbx":
        bpy.ops.import_scene.fbx(filepath=path)
    elif ext == ".obj":
        bpy.ops.wm.obj_import(filepath=path)
    else:
        raise RuntimeError(f"unsupported model format {ext}")
    new = [o for o in bpy.data.objects if o not in before]
    for o in new:
        if o.name not in S.sc.collection.all_objects:
            S.sc.collection.objects.link(o)
    root = S.empty(name)
    for o in new:
        if o.parent is None:
            mw = o.matrix_world.copy()
            o.parent = root
            o.matrix_world = mw
    bpy.context.view_layer.update()
    meshes = [o for o in new if o.type == "MESH"]
    pts = [o.matrix_world @ Vector(c) for o in meshes for c in o.bound_box]
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    k = size / max(hi - lo)
    root.scale = (k, k, k)
    bpy.context.view_layer.update()
    pts = [o.matrix_world @ Vector(c) for o in meshes for c in o.bound_box]
    mid = Vector((sum(p.x for p in pts), sum(p.y for p in pts), sum(p.z for p in pts))) / len(pts)
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    root.location = Vector(centre) - (lo + hi) / 2
    bpy.context.view_layer.update()
    if credit:
        S.credit(credit)
    return root, {o.name: o for o in meshes}


def spin_pivot(S, obj, name):
    """Put a moving part (wheel, fan, gear) on its own pivot at its centre so it can spin in place."""
    piv = S.empty(name, obj.matrix_world.translation.copy())
    bpy.context.view_layer.update()
    mw = obj.matrix_world.copy()
    obj.parent = piv
    obj.matrix_world = mw
    return piv
