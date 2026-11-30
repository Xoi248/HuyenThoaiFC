#!/usr/bin/env python3
"""Module 06.1H - pose-space corrective deformation "angle-blend crease corrective" (CPU model + definition builder).

Problem (measured in 06.1A): linear blend skinning of a vertex shared by a parent bone p and its direct child c moves it by
    M = w_p I + w_c R(d)      (rotation d of c relative to p, about the joint pivot o, in rest space)
so its distance to the pivot shrinks by |w_p + w_c e^{id}| (= cos(d/2) at w = 0.5). The inner crease folds into a slit and
the outer side loses volume -> the visible elbow / knee / neck gaps.

Corrective: a REST-SPACE offset D added to the polygon before Godot's skinning (weights, skeleton, texture untouched):
    LBS(v + D) == o + R(w_c d)(v - o)          (the vertex follows the blended ANGLE, i.e. an arc around the joint)
    complex form, z = v - o:   D = z * ( e^{i w_c d} / (w_p + w_c e^{i d}) - 1 )
  * exact closed form, depends only on the relative joint angle d -> evaluated at runtime, no sampled shapes
  * d = 0 -> D = 0 exactly (rest pose unchanged, A02)
  * applied only to vertices whose quantised Godot weights are EXACTLY {p, c} (sum 65535 on the pair); every other vertex D = 0
  * toggle per character (corrective_enabled) and per joint (definition "joints[].enabled")
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
MD = ROOT / "assets/characters/base/metadata"
sys.path.insert(0, str(ROOT / "tools/character_factory/auto_weights"))
from kinematics import Skeleton  # noqa: E402

SCHEMA = "1.0.0"


def sha(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def build(mesh_path: Path, weights_path: Path, skel_path: Path, joints_cfg: list, min_child_w: float = 1e-6) -> dict:
    sk = Skeleton(skel_path)
    mdef = json.loads(mesh_path.read_text())
    wdef = json.loads(weights_path.read_text())
    joints = []
    for j in joints_cfg:
        p, c = j["parent_bone"], j["child_bone"]
        assert sk.parent[c] == p, f"{c} is not a direct child of {p}"
        o = sk.rest_global[c][:2, 2]
        joints.append({**j, "pivot_character": [float(o[0]), float(o[1])]})
    meshes, counts = {}, {}
    for pid, m in mdef["meshes"].items():
        dw = wdef["meshes"][pid]["dense_weights"]
        n = m["vertex_count"]
        # Godot-exact unorm16 values (the exporter guarantees sum == 65535)
        K = {b: np.rint(np.array(v, float) * 65535.0).astype(np.int64) for b, v in dw.items()}
        entries = []
        for ji, j in enumerate(joints):
            p, c = j["parent_bone"], j["child_bone"]
            if p not in K or c not in K:
                continue
            kp, kc = K[p], K[c]
            pair_only = (kp + kc == 65535)
            mixed = pair_only & (kc > 0) & (kp > 0)
            for vi in np.nonzero(mixed)[0]:
                entries.append([ji, int(vi), float(kc[vi] / 65535.0)])
        if entries:
            meshes[pid] = {"vertex_count": n, "entries": entries}
        counts[pid] = len(entries)
    return {
        "schema_version": SCHEMA, "corrective_set_id": "angle_blend_v1__" + weights_path.stem, "generator_version": "06.1.0",
        "method": "angle_blend_crease_corrective (closed form, runtime): D = (v - o) * (exp(i wc d) / (wp + wc exp(i d)) - 1)",
        "mesh_definition_path": "res://" + str(mesh_path.relative_to(ROOT)), "mesh_definition_hash": sha(mesh_path),
        "skin_weights_path": "res://" + str(weights_path.relative_to(ROOT)), "skin_weights_hash": sha(weights_path),
        "skeleton_definition_path": "res://" + str(skel_path.relative_to(ROOT)), "skeleton_definition_hash": sha(skel_path),
        "rest_displacement": "exactly 0 (d = 0)", "joints": joints, "meshes": meshes, "vertex_counts": counts,
        "entry_format": "[joint_index, vertex_index, child_weight]; parent_weight = 1 - child_weight",
    }


def offsets(cdef: dict, V_by_part: dict, raw: dict, enabled: set | None = None) -> dict:
    """rest-space offsets per part for a raw pose (bone -> raw radians delta)"""
    out = {}
    for pid, m in cdef["meshes"].items():
        D = np.zeros((m["vertex_count"], 2))
        V = V_by_part[pid]
        for ji, vi, wc in m["entries"]:
            j = cdef["joints"][ji]
            if not j.get("enabled", True) or (enabled is not None and j["joint"] not in enabled):
                continue
            d = float(raw.get(j["child_bone"], 0.0))
            if d == 0.0:
                continue
            o = np.array(j["pivot_character"])
            z = complex(*(V[vi] - o))
            q = np.exp(1j * wc * d) / ((1.0 - wc) + wc * np.exp(1j * d)) - 1.0
            dz = z * q
            D[vi] = (dz.real, dz.imag)
        out[pid] = D
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mesh", default="mesh_definition_v1_2.json")
    ap.add_argument("--weights", default="skin_weights_definition_v2.json")
    ap.add_argument("--config", type=Path, default=HERE / "deformation_profile.json")
    ap.add_argument("--out", default="corrective_shapes_definition_v1.json")
    a = ap.parse_args()
    prof = json.loads(a.config.read_text())["corrective"]
    doc = build(MD / a.mesh, MD / a.weights, MD / "skeleton_definition.json", prof["joints"])
    doc["profile"] = {k: v for k, v in prof.items() if k != "joints"}
    (MD / a.out).write_text(json.dumps(doc, indent=1))
    print(a.out, doc["vertex_counts"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
