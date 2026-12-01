#!/usr/bin/env python3
"""Module 06.2M - stress-range inversion analysis (production limits and stress limits unchanged).
For every pose of the stress group (holdout_v2 seed + 2, 40 poses, identical for every version) and every version:
inverted triangles per mesh (CPU FK + LBS with the exact weights Godot uses), their vertices, the bones influencing them, and the
driving joint = bone of the triangle's dominant influences whose angle is farthest beyond its production (soft) range.
Writes tests/deformation_refine/results_06_2/stress_analysis.json
  python3 stress_analysis.py --variants m06,v12_w2,v13_final [--extra jobs.json]"""
from __future__ import annotations

import argparse
import collections
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "tools/character_factory/auto_weights"))
from jobs_06_1 import variant_defs  # noqa: E402
from kinematics import Skeleton  # noqa: E402

MD = ROOT / "assets/characters/base/metadata"
RES2 = ROOT / "tests/deformation_refine/results_06_2"


def load(vdef):
    md = json.loads((ROOT / vdef["mdef"].replace("res://", "")).read_text())["meshes"]
    wd = json.loads((ROOT / vdef["weights"].replace("res://", "")).read_text())["meshes"]
    out = {}
    for pid, m in md.items():
        w = wd[pid]["dense_weights"]
        bones = list(w)
        out[pid] = {"V": np.array(m["vertices_character_local"], float), "T": np.array(m["triangle_indices"]).reshape(-1, 3),
                    "W": np.stack([np.array(w[b], float) for b in bones], 1), "bones": bones}
    return out


def area(X, T):
    a, b, c = X[T[:, 0]], X[T[:, 1]], X[T[:, 2]]
    return 0.5 * ((b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0]))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--variants", required=True)
    ap.add_argument("--extra", type=Path)
    ap.add_argument("--pose-sets", type=Path, default=ROOT / "tests/deformation_refine/results/pose_sets_v2.json")
    a = ap.parse_args()
    sk = Skeleton(MD / "skeleton_definition.json")
    names = a.variants.split(",")
    vd = variant_defs([n for n in names if n in ("m06", "v12_w1", "v12_w2")])
    if a.extra:
        vd.update(json.loads(a.extra.read_text()))
    poses = json.loads(a.pose_sets.read_text())["stress_group"]
    prod = json.loads(a.pose_sets.read_text())["production"]
    lim = sk.limits
    out = {"pose_set": f"{a.pose_sets.relative_to(ROOT)}[stress_group]", "poses": len(poses), "versions": {}}
    for v in names:
        M = load(vd[v])
        per_pose, by_joint, by_mesh, total = {}, collections.Counter(), collections.Counter(), 0
        prod_inv = 0
        for pn, p in prod.items():
            mats = sk.skin_mats(p["raw"])
            for pid, m in M.items():
                X = sum(m["W"][:, k, None] * (np.c_[m["V"], np.ones(len(m["V"]))] @ mats[b][:2].T) for k, b in enumerate(m["bones"]))
                prod_inv += int(((area(X, m["T"]) * area(m["V"], m["T"])) <= 0).sum())
        for pn, p in poses.items():
            raw = p["raw"]
            mats = sk.skin_mats(raw)
            over = {}
            for b, r in raw.items():
                sd = lim.get(b, {}).get("soft_deg")
                if sd:
                    deg = np.degrees(r) * sk.sign.get(b, 1)
                    o = max(0.0, deg - max(sd), min(sd) - deg)
                    if o > 0:
                        over[b] = round(float(o), 1)
            rec = {}
            for pid, m in M.items():
                X = sum(m["W"][:, k, None] * (np.c_[m["V"], np.ones(len(m["V"]))] @ mats[b][:2].T) for k, b in enumerate(m["bones"]))
                inv = np.nonzero((area(X, m["T"]) * area(m["V"], m["T"])) <= 0)[0]
                if len(inv):
                    vs = sorted(set(m["T"][inv].ravel().tolist()))
                    wsum = m["W"][vs].sum(0)
                    dom = [m["bones"][k] for k in np.argsort(-wsum)[:3]]
                    drv = max(dom, key=lambda b: over.get(b, 0.0)) if any(over.get(b, 0) for b in dom) else dom[0]
                    rec[pid] = {"inverted_triangles": inv.tolist(), "vertices": vs, "dominant_bones": dom, "driving_joint": drv,
                                "beyond_production_deg": over.get(drv, 0.0)}
                    by_joint[drv] += len(inv)
                    by_mesh[pid] += len(inv)
                    total += len(inv)
            if rec:
                per_pose[pn] = {"beyond_production_deg": over, "meshes": rec}
        out["versions"][v] = {"stress_inverted_total": total, "poses_with_inversion": len(per_pose), "by_driving_joint": dict(by_joint.most_common()),
                              "by_mesh": dict(by_mesh.most_common()), "production_inverted_total": prod_inv, "per_pose": per_pose}
        print(v, "stress inverted", total, "poses", len(per_pose), dict(by_joint.most_common(6)), "production", prod_inv)
    RES2.mkdir(parents=True, exist_ok=True)
    (RES2 / "stress_analysis.json").write_text(json.dumps(out, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
