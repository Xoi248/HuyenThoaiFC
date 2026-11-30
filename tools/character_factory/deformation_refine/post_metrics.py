#!/usr/bin/env python3
"""Module 06.1 - derived checks: D11 CPU/GPU deformation consistency (A17), multi-character depth sort with v2 (A16), cache metrics (06.1J / A22).
Inputs: d11_godot_vertices_v2.json (run_refine_tests.gd), weighted_v2/overlap_validation.json, benchmark.json, weights logs, render caches."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
MD = ROOT / "assets/characters/base/metadata"
RES = ROOT / "tests/deformation_refine/results"
sys.path.insert(0, str(ROOT / "tools/character_factory/auto_weights"))
from kinematics import Skeleton, skin  # noqa: E402

ACCEPTED_W21_PX = 0.000292        # Module 06 W21 accepted max vertex error
LIMIT_PX = 0.01


def d11(dump_path: Path | None = None, mesh_file: str = "mesh_definition_v1_2.json", weights_file: str = "skin_weights_definition_v2.json",
        out_path: Path | None = None) -> dict:
    dump = json.loads((dump_path or RES / "d11_godot_vertices_v2.json").read_text())
    poses = json.loads((ROOT / "tests/auto_weights/render_jobs.json").read_text())["w21_poses"]
    sk = Skeleton(MD / "skeleton_definition.json")
    md = json.loads((MD / mesh_file).read_text())
    w = json.loads((MD / weights_file).read_text())
    worst, per = 0.0, {}
    for k, raw in poses.items():
        mats = sk.skin_mats(raw)
        e = 0.0
        for pid, m in md["meshes"].items():
            dw = w["meshes"][pid]["dense_weights"]
            bones = list(dw)
            W = np.stack([np.array(dw[b], float) for b in bones], 1)
            X = skin(np.array(m["vertices_character_local"], float), bones, W, mats)
            e = max(e, float(np.abs(X - np.array(dump[k][pid])).max()))
        per[k] = round(e, 6)
        worst = max(worst, e)
    out = {"status": "PASS" if worst <= LIMIT_PX else "FAIL", "poses": len(per), "max_vertex_error_px": round(worst, 6), "limit_px": LIMIT_PX,
           "module06_accepted_W21_px": ACCEPTED_W21_PX, "per_pose": per,
           "method": "Godot (Bone2D globals x rest^-1 x bound Polygon2D v2 weights, float32) vs Python FK + LBS (float64), same 56 poses as Module 06 W21"}
    out["files"] = {"mesh": mesh_file, "weights": weights_file}
    (out_path or RES / "d11_consistency.json").write_text(json.dumps(out, indent=1))
    return out


def overlap() -> dict:
    p = RES / "weighted_v2/overlap_validation.json"
    if not p.exists():
        out = {"status": "NOT_TESTED"}
    else:
        d = json.loads(p.read_text())
        s = d.get("summary", d)
        sorted_v = {k: v for k, v in s.items() if k.endswith("_sorted")}
        ok = all(v["violation_px"] == 0 and v["overlap_px"] > 0 for v in sorted_v.values()) and len(sorted_v) >= 4
        out = {"status": "PASS" if ok else "FAIL", "sorted": sorted_v, "naive_reference": {k: v for k, v in s.items() if k.endswith("_naive")},
               "source": str(p.relative_to(ROOT))}
    (RES / "overlap_v2.json").write_text(json.dumps(out, indent=1))
    return out


def secs(log: Path):
    if not log.exists():
        return None
    m = re.findall(r"done ([0-9.]+) s", log.read_text())
    return float(m[-1]) if m else None


def cache() -> dict:
    b = json.loads((RES / "benchmark.json").read_text()) if (RES / "benchmark.json").exists() else {}
    builds = {x["variant"]: x for x in b.get("builds", [])}
    rc = {}
    for n in ("main", "holdout", "motion"):
        s = RES / f"{n}_audit/summary.json"
        if s.exists():
            rc[n] = json.loads(s.read_text()).get("render_cache")
    for n, f in (("holdout", "holdout_validation.json"), ("motion", "motion_metrics.json")):
        if (RES / f).exists():
            rc[n] = json.loads((RES / f).read_text()).get("render_cache")
    wc = {"method_v1_on_mesh_v1_2": {"cold_s": secs(RES / "weights_p3_method_v1.log"), "warm_s": secs(RES / "weights_v1_2_method_v1.log"),
                                     "note": "same cache key: mesh_definition_v1_2.json is byte-identical to the p3 candidate"},
          "v2": {"cold_s": secs(RES / "weights_v2.log"), "warm_s": secs(RES / "weights_v2_warm.log"),
                 "note": "warm run reuses the cached main solve; inversion refine + metrics still run (not cached on purpose)"}}
    v = builds.get("v12_w2", {})
    improved = bool(v and v.get("warm_build_ms_median", 1e9) < v.get("cold_build_ms", 0)) and all(
        x["warm_s"] is None or x["cold_s"] is None or x["warm_s"] < x["cold_s"] for x in wc.values())
    out = {"improved": improved,
           "offline": {"weight_optimisation_cache": {"dir": "tests/deformation_refine/cache/weight_opt (regenerable, not shipped)",
                                                     "key": "sha256(config without inversion_refine, mesh, skeleton, landmarks, character definition, smoke weights, optimizer source files)",
                                                     "timings": wc},
                       "render_cache": {"key": "sha256(job json, variant cdef/mdef/weights/smoke/corrective sha256, Godot --version, refine_render.gd sha256, masks)",
                                        "runs": rc}},
           "runtime": {"skin_weight_validation_cache": {"key": "weights path + sha256(weights, mesh, skeleton) + bone ids", "builds": builds},
                       "corrective_definition_cache": "path + sha256", "corrective_pose_cache": "polygon rewritten only when a driving joint angle changes (D07)"},
           "godot_version": b.get("godot_version"),
           "summary": {"v2_cold_build_ms": v.get("cold_build_ms"), "v2_warm_build_ms_median": v.get("warm_build_ms_median"),
                       "validation_hits_misses": [v.get("validation_cache_hits"), v.get("validation_cache_misses")], "weights_offline": wc}}
    (RES / "cache_metrics.json").write_text(json.dumps(out, indent=1))
    return out


def texture_integrity() -> dict:
    man = json.loads((ROOT / "tests/deformation_refine/baseline_module06/input_manifest.json").read_text())
    import hashlib
    files = {k: v for k, v in man["files"].items() if k.endswith(".png")}
    changed = [k for k, v in files.items() if not (ROOT / k).exists() or hashlib.sha256((ROOT / k).read_bytes()).hexdigest() != (v["sha256"] if isinstance(v, dict) else v)]
    out = {"textures_checked": len(files), "changed": changed, "all_unchanged": not changed,
           "rule": "06.1 never writes textures; TD-06 proposal only, TD-08 untouched"}
    (RES / "texture_integrity.json").write_text(json.dumps(out, indent=1))
    return out


if __name__ == "__main__":
    for f in (d11, overlap, cache, texture_integrity):
        try:
            r = f()
            print(f.__name__, r.get("status", ""), {k: r[k] for k in list(r)[:3]})
        except FileNotFoundError as e:
            print(f.__name__, "missing input", e)
