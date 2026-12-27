"""Mesh builders. Every function returns the new object, linked to the Short's scene."""
import math

import bmesh
import bpy
from mathutils import Matrix, Vector


def _obj(S, name, bm, mats, smooth=True, loc=(0, 0, 0), parent=None):
    me = bpy.data.meshes.new(S.P + name)
    bm.to_mesh(me)
    bm.free()
    for m in mats:
        me.materials.append(m)
    if smooth:
        for p in me.polygons:
            p.use_smooth = True
    o = S.link(bpy.data.objects.new(S.P + name, me))
    o.location = loc
    if parent:
        o.parent = parent
    return o


def _axis(bm, axis):
    if axis == "Y":
        bmesh.ops.rotate(bm, verts=bm.verts, matrix=Matrix.Rotation(math.pi / 2, 3, "X"))
    elif axis == "X":
        bmesh.ops.rotate(bm, verts=bm.verts, matrix=Matrix.Rotation(math.pi / 2, 3, "Y"))


def cyl(S, name, r, depth, mat, axis="Z", seg=48, offset=(0, 0, 0), r2=None, smooth=True, **kw):
    """Cylinder (or cone with r2) centred on offset, along axis."""
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r, radius2=r if r2 is None else r2, depth=depth)
    _axis(bm, axis)
    bmesh.ops.translate(bm, verts=bm.verts, vec=Vector(offset))
    return _obj(S, name, bm, [mat], smooth, **kw)


def box(S, name, size, mat, offset=(0, 0, 0), bevel=0.0, cut_mat=None, **kw):
    """Box of size (x, y, z). With cut_mat, the front (-Y) face gets the cutaway colour."""
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1)
    bmesh.ops.scale(bm, verts=bm.verts, vec=Vector(size))
    bmesh.ops.translate(bm, verts=bm.verts, vec=Vector(offset))
    if bevel:
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel, segments=2, affect="EDGES")
    mats = [mat]
    if cut_mat:
        mats.append(cut_mat)
        for f in bm.faces:
            if f.normal.y < -0.9:
                f.material_index = 1
    return _obj(S, name, bm, mats, smooth=False, **kw)


def sphere(S, name, r, mat, loc=(0, 0, 0), seg=32, **kw):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=seg // 2, radius=r)
    return _obj(S, name, bm, [mat], loc=loc, **kw)


def torus(S, name, R, r, mat, axis="Z", seg=48, rseg=16, offset=(0, 0, 0), **kw):
    bm = bmesh.new()
    rings = []
    for i in range(seg):
        a = 2 * math.pi * i / seg
        ring = []
        for j in range(rseg):
            b = 2 * math.pi * j / rseg
            d = R + r * math.cos(b)
            ring.append(bm.verts.new((d * math.cos(a), d * math.sin(a), r * math.sin(b))))
        rings.append(ring)
    for i in range(seg):
        for j in range(rseg):
            bm.faces.new((rings[i][j], rings[(i + 1) % seg][j], rings[(i + 1) % seg][(j + 1) % rseg], rings[i][(j + 1) % rseg]))
    _axis(bm, axis)
    bmesh.ops.translate(bm, verts=bm.verts, vec=Vector(offset))
    return _obj(S, name, bm, [mat], **kw)


def half_tube(S, name, r_in, r_out, z0, z1, mat, cut_mat, seg=56, a0=0.0, a1=math.pi, **kw):
    """Cutaway tube: only the back half (angles a0..a1 around Z, y >= 0 by default); cut faces get cut_mat."""
    bm = bmesh.new()
    rings = []
    for r, z in ((r_in, z0), (r_in, z1), (r_out, z0), (r_out, z1)):
        rings.append([bm.verts.new((r * math.cos(a0 + (a1 - a0) * i / seg), r * math.sin(a0 + (a1 - a0) * i / seg), z))
                      for i in range(seg + 1)])
    ib, it, ob, ot = rings
    for i in range(seg):
        bm.faces.new((ib[i], it[i], it[i + 1], ib[i + 1]))
        bm.faces.new((ob[i], ob[i + 1], ot[i + 1], ot[i]))
        bm.faces.new((it[i], ot[i], ot[i + 1], it[i + 1]))
        bm.faces.new((ib[i], ib[i + 1], ob[i + 1], ob[i]))
    for i in (0, seg):
        f = bm.faces.new((ib[i], ob[i], ot[i], it[i]))
        f.material_index = 1
        f.smooth = False
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return _obj(S, name, bm, [mat, cut_mat], **kw)


