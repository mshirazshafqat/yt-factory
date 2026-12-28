"""scenekit: reusable Blender building blocks for the YT Factory Shorts.

Use inside Blender (MCP or background):
    import sys; sys.path.insert(0, "/Users/<you>/Movies/YT-Factory/worker")
    import importlib, scenekit as sk; importlib.reload(sk)
    S = sk.Short("machine", "how-a-gearbox-works", job_dir)   # reads words.json, sets up scene
    ... build with sk.geo / sk.mech / sk.mol / sk.flow ...
    S.shots([...]); S.save(); S.stills([...])

New standard (29 Dec), measured on the M1 Pro:
  EEVEE with ray tracing, native 1080x1920, studio HDRI: ~3 s/frame. This is the default.
  Cycles 64 samples + denoise: ~18 s/frame (36 s at 128). Only for water, glass and ice: S.cycles_shot(t0, t1), keep it under 8 s,
  with sk.mat.ice_real / water_real / glass_real and S.lights(in_reflections=False).
  Real models first (sk.assets), code-built shapes only for simple parts. Gas and liquid flow: sk.flow.streaks.
"""
from . import core, mat, geo, mech, mol, flow, assets  # noqa: F401
from .core import Short, ss, smooth, lerp  # noqa: F401
