"""Module 06 - the earlier binding modes expressed as dense weights (for metric comparison only):
single    = Module 05 mesh_bound_single (every vertex 100 % rigid_bone)
temporary = Module 05.1 mesh_smoke_hip_coordinated (hip_coordinated for pelvis/leg_near, two_bone smoke weights
            elsewhere, single bone where neither exists) - exactly MeshRendererBuilder.set_mode's logic."""
from __future__ import annotations

import numpy as np


def single(mdef: dict) -> dict:
    out = {}
    for pid, m in mdef["meshes"].items():
        out[pid] = ([m["rigid_bone"]], np.ones((m["vertex_count"], 1)))
    return out


def temporary(mdef: dict, smoke: dict) -> dict:
    out = {}
    for pid, m in mdef["meshes"].items():
        n = m["vertex_count"]
        src = None
        if pid in smoke.get("hip_coordinated", {}):
            src = smoke["hip_coordinated"][pid]["bones"]
        elif pid in smoke.get("two_bone", {}):
            src = smoke["two_bone"][pid]["bones"]
        if src is None:
            out[pid] = ([m["rigid_bone"]], np.ones((n, 1)))
        else:
            bones = list(src.keys())
            out[pid] = (bones, np.stack([np.array(src[b], float) for b in bones], 1))
    return out
