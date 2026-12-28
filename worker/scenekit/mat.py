"""Material library. Shared materials are named SK_*; pass unique=True for one you will animate."""
import bpy

_n = [0]


def principled(name, base, metal=0.0, rough=0.4, emit=None, estr=0.0, alpha=1.0, aniso=0.0,
               bump=0.0, coat=0.0, sss=0.0, unique=False):
    if unique:
        _n[0] += 1
        name = f"{name}.{_n[0]:03d}"
    full = "SK_" + name
    m = bpy.data.materials.get(full)
    if m and not unique:
        return m
    m = m or bpy.data.materials.new(full)
    m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes):
        if n.type not in ("BSDF_PRINCIPLED", "OUTPUT_MATERIAL"):
            nt.nodes.remove(n)
    b = nt.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*base, 1)
    b.inputs["Metallic"].default_value = metal
    b.inputs["Roughness"].default_value = rough
    b.inputs["Anisotropic"].default_value = aniso
    b.inputs["Coat Weight"].default_value = coat
    b.inputs["Subsurface Weight"].default_value = sss
    b.inputs["Emission Color"].default_value = (*(emit or base), 1)
    b.inputs["Emission Strength"].default_value = estr
    b.inputs["Alpha"].default_value = alpha
    if bump:
        tex = nt.nodes.new("ShaderNodeTexNoise")
        tex.inputs["Scale"].default_value = 140
        tex.inputs["Detail"].default_value = 8
        bp = nt.nodes.new("ShaderNodeBump")
        bp.inputs["Strength"].default_value = bump
        bp.inputs["Distance"].default_value = 0.002
        nt.links.new(tex.outputs["Fac"], bp.inputs["Height"])
        nt.links.new(bp.outputs["Normal"], b.inputs["Normal"])
    return m


def bsdf(m):
    return m.node_tree.nodes["Principled BSDF"]


def key(m, socket, value, frame):
    """Set and keyframe a Principled input, e.g. key(m, 'Emission Strength', 5, 120)."""
    s = bsdf(m).inputs[socket]
    s.default_value = (*value, 1) if isinstance(value, tuple) and len(value) == 3 else value
    s.keyframe_insert("default_value", frame=frame)


# ---- metals and solids ----
def alu():        return principled("CastAlu", (0.78, 0.78, 0.80), 1, 0.42, bump=0.25)
def steel():      return principled("BrushedSteel", (0.62, 0.63, 0.66), 1, 0.22, aniso=0.7)
def chrome():     return principled("Chrome", (0.9, 0.9, 0.92), 1, 0.06)
def dark_steel(): return principled("DarkSteel", (0.12, 0.12, 0.13), 1, 0.33)
def copper():     return principled("Copper", (0.95, 0.45, 0.25), 1, 0.25)
def brass():      return principled("Brass", (0.9, 0.65, 0.25), 1, 0.3)
def rubber():     return principled("Rubber", (0.02, 0.02, 0.02), 0, 0.8)
def ceramic():    return principled("Ceramic", (0.9, 0.9, 0.87), 0, 0.25, coat=1.0)
def paint(rgb, name="Paint"):  return principled(f"{name}_{rgb[0]:.2f}_{rgb[1]:.2f}_{rgb[2]:.2f}", rgb, 0, 0.35, coat=1.0)
def plastic(rgb, name="Plastic"): return principled(f"{name}_{rgb[0]:.2f}_{rgb[1]:.2f}_{rgb[2]:.2f}", rgb, 0, 0.45)


def cut(accent=(1.0, 0.10, 0.007)):
    """Cutaway section face: flat accent colour with a little glow."""
    return principled(f"Cut_{accent[0]:.2f}_{accent[1]:.2f}_{accent[2]:.2f}", accent, 0, 0.45, emit=accent, estr=0.35, coat=0.6)


def emissive(rgb, strength=5.0, name="Glow", unique=False, alpha=1.0):
    return principled(f"{name}_{rgb[0]:.2f}_{rgb[1]:.2f}_{rgb[2]:.2f}", rgb, 0, 0.3, emit=rgb, estr=strength,
                      alpha=alpha, unique=unique)


# ---- cheap stand-ins for expensive transmission ----
def glass_fake(tint=(0.75, 0.88, 1.0), alpha=0.18, name="GlassFake"):
    """Reads as glass/ice: mostly transparent, glossy coat, faint edge glow. ~4x cheaper than transmission."""
    m = principled(name, tint, 0, 0.05, emit=tint, estr=0.15, alpha=alpha, coat=1.0)
    nt = m.node_tree
    if not any(n.type == "FRESNEL" for n in nt.nodes):
        fr, mx = nt.nodes.new("ShaderNodeFresnel"), nt.nodes.new("ShaderNodeMath")
        fr.inputs["IOR"].default_value = 1.45
        mx.operation = "MAXIMUM"
        mx.inputs[1].default_value = alpha
        nt.links.new(fr.outputs["Fac"], mx.inputs[0])
        nt.links.new(mx.outputs["Value"], bsdf(m).inputs["Alpha"])
    return m


