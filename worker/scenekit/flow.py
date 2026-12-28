"""Flows: particles streaming along a path (air, fuel, water, electrons, heat)."""
import random

from mathutils import Vector

from . import geo, mech


def _along(pts, u):
    """Point at fraction u along a polyline."""
    segs = [(a, b, (b - a).length) for a, b in zip(pts, pts[1:])]
    total = sum(s[2] for s in segs)
    d = u * total
    for a, b, L in segs:
        if d <= L:
            return a.lerp(b, d / L if L else 0)
        d -= L
    return pts[-1]


def stream(S, name, path, m, n=16, r=0.035, windows=None, travel=0.4, seed=7, spread=0.0, phase_fn=None):
    """n particles move along path (list of points).
    windows: [(t_start, t_end), ...] when the stream runs; or phase_fn(t) -> 0..1 progress (None = idle).
    Each particle starts at its own offset and takes `travel` of the window to cross; hidden otherwise."""
    rng = random.Random(seed)
    pts = [Vector(p) for p in path]
    parts = []
    for i in range(n):
        o = geo.sphere(S, f"{name}{i}", r * (0.8 + 0.4 * rng.random()), m, seg=12)
        off = Vector((rng.uniform(-spread, spread), rng.uniform(-spread, spread), rng.uniform(-spread, spread)))
        parts.append((o, (1 - travel) * i / n, off))

    def progress(t):
        if phase_fn:
            return phase_fn(t)
        for a, b in windows or []:
            if a <= t <= b:
                return (t - a) / (b - a)
        return None

    def step(fr, t):
        q = progress(t)
        for o, q0, off in parts:
            u = None if q is None else (q - q0) / travel
            if u is not None and 0 < u < 1:
                mech.key_loc(o, _along(pts, u) + off, fr)
                mech.key_scale(o, 1.0, fr)
            else:
                mech.key_loc(o, pts[0], fr)
                mech.key_scale(o, 0.001, fr)
    S.bake(step)
    return [p[0] for p in parts]


def loop(S, name, path, m, n=24, period=2.0, r=0.03, t0=0.0, t1=None, seed=3, spread=0.0, scale_fn=None):
    """Continuous flow: n particles evenly spaced along path, each taking `period` seconds to travel it,
    looping between t0 and t1 (hidden outside). scale_fn(t) -> 0..1 thins or fades the flow."""
    rng = random.Random(seed)
    pts = [Vector(p) for p in path]
    t1 = S.duration if t1 is None else t1
    parts = []
    for i in range(n):
        o = geo.sphere(S, f"{name}{i}", r * (0.8 + 0.4 * rng.random()), m, seg=12)
        off = Vector((rng.uniform(-spread, spread), rng.uniform(-spread, spread), rng.uniform(-spread, spread)))
        parts.append((o, i / n, off, rng.random()))

    def step(fr, t):
        live = t0 <= t <= t1
        k = 1.0 if scale_fn is None else scale_fn(t)
        for o, q0, off, keep in parts:
            u = ((t - t0) / period + q0) % 1.0
            vis = live and keep < k
            mech.key_loc(o, _along(pts, u) + off, fr)
            mech.key_scale(o, 1.0 if vis else 0.001, fr)
    S.bake(step)
    return [p[0] for p in parts]