def gear(S, name, teeth, r, thick, mat, axis="Y", tooth=None, hole=0.0, loc=(0, 0, 0), **kw):
    """Spur gear centred on its own origin at loc, so it spins in place. Two gears mesh when
    their centres are r1 + r2 apart and they share the same module (2r / teeth)."""
    module = 2 * r / teeth
    tooth = tooth or 1.1 * module
    ro, ri = r + tooth * 0.5, r - tooth * 0.6
    bm = bmesh.new()
    n = teeth * 4
    top, bot = [], []
    for i in range(n):
        a = 2 * math.pi * i / n
        rr = ro if (i % 4) in (1, 2) else ri
        for lst, z in ((top, thick / 2), (bot, -thick / 2)):
            lst.append(bm.verts.new((rr * math.cos(a), rr * math.sin(a), z)))
    for i in range(n):
        bm.faces.new((top[i], bot[i], bot[(i + 1) % n], top[(i + 1) % n]))
    bm.faces.new(list(reversed(top)))
    bm.faces.new(bot)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    _axis(bm, axis)
    o = _obj(S, name, bm, [mat], smooth=False, loc=loc, **kw)
    o["teeth"] = teeth
    return o


def helix(S, name, r, pitch, turns, wire, mat, axis="Z", offset=(0, 0, 0), **kw):
    """Coil spring as a curve with bevel (cheap, smooth)."""
    cu = bpy.data.curves.new(S.P + name, "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth = wire
    cu.bevel_resolution = 4
    sp = cu.splines.new("POLY")
    n = int(turns * 32)
    sp.points.add(n)
    for i in range(n + 1):
        a = 2 * math.pi * i / 32
        sp.points[i].co = (r * math.cos(a), r * math.sin(a), pitch * a / (2 * math.pi), 1)
    o = S.link(bpy.data.objects.new(S.P + name, cu))
    cu.materials.append(mat)
    if axis == "Y":
        o.rotation_euler = (math.pi / 2, 0, 0)
    elif axis == "X":
        o.rotation_euler = (0, math.pi / 2, 0)
    o.location = offset
    if kw.get("parent"):
        o.parent = kw["parent"]
    return o


def tube_path(S, name, points, radius, mat, **kw):
    """Pipe along a polyline of 3D points (curve with bevel)."""
    cu = bpy.data.curves.new(S.P + name, "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth = radius
    cu.bevel_resolution = 6
    sp = cu.splines.new("BEZIER")
    sp.bezier_points.add(len(points) - 1)
    for bp, p in zip(sp.bezier_points, points):
        bp.co = p
        bp.handle_left_type = bp.handle_right_type = "AUTO"
    cu.materials.append(mat)
    o = S.link(bpy.data.objects.new(S.P + name, cu))
    if kw.get("parent"):
        o.parent = kw["parent"]
    return o


def arrow(S, name, start, end, r, mat, head=2.5, **kw):
    """Solid arrow from start to end (for forces, flow direction)."""
    s, e = Vector(start), Vector(end)
    d = e - s
    L = d.length
    hl = min(r * head * 2, L * 0.4)
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=24, radius1=r, radius2=r, depth=L - hl)
    bmesh.ops.translate(bm, verts=bm.verts, vec=(0, 0, (L - hl) / 2))
    g = bmesh.ops.create_cone(bm, cap_ends=True, segments=24, radius1=r * head, radius2=0, depth=hl)
    bmesh.ops.translate(bm, verts=g["verts"], vec=(0, 0, L - hl / 2))
    o = _obj(S, name, bm, [mat], **kw)
    o.location = s
    o.rotation_euler = d.to_track_quat("Z", "Y").to_euler()
    return o


def text(S, name, body, mat, size=0.2, loc=(0, 0, 0), extrude=0.01, align="CENTER", font=None):
    """3D text in the scene (prefer burned-in labels from spec for readability)."""
    cu = bpy.data.curves.new(S.P + name, "FONT")
    cu.body, cu.size, cu.extrude, cu.align_x = body, size, extrude, align
    if font:
        cu.font = bpy.data.fonts.load(font, check_existing=True)
    cu.materials.append(mat)
    o = S.link(bpy.data.objects.new(S.P + name, cu))
    o.location = loc
    o.rotation_euler = (math.pi / 2, 0, 0)
    return o


def impeller(S, name, blades, r_hub, r_tip, length, mat, axis="X", twist=35.0, thick=0.02, loc=(0, 0, 0), hub_mat=None, **kw):
    """Fan / turbine / compressor wheel centred on its origin, spinning about axis.
    Blades are thin curved plates from hub to tip, swept by `twist` degrees along the length."""
    bm = bmesh.new()
    g = bmesh.ops.create_cone(bm, cap_ends=True, segments=32, radius1=r_hub * 1.25, radius2=r_hub * 0.55, depth=length)
    hub_faces = set(f for f in bm.faces)
    nseg = 6
    for b in range(blades):
        base = 2 * math.pi * b / blades
        rows = []
        for k in range(nseg + 1):
            u = k / nseg
            z = -length / 2 + u * length
            a = base + math.radians(twist) * u
            rh = r_hub * (1.25 - 0.7 * u)
            row = []
            for rr, dt in ((rh, -thick), (r_tip, -thick), (r_tip, thick), (rh, thick)):
                aa = a + dt / max(rr, 1e-3)
                row.append(bm.verts.new((rr * math.cos(aa), rr * math.sin(aa), z)))
            rows.append(row)
        for k in range(nseg):
            r0, r1 = rows[k], rows[k + 1]
            for i in range(4):
                bm.faces.new((r0[i], r0[(i + 1) % 4], r1[(i + 1) % 4], r1[i]))
        bm.faces.new(list(reversed(rows[0])))
        bm.faces.new(rows[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mats = [mat] + ([hub_mat] if hub_mat else [])
    if hub_mat:
        for f in bm.faces:
            if f in hub_faces:
                f.material_index = 1
    _axis(bm, axis)
    return _obj(S, name, bm, mats, smooth=False, loc=loc, **kw)


def volute(S, name, r_min, r_max, tube, mat, cut_mat, axis="X", loc=(0, 0, 0), seg=64, rseg=24, outlet=0.6, **kw):
    """Snail-shell housing (turbo turbine/compressor, pumps), cut in half to show the wheel.
    The scroll grows from r_min to r_max and ends in a straight tangential outlet."""
    bm = bmesh.new()
    rings = []
    for i in range(seg + 1):
        u = i / seg
        a = 2 * math.pi * u * 0.92
        R = r_min + (r_max - r_min) * u
        tr = tube * (0.45 + 0.55 * u)
        c = Vector((R * math.cos(a), R * math.sin(a), 0))
        radial = Vector((math.cos(a), math.sin(a), 0))
        ring = []
        for j in range(rseg + 1):
            b = math.pi * j / rseg  # half section only (cutaway)
            ring.append(bm.verts.new(c + radial * (tr * math.cos(b)) + Vector((0, 0, -tr * math.sin(b)))))
        rings.append(ring)
    # straight outlet along the tangent at the end
    a = 2 * math.pi * 0.92
    tang = Vector((-math.sin(a), math.cos(a), 0))
    last = rings[-1]
    out = [bm.verts.new(v.co + tang * outlet) for v in last]
    rings.append(out)
    for i in range(len(rings) - 1):
        for j in range(rseg):
            bm.faces.new((rings[i][j], rings[i + 1][j], rings[i + 1][j + 1], rings[i][j + 1]))
    bmesh.ops.solidify(bm, geom=list(bm.faces), thickness=0.03)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    for f in bm.faces:
        if abs(f.normal.z) > 0.95 and abs(f.calc_center_median().z) < 0.02:
            f.material_index = 1
    _axis(bm, axis)
    return _obj(S, name, bm, [mat, cut_mat], loc=loc, **kw)