def water_fake(tint=(0.2, 0.5, 0.9), alpha=0.35):
    return glass_fake(tint, alpha, name="WaterFake")


def ice_fake():
    return glass_fake((0.8, 0.92, 1.0), 0.25, name="IceFake")


# ---- atoms (CPK colours) ----
ATOM = {"H": (0.95, 0.95, 0.95), "O": (0.85, 0.06, 0.04), "C": (0.08, 0.08, 0.09), "N": (0.1, 0.25, 0.95),
        "Na": (0.55, 0.3, 0.9), "Cl": (0.15, 0.85, 0.15), "Fe": (0.8, 0.45, 0.2), "S": (0.95, 0.85, 0.1)}


def atom(el):
    return principled(f"Atom_{el}", ATOM.get(el, (0.7, 0.7, 0.7)), 0, 0.25, coat=1.0)


# ---- real refraction: use these only inside S.cycles_shot() ranges (EEVEE cannot see through them well) ----
def _transmissive(name, tint, ior, rough):
    m = principled(name, tint, 0, rough)
    b = bsdf(m)
    b.inputs["IOR"].default_value = ior
    b.inputs["Transmission Weight"].default_value = 1.0
    return m


def glass_real(tint=(0.95, 0.97, 1.0)):
    return _transmissive("GlassReal", tint, 1.5, 0.0)


def water_real(tint=(0.55, 0.8, 0.95)):
    return _transmissive("WaterReal", tint, 1.33, 0.01)


def ice_real(tint=(0.86, 0.94, 1.0)):
    """Clear ice: IOR 1.31, frosted patches (noise roughness) and a slightly melted surface (bump)."""
    m = bpy.data.materials.get("SK_IceReal")
    if m:
        return m
    m = _transmissive("IceReal", tint, 1.31, 0.06)
    nt, b = m.node_tree, bsdf(m)
    nz = nt.nodes.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 6; nz.inputs["Detail"].default_value = 10
    rr = nt.nodes.new("ShaderNodeMapRange"); rr.inputs["To Min"].default_value = 0.02; rr.inputs["To Max"].default_value = 0.22
    nt.links.new(nz.outputs["Fac"], rr.inputs["Value"]); nt.links.new(rr.outputs["Result"], b.inputs["Roughness"])
    nz2 = nt.nodes.new("ShaderNodeTexNoise"); nz2.inputs["Scale"].default_value = 30
    bp = nt.nodes.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = 0.15
    nt.links.new(nz2.outputs["Fac"], bp.inputs["Height"]); nt.links.new(bp.outputs["Normal"], b.inputs["Normal"])
    return m


def ghost(S, objs, keys):
    """Fade imported parts to see inside them. keys: [(time_s, alpha), ...]; alpha 1 = solid.
    Each object gets its own copies of its materials, so other parts keep their look."""
    fac = None
    for o in objs:
        for slot in o.material_slots:
            if not slot.material:
                continue
            m = slot.material.copy()
            slot.material = m
            m.use_nodes = True
            try:
                m.surface_render_method = "BLENDED"
            except Exception:
                m.blend_method = "BLEND"
            nt = m.node_tree
            out = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL")
            src = out.inputs["Surface"].links[0].from_socket if out.inputs["Surface"].links else None
            if src is None:
                continue
            tr = nt.nodes.new("ShaderNodeBsdfTransparent")
            mix = nt.nodes.new("ShaderNodeMixShader")
            nt.links.new(tr.outputs[0], mix.inputs[1])
            nt.links.new(src, mix.inputs[2])
            nt.links.new(mix.outputs[0], out.inputs["Surface"])
            for t, a in keys:
                mix.inputs["Fac"].default_value = a
                mix.inputs["Fac"].keyframe_insert("default_value", frame=S.f(t))
            fac = mix
    return fac


def heat(S, objs, keys, colour=(1.0, 0.28, 0.04), max_strength=6.0):
    """Make parts glow with heat. keys: [(time_s, 0..1), ...]."""
    for o in objs:
        for slot in o.material_slots:
            if not slot.material:
                continue
            m = slot.material.copy()
            slot.material = m
            b = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
            if not b:
                continue
            b.inputs["Emission Color"].default_value = (*colour, 1)
            for t, k in keys:
                b.inputs["Emission Strength"].default_value = k * max_strength
                b.inputs["Emission Strength"].keyframe_insert("default_value", frame=S.f(t))


def repaint(objs, colour, metallic=0.2, rough=0.35):
    """Replace imported materials with plain paint (also removes printed logos or lettering)."""
    m = principled("Paint%02x%02x%02x" % tuple(int(c * 255) for c in colour[:3]), colour, metallic, rough)
    for o in objs:
        for i in range(len(o.material_slots)):
            o.material_slots[i].material = m
    return m