def streaks(S, name, paths, colour=(0.45, 0.72, 1.0), strength=2.6, r=0.007, dashes=4.0, speed=3.0,
            t0=0.0, t1=None, fade_in=0.25):
    """Moving airflow / gas / liquid streaks (replaces glowing balls).
    paths: list of point lists; each becomes a thin tube with soft bright dashes travelling along it.
    speed: dash cycles per second. Visible between t0 and t1. Colours: intake air (0.45, 0.72, 1.0),
    hot exhaust (1.0, 0.35, 0.08), fuel (1.0, 0.8, 0.2), water (0.3, 0.6, 1.0)."""
    import bmesh
    import math
    import bpy
    t1 = S.duration if t1 is None else t1
    m = bpy.data.materials.new(S.P + name + "Flow")
    m.use_nodes = True
    try:
        m.surface_render_method = "BLENDED"  # EEVEE: true transparency, no dark dithering
    except Exception:
        m.blend_method = "BLEND"
    nt = m.node_tree
    nt.nodes.clear()
    tc, sep = nt.nodes.new("ShaderNodeTexCoord"), nt.nodes.new("ShaderNodeSeparateXYZ")
    val = nt.nodes.new("ShaderNodeValue")
    mul = nt.nodes.new("ShaderNodeMath"); mul.operation = "MULTIPLY"; mul.inputs[1].default_value = dashes
    sub = nt.nodes.new("ShaderNodeMath"); sub.operation = "SUBTRACT"
    frc = nt.nodes.new("ShaderNodeMath"); frc.operation = "FRACT"
    dash = nt.nodes.new("ShaderNodeMapRange"); dash.interpolation_type = "SMOOTHSTEP"
    dash.inputs["From Min"].default_value = 0.55  # short bright dashes, mostly clear tube; dash.inputs["From Max"].default_value = 1.0
    fade = nt.nodes.new("ShaderNodeMapRange"); fade.inputs["From Max"].default_value = fade_in
    both = nt.nodes.new("ShaderNodeMath"); both.operation = "MULTIPLY"
    gate = nt.nodes.new("ShaderNodeMath"); gate.operation = "MULTIPLY"
    vis = nt.nodes.new("ShaderNodeValue")
    em = nt.nodes.new("ShaderNodeEmission"); em.inputs["Color"].default_value = (*colour, 1); em.inputs["Strength"].default_value = strength
    tr, mix, out = nt.nodes.new("ShaderNodeBsdfTransparent"), nt.nodes.new("ShaderNodeMixShader"), nt.nodes.new("ShaderNodeOutputMaterial")
    L = nt.links.new
    L(tc.outputs["UV"], sep.inputs["Vector"]); L(sep.outputs["X"], mul.inputs[0]); L(mul.outputs[0], sub.inputs[0])
    L(val.outputs[0], sub.inputs[1]); L(sub.outputs[0], frc.inputs[0]); L(frc.outputs[0], dash.inputs["Value"])
    L(sep.outputs["X"], fade.inputs["Value"]); L(dash.outputs["Result"], both.inputs[0]); L(fade.outputs["Result"], both.inputs[1])
    L(both.outputs[0], gate.inputs[0]); L(vis.outputs[0], gate.inputs[1]); L(gate.outputs[0], mix.inputs["Fac"])
    L(tr.outputs[0], mix.inputs[1]); L(em.outputs[0], mix.inputs[2]); L(mix.outputs[0], out.inputs["Surface"])

    def step(fr, t):
        val.outputs[0].default_value = speed * t
        val.outputs[0].keyframe_insert("default_value", frame=fr)
        vis.outputs[0].default_value = 1.0 if t0 <= t <= t1 else 0.0
        vis.outputs[0].keyframe_insert("default_value", frame=fr)
    S.bake(step)

    objs = []
    for i, pts in enumerate(paths):
        pts = [Vector(p) for p in pts]
        bm = bmesh.new()
        uvl = bm.loops.layers.uv.new("UVMap")
        ring, n, rings = 6, len(pts), []
        for k, p in enumerate(pts):
            t = (pts[min(k + 1, n - 1)] - pts[max(k - 1, 0)]).normalized()
            a = t.orthogonal().normalized()
            b = t.cross(a)
            rings.append([bm.verts.new(p + (a * math.cos(2 * math.pi * j / ring) + b * math.sin(2 * math.pi * j / ring)) * r)
                          for j in range(ring)])
        for k in range(n - 1):
            for j in range(ring):
                f = bm.faces.new((rings[k][j], rings[k][(j + 1) % ring], rings[k + 1][(j + 1) % ring], rings[k + 1][j]))
                for lp, (kk, jj) in zip(f.loops, ((k, j), (k, j + 1), (k + 1, j + 1), (k + 1, j))):
                    lp[uvl].uv = (kk / (n - 1), jj / ring)
        me = bpy.data.meshes.new(f"{S.P}{name}{i}")
        bm.to_mesh(me)
        bm.free()
        me.materials.append(m)
        ob = S.link(bpy.data.objects.new(f"{S.P}{name}{i}", me))
        ob.visible_shadow = False
        objs.append(ob)
    return objs


def funnel_paths(start_centre, end_centre, n=28, start_radius=1.2, end_radius=0.2, swirl=1.1, axis=(1, 0, 0), seed=5, steps=60):
    """Paths that converge from a wide cone into an opening (inlets, intakes, drains), swirling as they speed up."""
    import math
    rng = random.Random(seed)
    s0, s1, ax = Vector(start_centre), Vector(end_centre), Vector(axis).normalized()
    u = ax.orthogonal().normalized()
    v = ax.cross(u)
    out = []
    for i in range(n):
        ang = 2 * math.pi * i / n + rng.uniform(-0.1, 0.1)
        sp = rng.uniform(0.55, 1.0)
        pts = []
        for k in range(steps + 1):
            q = k / steps
            c = s0.lerp(s1, 1 - (1 - q) ** 1.6)
            rad = start_radius * sp * (1 - q) ** 1.3 + end_radius * q
            a = ang + swirl * q * q
            pts.append(c + (u * math.cos(a) + v * math.sin(a)) * rad)
        out.append(pts)
    return out
