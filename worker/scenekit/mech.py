"""Mechanisms: rotation, gear trains, crank-slider, cams, cutaway engine cylinder."""
import math

from . import geo, mat


def key_rot(obj, axis, radians, frame):
    r = list(obj.rotation_euler)
    r[axis] = radians
    obj.rotation_euler = r
    obj.keyframe_insert("rotation_euler", index=axis, frame=frame)


def key_loc(obj, loc, frame, axes=(0, 1, 2)):
    obj.location = loc
    for a in axes:
        obj.keyframe_insert("location", index=a, frame=frame)


def key_scale(obj, s, frame):
    obj.scale = s if isinstance(s, (tuple, list)) else (s, s, s)
    obj.keyframe_insert("scale", frame=frame)


def show(obj, visible, frame):
    """Hide/show by scale (works in renders without visibility keyframes)."""
    key_scale(obj, obj.get("_s", 1.0) if visible else 0.001, frame)


def spin(S, obj, angle_fn, axis=1):
    """Bake rotation: angle_fn(t) -> degrees."""
    S.bake(lambda fr, t: key_rot(obj, axis, math.radians(angle_fn(t)), fr))


def gear_train(S, gears, angle_fn, axis=1):
    """gears: list of gear objects meshing in a chain. First follows angle_fn(t) degrees;
    each next turns the other way by the teeth ratio, offset half a tooth so teeth interlock."""
    def step(fr, t):
        a = angle_fn(t)
        for i, g in enumerate(gears):
            key_rot(g, axis, math.radians(a), fr)
            if i + 1 < len(gears):
                n0, n1 = gears[i]["teeth"], gears[i + 1]["teeth"]
                a = -a * n0 / n1 + 180.0 / n1
    S.bake(step)


def crank_slider(r, l, theta_deg):
    """Returns (pin_height, crankpin_x, crankpin_z, rod_angle_rad) for crank radius r, rod length l."""
    th = math.radians(theta_deg)
    cx, cz = r * math.sin(th), r * math.cos(th)
    zp = cz + math.sqrt(l * l - (r * math.sin(th)) ** 2)
    return zp, cx, cz, math.asin(-r * math.sin(th) / l)


def lift(phase, open_deg, close_deg, peak):
    """Valve/cam lift: half-sine between open and close angles."""
    if open_deg <= phase <= close_deg:
        return peak * math.sin(math.pi * (phase - open_deg) / (close_deg - open_deg))
    return 0.0


def cylinder_rig(S, name="Cyl", bore=0.42, wall=0.2, crank_r=0.32, rod_l=1.05, x=0.0, accent=None, head=True):
    """Cutaway engine cylinder with piston, rod and crank at x. Returns rig dict; call rig['pose'](theta, frame).
    Theta 0 = piston at top. Built from the engine Short; reuse for pumps, compressors, multi-cylinder engines."""
    cut = mat.cut(accent or (1.0, 0.10, 0.007))
    alu, steel, dark = mat.alu(), mat.steel(), mat.dark_steel()
    deck = crank_r + rod_l + 0.25
    root = S.empty(name, (x, 0, 0))
    geo.half_tube(S, name + "Liner", bore, bore + wall, deck - 0.84, deck, alu, cut, parent=root)
    if head:
        geo.box(S, name + "Deck", (2 * (bore + wall) + 0.04, 0.66, 0.1), alu, offset=(0, 0.33, deck + 0.05), cut_mat=cut, parent=root)
    crank = S.empty(name + "Crank", parent=root)
    geo.cyl(S, name + "Journal", 0.12, 0.6, steel, "Y", parent=crank)
    for y in (-0.13, 0.13):
        geo.cyl(S, f"{name}Web{y}", 0.34, 0.07, dark, "Y", offset=(0, y, -0.10), parent=crank)
        geo.cyl(S, f"{name}Lobe{y}", 0.17, 0.07, dark, "Y", offset=(0, y, crank_r), parent=crank)
    geo.cyl(S, name + "CrankPin", 0.10, 0.33, steel, "Y", offset=(0, 0, crank_r), parent=crank)
    rod = S.empty(name + "Rod", parent=root)
    geo.box(S, name + "RodBeam", (0.14, 0.09, rod_l), steel, offset=(0, 0, rod_l / 2), parent=rod)
    geo.cyl(S, name + "BigEnd", 0.16, 0.12, steel, "Y", parent=rod)
    geo.cyl(S, name + "SmallEnd", 0.11, 0.12, steel, "Y", offset=(0, 0, rod_l), parent=rod)
    piston = S.empty(name + "Piston", parent=root)
    geo.cyl(S, name + "PistonBody", bore - 0.01, 0.5, alu, offset=(0, 0, -0.02), parent=piston)
    for i, z in enumerate((0.18, 0.13, 0.08)):
        geo.cyl(S, f"{name}Ring{i}", bore - 0.005, 0.02, dark, offset=(0, 0, z), parent=piston)
    geo.cyl(S, name + "Pin", 0.08, 0.6, steel, "Y", parent=piston)

    def pose(theta, frame):
        zp, cx, cz, a = crank_slider(crank_r, rod_l, theta)
        key_rot(crank, 1, math.radians(theta), frame)
        key_loc(rod, (cx, 0, cz), frame, (0, 2))
        key_rot(rod, 1, a, frame)
        key_loc(piston, (0, 0, zp), frame, (2,))
        return zp
    return {"root": root, "crank": crank, "rod": rod, "piston": piston, "deck": deck, "crown": 0.23, "pose": pose}
