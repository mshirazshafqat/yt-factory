"""Scene setup, timeline, camera shots, saving and test stills."""
import json
import math
import os
import subprocess

import bpy
from mathutils import Vector

FPS = 24
BLENDER = "/Applications/Blender.app/Contents/MacOS/Blender"
# Backdrop gradient (centre, edge) and accent per channel, linear RGB
ASSETS = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "assets")
HDRI = {"machine": "studio_small_09", "ordinary": "studio_small_09", "relax": "studio_small_09"}  # files in assets/hdri/<name>_2k.hdr (Poly Haven, CC0)
PALETTE = {
    "machine": {"centre": (0.05, 0.03, 0.025), "edge": (0.004, 0.004, 0.005), "accent": (1.0, 0.10, 0.007)},
    "ordinary": {"centre": (0.02, 0.035, 0.06), "edge": (0.003, 0.004, 0.007), "accent": (1.0, 0.36, 0.0)},
    "relax": {"centre": (0.012, 0.03, 0.04), "edge": (0.002, 0.004, 0.006), "accent": (0.25, 0.9, 0.85)},
}
GPU_EXPR = ("import bpy\np=bpy.context.preferences.addons['cycles'].preferences\np.compute_device_type='METAL'\n"
            "p.refresh_devices()\n[setattr(d,'use',d.type=='METAL') for d in p.devices]\n"
            "bpy.context.scene.cycles.device='GPU'")


def set_scene(sc):
    """Make sc the active scene in every window (context.window can be None after a file reset)."""
    for w in bpy.context.window_manager.windows:
        w.scene = sc


def ss(u):
    """Smoothstep 0..1 with clamping."""
    u = min(max(u, 0.0), 1.0)
    return u * u * (3 - 2 * u)


def smooth(t, t0, t1, a, b):
    """Value easing from a to b between times t0 and t1."""
    return a + (b - a) * ss((t - t0) / (t1 - t0)) if t1 > t0 else b


def lerp(a, b, u):
    if isinstance(a, (tuple, list, Vector)):
        return tuple(x + (y - x) * u for x, y in zip(a, b))
    return a + (b - a) * u


