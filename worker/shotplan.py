"""Blender: render a formula Short shot by shot.
Usage: Blender -b scene.blend --python worker/shotplan.py -- <job_dir>
spec["shots"]: one per narration beat (words.json "beats"). Each shot:
  {"src": scene seconds where its animation starts,
   "cam": {"from": [x,y,z], "to": [x,y,z], "look": [x,y,z], "lens": mm},   # slow push from -> to
   "labels": [{"text", "obj", "side", "dy", "t0", "t1"}]}                  # t0/t1 in seconds within the shot
Frames go to frames/f_####.jpg in output order (a cut is just the next shot's first frame).
Label positions per output frame go to labels.json. Frames already on disk are skipped (resume)."""
import json, os, sys
import bpy
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view

job = sys.argv[sys.argv.index("--") + 1]
BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(BASE, "worker"))
from scenekit import formula

spec = json.load(open(os.path.join(job, "spec.json")))
words = json.load(open(os.path.join(job, "words.json")))
S = bpy.context.scene
p = bpy.context.preferences.addons["cycles"].preferences; p.compute_device_type = "METAL"; p.refresh_devices()
for d in p.devices:
    d.use = d.type == "METAL"
S.eevee.taa_render_samples = min(S.eevee.taa_render_samples, 40)
S.render.resolution_x, S.render.resolution_y, S.render.resolution_percentage = 1080, 1920, 100
S.render.image_settings.file_format = "JPEG"; S.render.image_settings.quality = 95
fps = S.render.fps

formula.look(S)
for keys, kind in spec.get("accents", []):
    formula.accent(keys, kind, spec.get("accent_strength", 12))

cam_data = bpy.data.cameras.new("F_Cam"); cam = bpy.data.objects.new("F_Cam", cam_data); S.collection.objects.link(cam)
look = bpy.data.objects.new("F_Look", None); S.collection.objects.link(look)
tr = cam.constraints.new("TRACK_TO"); tr.target = look; tr.track_axis = "TRACK_NEGATIVE_Z"; tr.up_axis = "UP_Y"
cam_data.dof.use_dof = True; cam_data.dof.focus_object = look; cam_data.dof.aperture_fstop = spec.get("fstop", 4.0)
S.camera = cam

PREVIEW = bool(os.environ.get("SHOT_PREVIEW"))   # one frame per shot, to check cameras first
beats = words["beats"]
total = words["duration"] + 0.4
frames_dir = os.path.join(job, "preview" if PREVIEW else "frames"); os.makedirs(frames_dir, exist_ok=True)
labels_out, idx = {}, 0
ease = lambda q: q * q * (3 - 2 * q)
for si, shot in enumerate(spec["shots"]):
    t_start = beats[si]["start"] if si < len(beats) else total
    t_end = beats[si + 1]["start"] if si + 1 < len(beats) else total
    n = max(1, round((t_end - t_start) * fps))
    c = shot["cam"]
    a, b, lk = Vector(c["from"]), Vector(c["to"]), Vector(c["look"])
    cam_data.lens = c.get("lens", 45)
    targets = []
    for lb in shot.get("labels", []):
        objs = [o for o in S.objects if (o.name == lb["obj"] or o.name.startswith(lb["obj"])) and o.type in ("MESH", "CURVE", "EMPTY")]
        targets.append(objs)
    for k in range(n):
        idx += 1
        q = ease(k / max(1, n - 1))
        cam.location = a.lerp(b, q); look.location = lk
        S.frame_set(round(shot["src"] * fps) + k)
        bpy.context.view_layer.update()
        ts = k / fps; items = []
        for lb, objs in zip(shot.get("labels", []), targets):
            if not objs or not (lb.get("t0", 0.3) <= ts <= lb.get("t1", 99)):
                continue
            lo, hi = formula.bounds(objs)
            v = world_to_camera_view(S, cam, (lo + hi) / 2 + Vector(lb.get("offset", (0, 0, 0))))
            if v.z > 0:
                items.append({"text": lb["text"], "x": round(v.x * 1080), "y": round((1 - v.y) * 1920),
                              "side": lb.get("side", "auto"), "dy": lb.get("dy", -200), "age": round(ts - lb.get("t0", 0.3), 3)})
        labels_out[idx] = items
        if PREVIEW and k != n // 2:
            continue
        path = os.path.join(frames_dir, f"f_{idx:04d}.jpg")
        if os.path.exists(path) and os.path.getsize(path) > 4096:
            continue
        S.render.filepath = path
        bpy.ops.render.render(write_still=True)
    print(f"SHOT_DONE {si + 1}/{len(spec['shots'])} frames {idx}", flush=True)
json.dump({"cuts": [round(bt["start"], 3) for bt in beats[1:]], "frames": labels_out}, open(os.path.join(job, "labels.json"), "w"))
print("SHOTPLAN_DONE", idx)
