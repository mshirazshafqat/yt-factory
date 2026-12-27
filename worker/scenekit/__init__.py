"""scenekit: reusable Blender building blocks for the YT Factory Shorts.

Use inside Blender (MCP or background):
    import sys; sys.path.insert(0, "/Users/<you>/Movies/YT-Factory/worker")
    import importlib, scenekit as sk; importlib.reload(sk)
    S = sk.Short("machine", "how-a-gearbox-works", job_dir)   # reads words.json, sets up scene
    ... build with sk.geo / sk.mech / sk.mol / sk.flow ...
    S.shots([...]); S.save(); S.stills([...])

Speed rules (measured on the M1 Pro GPU at 720x1280, 32 samples):
  metal/plastic scenes ~4 s/frame; real glass/water transmission 3-4x slower.
  Use sk.mat.glass_fake / water_fake (alpha + fresnel + emission) instead of transmission.
"""
from . import core, mat, geo, mech, mol, flow  # noqa: F401
from .core import Short, ss, smooth, lerp  # noqa: F401