class Short:
    """One Short: scene, timeline from words.json, camera, lights, backdrop, save and stills."""

    def __init__(self, channel, slug, job, prefix=None, tail=0.5, fresh=True, engine="eevee", hdri=None):
        """fresh=True starts from an empty Blender file, so each Short's scene.blend holds only
        its own scene (small files, no name clashes). Earlier Shorts are already saved in their jobs."""
        if fresh:
            bpy.ops.wm.read_homefile(use_empty=True)
        self.channel, self.slug, self.job = channel, slug, job
        self.engine, self.hdri = engine, hdri or HDRI.get(channel, "studio_small_09")
        self.cycles_ranges, self.credits = [], []
        self.P = prefix or (slug.split("-")[0][:3].upper() + "_")
        words = json.load(open(os.path.join(job, "words.json")))
        self.duration = words["duration"] + tail
        self.beats = [(b["start"], b["end"]) for b in words["beats"]]
        self.words = words["words"]
        self.frames = math.ceil(self.duration * FPS)
        name = f"{channel.upper()[:3]}_{slug}"[:60]
        old = bpy.data.scenes.get(name)
        if old:
            for o in list(old.collection.all_objects):
                bpy.data.objects.remove(o, do_unlink=True)
            self.sc = old
        else:
            self.sc = bpy.data.scenes.new(name)
        set_scene(self.sc)
        self._render_settings()
        self._world_and_backdrop()
        self.lights()
        self.cam, self.target = self._camera()

    # ---------- timeline ----------
    def f(self, t):
        """Frame number for a time in seconds."""
        return int(round(t * FPS)) + 1

    def t(self, f):
        return (f - 1) / FPS

    def beat(self, i):
        return self.beats[i]

    def word_time(self, word, nth=0):
        """Start time of the nth occurrence of a narrated word (case-insensitive, punctuation ignored)."""
        hits = [w["s"] for w in self.words if w["w"].strip(".,!?;:'\"").lower() == word.lower()]
        return hits[nth] if len(hits) > nth else None

    def bake(self, fn, step=1):
        """Call fn(frame, time) for every frame; fn sets values and inserts its own keyframes."""
        for fr in range(1, self.frames + 1, step):
            fn(fr, self.t(fr))

    # ---------- objects ----------
    def link(self, obj):
        if obj.name not in self.sc.collection.objects:
            self.sc.collection.objects.link(obj)
        return obj

    def empty(self, name, loc=(0, 0, 0), parent=None):
        o = bpy.data.objects.new(self.P + name, None)
        self.link(o)
        o.location = loc
        if parent:
            o.parent = parent
        return o

    # ---------- look ----------
    def _render_settings(self):
        sc = self.sc
        # New standard (29 Dec): EEVEE with ray tracing at native 1080x1920 (~3 s/frame on the M1 Pro).
        # Cycles settings stay ready for the shots listed with cycles_shot() (water, glass, ice: ~20 s/frame).
        sc.render.engine = "BLENDER_EEVEE" if self.engine == "eevee" else "CYCLES"
        ee = sc.eevee
        for attr, val in (("taa_render_samples", 64), ("use_raytracing", True), ("use_shadows", True),
                          ("use_volumetric_shadows", True), ("volumetric_tile_size", "4")):
            try:
                setattr(ee, attr, val)
            except Exception:
                pass
        sc.render.use_motion_blur = True
        sc.cycles.device = "GPU"
        sc.cycles.samples = 64  # ~18 s/frame at 1080p with denoising
        sc.cycles.use_denoising = True
        sc.cycles.denoiser = "OPENIMAGEDENOISE"
        sc.cycles.max_bounces = 12
        sc.cycles.transmission_bounces = 12
        sc.cycles.transparent_max_bounces = 16
        sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = 1080, 1920, 100
        sc.render.fps = FPS
        sc.frame_start, sc.frame_end = 1, self.frames
        sc.view_settings.view_transform = "AgX"
        try:
            sc.view_settings.look = "AgX - Medium High Contrast"
        except Exception:
            pass
        sc.render.image_settings.file_format = "JPEG"
        sc.render.image_settings.quality = 95

    def _world_and_backdrop(self):
        pal = PALETTE.get(self.channel, PALETTE["machine"])
        w = bpy.data.worlds.get(self.P + "World") or bpy.data.worlds.new(self.P + "World")
        w.use_nodes = True
        wn = w.node_tree
        wn.nodes.clear()
        bg_cam = wn.nodes.new("ShaderNodeBackground")
        bg_cam.inputs["Color"].default_value = (*pal["edge"], 1)
        out = wn.nodes.new("ShaderNodeOutputWorld")
        hdr = os.path.join(ASSETS, "hdri", f"{self.hdri}_2k.hdr")
        if os.path.exists(hdr):  # studio light for lighting and reflections; the camera still sees a dark studio
            env = wn.nodes.new("ShaderNodeTexEnvironment")
            env.image = bpy.data.images.load(hdr, check_existing=True)
            bg_env = wn.nodes.new("ShaderNodeBackground")
            bg_env.inputs["Strength"].default_value = 1.0
            self.hdri_strength = bg_env.inputs["Strength"]
            lp, mix = wn.nodes.new("ShaderNodeLightPath"), wn.nodes.new("ShaderNodeMixShader")
            wn.links.new(env.outputs["Color"], bg_env.inputs["Color"])
            wn.links.new(lp.outputs["Is Camera Ray"], mix.inputs["Fac"])
            wn.links.new(bg_env.outputs[0], mix.inputs[1])
            wn.links.new(bg_cam.outputs[0], mix.inputs[2])
            wn.links.new(mix.outputs[0], out.inputs["Surface"])
        else:
            wn.links.new(bg_cam.outputs[0], out.inputs["Surface"])
        self.sc.world = w
        me = bpy.data.meshes.new(self.P + "BackdropM")
        me.from_pydata([(-0.5, 0, -0.5), (0.5, 0, -0.5), (0.5, 0, 0.5), (-0.5, 0, 0.5)], [], [(0, 1, 2, 3)])
        bd = self.link(bpy.data.objects.new(self.P + "Backdrop", me))
        bd.location, bd.scale = (0, 4.0, 1.2), (18, 1, 18)
        m = bpy.data.materials.new(self.P + "Backdrop")
        m.use_nodes = True
        nt = m.node_tree
        nt.nodes.clear()
        tc, mp = nt.nodes.new("ShaderNodeTexCoord"), nt.nodes.new("ShaderNodeMapping")
        gr, cr = nt.nodes.new("ShaderNodeTexGradient"), nt.nodes.new("ShaderNodeValToRGB")
        em, out = nt.nodes.new("ShaderNodeEmission"), nt.nodes.new("ShaderNodeOutputMaterial")
        gr.gradient_type = "SPHERICAL"
        mp.inputs["Scale"].default_value = (1.6, 1.6, 1.6)
        cr.color_ramp.elements[0].color = (*pal["edge"], 1)
        cr.color_ramp.elements[1].color = (*pal["centre"], 1)
        nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
        nt.links.new(mp.outputs["Vector"], gr.inputs["Vector"])
        nt.links.new(gr.outputs["Fac"], cr.inputs["Fac"])
        nt.links.new(cr.outputs["Color"], em.inputs["Color"])
        nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
        me.materials.append(m)
        bd.visible_shadow = False
        self.backdrop = bd

    def lights(self, key=450, rim=500, fill=120, centre=(0, 0, 1.2), tag="", in_reflections=True):
        """Camera-invisible three-point area lights around and aimed at centre."""
        out = []
        c = Vector(centre) - Vector((0, 0, 1.2))
        for name, loc, size, power, col in (("KeyL", (-3.2, -3.4, 4.2), 3.0, key, (1, 1, 1)),
                                            ("RimL", (3.2, 2.4, 3.4), 2.0, rim, (1.0, 0.78, 0.62)),
                                            ("FillL", (2.6, -4.2, 0.2), 4.0, fill, (0.75, 0.85, 1.0))):
            ld = bpy.data.lights.new(self.P + name + tag, "AREA")
            ld.size, ld.energy, ld.color = size, power, col
            o = self.link(bpy.data.objects.new(self.P + name + tag, ld))
            loc = Vector(loc) + c
            o.location = loc
            o.rotation_euler = (Vector(centre) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
            o.visible_camera = False
            o.visible_glossy = in_reflections  # set False for water and glass shots (no white blobs)
            out.append(o)
        return out

    def stage(self, centre, tag, backdrop=True, **light_kw):
        """Extra set elsewhere in the same scene: its own lights and a backdrop panel behind it
        (sharing the main backdrop material, so colour changes apply everywhere)."""
        self.lights(centre=centre, tag=tag, **light_kw)
        if backdrop:
            bd = self.backdrop.copy()
            bd.name = self.P + "Backdrop" + tag
            bd.location = (centre[0], centre[1] + 4.0, centre[2])
            self.link(bd)
            return bd

    def point_light(self, name, loc, color=(1, 1, 1), radius=0.05):
        ld = bpy.data.lights.new(self.P + name, "POINT")
        ld.color, ld.shadow_soft_size, ld.energy = color, radius, 0
        o = self.link(bpy.data.objects.new(self.P + name, ld))
        o.location = loc
        return o

    def _camera(self):
        tgt = self.empty("CamTarget")
        cd = bpy.data.cameras.new(self.P + "Cam")
        cam = self.link(bpy.data.objects.new(self.P + "Cam", cd))
        self.sc.camera = cam
        con = cam.constraints.new("TRACK_TO")
        con.target, con.track_axis, con.up_axis = tgt, "TRACK_NEGATIVE_Z", "UP_Y"
        return cam, tgt

    def shots(self, keys):
        """keys: [(time_s, cam_loc, target_loc, lens_mm), ...]; eased between keys."""
        for t, cl, tl, lens in keys:
            fr = self.f(t)
            self.cam.location = cl
            self.cam.keyframe_insert("location", frame=fr)
            self.target.location = tl
            self.target.keyframe_insert("location", frame=fr)
            self.cam.data.lens = lens
            self.cam.data.keyframe_insert("lens", frame=fr)

    def orbit(self, t0, t1, centre, radius, height, a0, a1, lens, step=0.5):
        """Camera orbit around centre between times, angles in degrees (0 = in front, -Y)."""
        t = t0
        while t <= t1 + 1e-6:
            a = math.radians(lerp(a0, a1, ss((t - t0) / (t1 - t0)) if t1 > t0 else 1))
            self.shots([(t, (centre[0] + radius * math.sin(a), centre[1] - radius * math.cos(a), height), centre, lens)])
            t += step

    def cycles_shot(self, t0, t1):
        """Render the frames between t0 and t1 (seconds) in Cycles: for water, glass and ice.
        Keep it short: ~20 s per frame, so 8 s of Cycles costs about an hour."""
        self.cycles_ranges.append([self.f(t0), self.f(t1)])

    def credit(self, text):
        """Attribution for a CC BY model, texture or sound; goes into the YouTube description."""
        if text not in self.credits:
            self.credits.append(text)

    # ---------- output ----------
    def save(self):
        set_scene(self.sc)
        path = os.path.join(self.job, "scene.blend")
        bpy.ops.wm.save_as_mainfile(filepath=path, copy=True)
        spec_p = os.path.join(self.job, "spec.json")
        if os.path.exists(spec_p):
            sp = json.load(open(spec_p))
            sp["frames"] = self.frames
            sp["native"] = True
            sp["engine"] = self.engine
            sp["cycles_ranges"] = self.cycles_ranges
            if self.credits:
                sp["credits"] = self.credits
            json.dump(sp, open(spec_p, "w"), indent=1)
        return path

    def stills(self, frames, tag="s", timeout=140):
        """Render test stills on the GPU from the saved file (run save() first). Returns file paths."""
        d = os.path.join(self.job, "stills")
        os.makedirs(d, exist_ok=True)
        cyc = [x for x in frames if any(a <= x <= b for a, b in self.cycles_ranges)]
        rest = [x for x in frames if x not in cyc]
        for group, expr in ((cyc, GPU_EXPR + "\nbpy.context.scene.render.engine='CYCLES'"), (rest, GPU_EXPR)):
            if group:
                subprocess.run([BLENDER, "-b", os.path.join(self.job, "scene.blend"), "--python-expr", expr,
                                "-o", os.path.join(d, f"{tag}_####"), "-F", "JPEG", "-f", ",".join(str(x) for x in group)],
                               capture_output=True, text=True, timeout=timeout)
        return [os.path.join(d, f"{tag}_{x:04d}.jpg") for x in frames]
