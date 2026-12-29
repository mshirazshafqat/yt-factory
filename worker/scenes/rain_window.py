# Rain on a window at night, city lights in blur (Poly Haven CC0 HDRI). Builds worker/scenes/_rain_window.blend for worker/pomodoro.py.
# Blender: rain on a window at night, city lights blurred behind. argv: outdir
import bpy, sys, os, math
from mathutils import Vector
out = sys.argv[sys.argv.index("--") + 1]   # path of the .blend to write
PH = "/Users/mshirazshafqat/Movies/YT-Factory/assets/polyhaven"
bpy.ops.wm.read_factory_settings(use_empty=True)
S = bpy.context.scene; S.render.engine = "BLENDER_EEVEE"; S.render.resolution_x, S.render.resolution_y = 1920, 1080; S.render.fps = 24
e = S.eevee; e.taa_render_samples = 40
try: e.use_raytracing = True
except Exception: pass
p = bpy.context.preferences.addons["cycles"].preferences; p.compute_device_type = "METAL"; p.refresh_devices()
for d in p.devices: d.use = d.type == "METAL"
S.view_settings.view_transform = "AgX"
# night city
w = S.world = bpy.data.worlds.new("Night"); w.use_nodes = True; wn = w.node_tree
env = wn.nodes.new("ShaderNodeTexEnvironment"); env.image = bpy.data.images.load(f"{PH}/hansaplatz/hansaplatz_2k.hdr")
mp = wn.nodes.new("ShaderNodeMapping"); tc = wn.nodes.new("ShaderNodeTexCoord"); mp.inputs["Rotation"].default_value[2] = math.radians(200)
wn.links.new(tc.outputs["Generated"], mp.inputs["Vector"]); wn.links.new(mp.outputs[0], env.inputs["Vector"])
bg = wn.nodes["Background"]; bg.inputs["Strength"].default_value = 0.85; wn.links.new(env.outputs[0], bg.inputs[0])
# glass with rain: big drops + fine mist, both as bump in a clear glass
g = bpy.data.materials.new("Rain"); g.use_nodes = True; nt = g.node_tree; bs = nt.nodes["Principled BSDF"]
bs.inputs["Transmission Weight"].default_value = 1.0; bs.inputs["Roughness"].default_value = 0.0; bs.inputs["IOR"].default_value = 1.33
tco = nt.nodes.new("ShaderNodeTexCoord"); add = None
def drops(scale, stretch, lo, hi, strength):
    m = nt.nodes.new("ShaderNodeMapping"); m.inputs["Scale"].default_value = (1, stretch, 1)
    v = nt.nodes.new("ShaderNodeTexVoronoi"); v.inputs["Scale"].default_value = scale; v.feature = "SMOOTH_F1"; v.inputs["Randomness"].default_value = 1
    r = nt.nodes.new("ShaderNodeMapRange"); r.inputs[1].default_value = lo; r.inputs[2].default_value = hi; r.inputs[3].default_value = strength; r.inputs[4].default_value = 0
    nt.links.new(tco.outputs["Object"], m.inputs["Vector"]); nt.links.new(m.outputs[0], v.inputs["Vector"]); nt.links.new(v.outputs["Distance"], r.inputs[0])
    return r, m
big, m1 = drops(30, 0.7, 0.0, 0.17, 1.0); small, m2 = drops(95, 1.0, 0.0, 0.1, 0.6)
for m_, speed in ((m1, 0.0009), (m2, 0.00012)):
    d_ = m_.inputs["Location"].driver_add("default_value", 1).driver; d_.type = "SCRIPTED"; d_.expression = f"frame*{speed}"
mx = nt.nodes.new("ShaderNodeMath"); mx.operation = "MAXIMUM"; nt.links.new(big.outputs[0], mx.inputs[0]); nt.links.new(small.outputs[0], mx.inputs[1])
bump = nt.nodes.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 1.0; bump.inputs["Distance"].default_value = 0.02
nt.links.new(mx.outputs[0], bump.inputs["Height"]); nt.links.new(bump.outputs[0], bs.inputs["Normal"])
bpy.ops.mesh.primitive_plane_add(size=1, location=(0, 0, 1.5), rotation=(math.pi / 2, 0, 0)); glass = bpy.context.active_object
glass.scale = (1.4, 2.4, 1); glass.data.materials.append(g)
# window frame bar and sill, dark wood
fr = bpy.data.materials.new("Frame"); fr.use_nodes = True; fr.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.06, 0.04, 0.03, 1)
for loc, sc in (((0.33, -0.02, 1.5), (0.04, 0.05, 2.4)), ((0, -0.08, 0.55), (1.4, 0.3, 0.05))):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc); b = bpy.context.active_object; b.scale = sc; b.data.materials.append(fr)
# camera close to the glass, focused on the drops, city melts into bokeh
cd_ = bpy.data.cameras.new("Cam"); cam = bpy.data.objects.new("Cam", cd_); S.collection.objects.link(cam); S.camera = cam
cd_.lens = 35; cd_.dof.use_dof = True; cd_.dof.aperture_fstop = 1.2
cam.location = (0.0, -0.75, 1.15); cam.rotation_euler = (math.radians(88), 0, 0); cd_.lens = 30; cd_.dof.focus_distance = 0.75
bpy.ops.wm.save_as_mainfile(filepath=out)
print("LOOPSCENE_DONE")
