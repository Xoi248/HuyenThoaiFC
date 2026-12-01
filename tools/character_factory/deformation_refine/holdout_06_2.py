#!/usr/bin/env python3
"""Module 06.2 holdout validation - 3 versions (Module 06 / 06.1 / 06.2 final candidate).
Sets:
  holdout_v3      NEW 120 production poses, seed 20261230 (never used for tuning / selection in 06.2)
  near_limit_v3   NEW 40 poses at 85-100 % of the soft limit (seed 20261231)
  stress_v3       NEW 40 poses beyond the soft limit, inside stress (seed 20261232) - reported separately, never production
  holdout_m06 / holdout_v2   old Module 06 / 06.1 holdouts (regression)
Godot: every pose rendered at each joint it moves, measured with deformation_audit.py (same metric as Module 06).
CPU : LBS of the exact per-vertex weights in each version's skin definition -> inverted / degenerate triangles, min area ratio,
      max edge stretch (independent of the weight generator's own validator).
  python3 holdout_06_2.py [--no-cache]"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "tools/character_factory/auto_weights"))
from compare_variants import render  # noqa: E402
from jobs_06_1 import MD, measure_jobs, pose_jobs, write  # noqa: E402
from kinematics import Skeleton, skin  # noqa: E402
from pose_library import Poses  # noqa: E402

RES = ROOT / "tests/deformation_refine/results_06_2"
OLD = ROOT / "tests/deformation_refine/results/pose_sets_v2.json"
EXTRA = ROOT / "tests/deformation_refine/jobs/extra_06_2.json"
JOINTS_H = ["elbow_near", "elbow_far", "knee_near", "knee_far", "neck", "head", "shoulder_near", "shoulder_far", "hip_near", "hip_far", "waist"]
SEEDS = {"holdout_v3": 20261230, "near_limit_v3": 20261231, "stress_v3": 20261232}
# project definition (weight_config_v2 quality_thresholds.production.degenerate_area_ratio, weight_validator.py)
DEG_THR = json.loads((ROOT / "tools/character_factory/auto_weights/weight_config_v2.json").read_text())["quality_thresholds"]["production"]["degenerate_area_ratio"]
VERSIONS = {"m06": ("mesh_definition_v1_1.json", "skin_weights_definition_v1.json"),
            "v12_w2": ("mesh_definition_v1_2.json", "skin_weights_definition_v2.json"),
            "v13": ("mesh_definition_v1_3.json", "skin_weights_definition_v3.json")}


def pose_sets(sk) -> dict:
    P = Poses(sk)
    old = json.loads(OLD.read_text())
    h3 = P.holdout(SEEDS["holdout_v3"], 120, 3, 10)
    for h in h3:
        h["name"] = h["name"].replace("holdout_", "holdout3_")
    nl = P.near_limit(SEEDS["near_limit_v3"], 40)
    st = P.stress_group(SEEDS["stress_v3"], 40)
    used = set(old["holdout"]) | set(old["holdout_v2"]) | set(old["near_limit"]) | set(old["stress_group"])
    sets = {"holdout_v3": {h["name"]: h for h in h3}, "near_limit_v3": {f"nl3_{i:03d}": h for i, h in enumerate(nl)},
            "stress_v3": {f"st3_{i:03d}": h for i, h in enumerate(st)},
            "holdout_m06": old["holdout"], "holdout_v2": old["holdout_v2"]}
    # new poses must be genuinely new (no identical raw dicts in older sets)
    old_raw = {json.dumps({k: round(v, 6) for k, v in sorted(p["raw"].items())}) for s in ("holdout", "holdout_v2", "near_limit", "stress_group") for p in old[s].values()}
    for s in ("holdout_v3", "near_limit_v3", "stress_v3"):
        for p in sets[s].values():
            assert json.dumps({k: round(float(v), 6) for k, v in sorted(p["raw"].items())}) not in old_raw
    assert not (set(sets["holdout_v3"]) & used)
    return {k: {n: {"class": p.get("class") or P.classify(p["raw"]), "raw": {b: float(r) for b, r in p["raw"].items()}} for n, p in v.items()} for k, v in sets.items()}


def load_version(mesh_file: str, w_file: str) -> dict:
    md = json.loads((MD / mesh_file).read_text())
    wd = json.loads((MD / w_file).read_text())
    out = {}
    for pid, m in md["meshes"].items():
        if m.get("renderer_type") != "Polygon2D" or pid not in wd["meshes"]:
            continue
        w = wd["meshes"][pid]
        bones = sorted({b for pv in w["per_vertex"] for b, _ in pv})
        W = np.zeros((len(w["per_vertex"]), len(bones)))
        for i, pv in enumerate(w["per_vertex"]):
            for b, x in pv:
                W[i, bones.index(b)] = x
        V = np.array(m["vertices_character_local"], float)
        T = np.array(m["triangle_indices"], int).reshape(-1, 3)
        assert len(V) == len(W), (mesh_file, pid)
        out[pid] = (V, T, bones, W)
    return out


def tri_metrics(V0, V1, T) -> dict:
    def area(V):
        a, b, c = V[T[:, 0]], V[T[:, 1]], V[T[:, 2]]
        return 0.5 * ((b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0]))
    A0, A1 = area(V0), area(V1)
    ratio = A1 / np.where(np.abs(A0) < 1e-9, 1e-9, A0)
    E = np.r_[T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]
    l0 = np.linalg.norm(V0[E[:, 0]] - V0[E[:, 1]], axis=1)
    l1 = np.linalg.norm(V1[E[:, 0]] - V1[E[:, 1]], axis=1)
    st = l1 / np.maximum(l0, 1e-9)
    return {"inverted": int((ratio <= 0).sum()), "degenerate": int(((ratio > 0) & (ratio < DEG_THR)).sum()),
            "min_area_ratio": float(ratio.min()), "max_edge_stretch": float(st.max()), "min_edge_stretch": float(st.min())}


def cpu_eval(sk, ver: dict, poses: dict) -> dict:
    out = {}
    for pn, p in poses.items():
        mats = sk.skin_mats(p["raw"])
        tot = {"inverted": 0, "degenerate": 0, "min_area_ratio": 9.0, "max_edge_stretch": 0.0, "parts_inverted": {}}
        for pid, (V, T, bones, W) in ver.items():
            m = tri_metrics(V, skin(V, bones, W, mats), T)
            tot["inverted"] += m["inverted"]
            tot["degenerate"] += m["degenerate"]
            tot["min_area_ratio"] = min(tot["min_area_ratio"], m["min_area_ratio"])
            tot["max_edge_stretch"] = max(tot["max_edge_stretch"], m["max_edge_stretch"])
            if m["inverted"]:
                tot["parts_inverted"][pid] = m["inverted"]
        out[pn] = {"class": p["class"], **tot}
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-cache", action="store_true")
    ap.add_argument("--cpu-only", action="store_true")
    a = ap.parse_args()
    sk = Skeleton(MD / "skeleton_definition.json")
    sets = pose_sets(sk)
    RES.mkdir(parents=True, exist_ok=True)
    (RES / "pose_sets_06_2_holdout.json").write_text(json.dumps({"seeds": SEEDS, **sets}))
    variants = list(VERSIONS)
    out = {"generated_by": "holdout_06_2.py", "variants": variants, "versions": {k: {"mesh": m, "weights": w} for k, (m, w) in VERSIONS.items()},
           "seeds": {**SEEDS, "holdout_m06": "Module 06 seed 20261130 (regression)", "holdout_v2": "Module 06.1 seed 20261201 (regression)"},
           "new_sets_never_used_for_tuning": ["holdout_v3", "near_limit_v3", "stress_v3"],
           "sets": {k: {"pose_count": len(v), "classes": {c: sum(1 for p in v.values() if p["class"] == c) for c in {p["class"] for p in v.values()}}} for k, v in sets.items()},
           "cpu_metrics": {}, "image_metrics": {}, "worst8": {}}
    vers = {k: load_version(*f) for k, f in VERSIONS.items()}
    for tag, poses in sets.items():
        for v in variants:
            r = cpu_eval(sk, vers[v], poses)
            prod = [m for m in r.values() if m["class"] == "PRODUCTION"]
            out["cpu_metrics"].setdefault(tag, {})[v] = {
                "poses": len(r), "production_poses": len(prod),
                "inverted_total": sum(m["inverted"] for m in r.values()),
                "production_inverted_total": sum(m["inverted"] for m in prod),
                "poses_with_inversion": sum(1 for m in r.values() if m["inverted"]),
                "degenerate_total": sum(m["degenerate"] for m in r.values()),
                "production_degenerate_total": sum(m["degenerate"] for m in prod),
                "production_min_area_ratio": round(min([m["min_area_ratio"] for m in prod] or [1.0]), 4),
                "min_area_ratio": round(min(m["min_area_ratio"] for m in r.values()), 4),
                "max_edge_stretch": round(max(m["max_edge_stretch"] for m in r.values()), 4),
                "inverted_by_part": {pid: sum(m["parts_inverted"].get(pid, 0) for m in r.values()) for pid in vers[v]},
                "worst8_inverted": sorted(([k, m["inverted"]] for k, m in r.items() if m["inverted"]), key=lambda x: -x[1])[:8]}
    if not a.cpu_only:
        extra = json.loads(EXTRA.read_text())
        ex = {k: extra[k] for k in ("v13",)}
        jobs = [j for j in measure_jobs(sk, variants, JOINTS_H, with_combos=False, tint=False) if j["angle"] == 0]
        for tag, poses in sets.items():
            jobs += pose_jobs(sk, variants, poses, tag, JOINTS_H)
        jp = ROOT / "tests/deformation_refine/jobs/holdout_06_2_jobs.json"
        write(jp, [v for v in variants if v not in ex], jobs, extra_variants=ex)
        rdir, adir = RES / "holdout_render", RES / "holdout_audit"
        secs, cache = render(jp, rdir, RES / "godot_holdout_render.log", use_cache=not a.no_cache)
        subprocess.run([sys.executable, str(HERE / "deformation_audit.py"), "--jobs", str(jp), "--render", str(rdir), "--out", str(adir)], check=True)
        audit = json.loads((adir / "audit.json").read_text())["jobs"]
        out["render_seconds"], out["render_cache"] = round(secs, 1), cache
        for tag in sets:
            for v in variants:
                rows = [(k, m) for k, m in audit.items() if m["variant"] == v and str(m.get("combo", "")).startswith(tag + ":")]
                vis = [max(0, m.get("visible_deformation_gap_px", 0)) for _, m in rows]
                big = [max(0, m.get("largest_visible_gap_px", m.get("largest_gap_component_px", 0)) or 0) for _, m in rows]
                out["image_metrics"].setdefault(tag, {})[v] = {
                    "measurements": len(rows), "visible_deformation_gap_sum_px": int(sum(vis)), "visible_deformation_gap_max_px": int(max(vis or [0])),
                    "largest_component_max_px": int(max(big or [0])),
                    "measurements_gt12px": sum(1 for x in vis if x > 12), "measurements_gt30px": sum(1 for x in vis if x > 30)}
                out["worst8"].setdefault(tag, {})[v] = [[k, int(max(0, m.get("visible_deformation_gap_px", 0)))]
                                                         for k, m in sorted(rows, key=lambda r: -r[1].get("visible_deformation_gap_px", 0))[:8]]
    (RES / "holdout_validation.json").write_text(json.dumps(out, indent=1))
    for tag in sets:
        print(tag, {v: (out["cpu_metrics"][tag][v]["production_inverted_total"], out["cpu_metrics"][tag][v]["inverted_total"],
                        out["image_metrics"].get(tag, {}).get(v, {}).get("visible_deformation_gap_sum_px")) for v in variants})
    return 0


if __name__ == "__main__":
    sys.exit(main())
