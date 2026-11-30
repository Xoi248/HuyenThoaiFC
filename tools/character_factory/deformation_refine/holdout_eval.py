#!/usr/bin/env python3
"""Module 06.1 holdout validation (old Module 06 holdout kept + NEW holdout_v2 120 production poses + 40 near-limit + 40 stress group).
* Godot: every pose rendered at each joint it moves (m06 vs final 06.1 variant), measured with deformation_audit.py
* CPU: inversions / degenerate / min area / edge stretch / joint width from weight_validator (weights_python_validation*.json)
* worst 8 per metric group -> holdout_validation.json (+ the jobs list for the worst-case image)
  python3 holdout_eval.py --final v12_w2 [--extra jobs/extra.json]"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "tools/character_factory/auto_weights"))
from compare_variants import RES, render  # noqa: E402
from jobs_06_1 import MD, measure_jobs, pose_jobs, write  # noqa: E402
from kinematics import Skeleton  # noqa: E402

JOINTS_H = ["elbow_near", "elbow_far", "knee_near", "knee_far", "neck", "head", "shoulder_near", "shoulder_far", "hip_near", "hip_far", "waist"]
SETS = {"holdout_m06": "holdout", "holdout_v2": "holdout_v2", "near_limit": "near_limit", "stress_group": "stress_group", "production": "production"}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--final", default="v12_w2")
    ap.add_argument("--extra", type=Path, default=None)
    ap.add_argument("--pose-sets", type=Path, default=RES / "pose_sets_v2.json")
    ap.add_argument("--pyval", default="weights_python_validation_v2.json")
    ap.add_argument("--no-cache", action="store_true")
    a = ap.parse_args()
    sk = Skeleton(MD / "skeleton_definition.json")
    ps = json.loads(a.pose_sets.read_text())
    variants = ["m06", a.final]
    extra = json.loads(a.extra.read_text()) if a.extra else {}
    jobs = measure_jobs(sk, variants, JOINTS_H, with_combos=False, tint=False)
    jobs = [j for j in jobs if j["angle"] == 0]                 # rest references only
    for tag, key in SETS.items():
        jobs += pose_jobs(sk, variants, ps[key], tag, JOINTS_H)
    jp = ROOT / "tests/deformation_refine/jobs/holdout_jobs.json"
    write(jp, [v for v in variants if v not in extra], jobs, extra_variants=extra)
    rdir, adir = RES / "holdout_render", RES / "holdout_audit"
    secs, cache = render(jp, rdir, RES / "godot_holdout_render.log", use_cache=not a.no_cache)
    import subprocess
    subprocess.run([sys.executable, str(HERE / "deformation_audit.py"), "--jobs", str(jp), "--render", str(rdir), "--out", str(adir)], check=True)
    audit = json.loads((adir / "audit.json").read_text())["jobs"]
    pyval = {"m06": json.loads((MD / "weights_python_validation.json").read_text()), a.final: json.loads((MD / a.pyval).read_text())}
    out = {"generated_by": "holdout_eval.py", "render_seconds": round(secs, 1), "render_cache": cache, "variants": variants,
           "sets": {k: {"pose_count": len(ps[v]), "source": f"pose_sets_v2.json[{v}]"} for k, v in SETS.items()},
           "seeds": {"holdout_m06": "Module 06 holdout seed (unchanged)", "holdout_v2": json.loads((ROOT / "tools/character_factory/auto_weights/weight_config_v2.json").read_text())["holdout_v2"]},
           "image_metrics": {}, "cpu_metrics": {}, "worst8": {}}
    for tag in SETS:
        for v in variants:
            rows = [(k, m) for k, m in audit.items() if m["variant"] == v and str(m.get("combo", "")).startswith(tag + ":")]
            vis = [max(0, m.get("visible_deformation_gap_px", 0)) for _, m in rows]
            out["image_metrics"].setdefault(tag, {})[v] = {
                "measurements": len(rows), "visible_deformation_gap_sum_px": int(sum(vis)), "visible_deformation_gap_max_px": int(max(vis or [0])),
                "m06_excess_sum_px": int(sum(max(0, m.get("m06_excess_px", 0)) for _, m in rows)),
                "m06_largest_excess_max_px": int(max([m.get("m06_largest_excess_px", 0) for _, m in rows] or [0])),
                "inverted_triangles": int(sum(m["cpu"]["inverted"] for _, m in rows)), "poses_with_inversion": len({m["combo"] for _, m in rows if m["cpu"]["inverted"]}),
                "outline_breaks_max": int(max([m.get("outline_breaks_vs_rest", 0) for _, m in rows] or [0]))}
            cpu_key = {"holdout_m06": "holdout", "holdout_v2": "holdout_v2", "near_limit": "near_limit", "stress_group": "stress_group", "production": "production"}[tag]
            met = pyval[v]["metrics"]["module06_optimized"].get(cpu_key)
            if met:
                tot = [r["total"] for r in met.values()]
                out["cpu_metrics"].setdefault(tag, {})[v] = {"poses": len(tot), "inverted": int(sum(t["inverted"] for t in tot)), "degenerate": int(sum(t["degenerate"] for t in tot)),
                                                             "min_area_ratio": round(min(t["min_area_ratio"] for t in tot), 4),
                                                             "edge_stretch_max": round(max(t["edge_stretch_max"] for t in tot), 3)}
            else:
                out["cpu_metrics"].setdefault(tag, {})[v] = "not evaluated by this weight set (Module 06 had no such pose set)"
        # worst 8 of the final variant per metric group
        fin = [(k, m) for k, m in audit.items() if m["variant"] == a.final and str(m.get("combo", "")).startswith(tag + ":")]
        groups = {"visible_deformation_gap_px": lambda m: m.get("visible_deformation_gap_px", 0), "m06_largest_excess_px": lambda m: m.get("m06_largest_excess_px", 0),
                  "min_area_ratio": lambda m: -m["cpu"]["min_area_ratio"], "edge_stretch_max": lambda m: m["cpu"]["edge_stretch_max"],
                  "outline_breaks_vs_rest": lambda m: m.get("outline_breaks_vs_rest", 0)}
        for g, f in groups.items():
            w8 = sorted(fin, key=lambda km: f(km[1]), reverse=True)[:8]
            ref = {km[0].rsplit("__", 1)[0]: km[1] for km in audit.items() if km[1]["variant"] == "m06"}
            out["worst8"].setdefault(tag, {})[g] = [{"job": k, "pose": m["combo"].split(":", 1)[1], "joint": m["joint"],
                                                     "final": (m["cpu"]["min_area_ratio"] if g == "min_area_ratio" else m["cpu"]["edge_stretch_max"] if g == "edge_stretch_max" else m.get(g)),
                                                     "m06": (ref.get(k.rsplit("__", 1)[0], {}).get("cpu", {}).get(g) if g in ("min_area_ratio", "edge_stretch_max") else ref.get(k.rsplit("__", 1)[0], {}).get(g))}
                                                    for k, m in w8]
    (RES / "holdout_validation.json").write_text(json.dumps(out, indent=1))
    for tag in SETS:
        print(tag, {v: (out["image_metrics"][tag][v]["visible_deformation_gap_sum_px"], out["image_metrics"][tag][v]["inverted_triangles"]) for v in variants})
    return 0


if __name__ == "__main__":
    sys.exit(main())
