#!/usr/bin/env python3
"""Module 06.1 - render (Godot, real) + audit + per-joint summary for a list of variants.
  python3 compare_variants.py --variants m06,v12_w1,v12_w2 --name main [--extra extra_variants.json] [--joints elbow_far,knee_far] [--no-tint]
Writes tests/deformation_refine/results/<name>_audit/{audit.json,joint_metrics.json,summary.json}; renders in <name>_render/ (skip_existing cache)."""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "tools/character_factory/auto_weights"))
from jobs_06_1 import MD, measure_jobs, variant_defs, write  # noqa: E402
from kinematics import Skeleton  # noqa: E402

RES = ROOT / "tests/deformation_refine/results"
import os
GODOT = os.environ.get("GODOT_BIN", "/opt/godot/Godot_v4.7.2-stable_linux.x86_64")
FOCUS_TARGET = ("elbow_far", "knee_far", "neck")


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def apply_render_cache(jobs_path: Path, out_dir: Path, godot: str, use_cache: bool) -> dict:
    """Module 06.1J offline render cache: a PNG is reused only when its key matches
    key = sha256(job json + sha256 of the variant's cdef/mdef/weights/smoke + Godot binary version + refine_render.gd sha)"""
    doc = json.loads(jobs_path.read_text())
    gv = subprocess.run([godot, "--version"], capture_output=True, text=True).stdout.strip()
    rr = _sha(ROOT / "tests/deformation_refine/refine_render.gd")
    vh = {v: {k: (_sha(ROOT / d[k].replace("res://", "")) if d.get(k) else "") for k in ("cdef", "mdef", "weights", "smoke", "corrective")}
          for v, d in doc["variants"].items()}
    kf = out_dir / "_render_cache_keys.json"
    old = json.loads(kf.read_text()) if kf.exists() and use_cache else {}
    new, skip, hits = {}, [], 0
    for j in doc["jobs"]:
        key = hashlib.sha256(json.dumps({"job": j, "variant": vh.get(j.get("variant"), {}), "godot": gv, "renderer": rr, "masks": doc.get("masks")},
                                        sort_keys=True).encode()).hexdigest()
        new[j["name"]] = key
        files = [f"{j['name']}__{ps}.png" for ps in j.get("passes", ["tex"])]
        if use_cache and old.get(j["name"]) == key and all((out_dir / f).exists() for f in files):
            skip += files
            hits += 1
    doc["skip_existing"] = skip
    jobs_path.write_text(json.dumps(doc))
    out_dir.mkdir(parents=True, exist_ok=True)
    kf.write_text(json.dumps(new))
    return {"jobs": len(doc["jobs"]), "cache_hits": hits, "cache_misses": len(doc["jobs"]) - hits, "godot_version": gv, "use_cache": use_cache}


def render(jobs_path: Path, out_dir: Path, log: Path, godot=GODOT, use_cache=True) -> tuple:
    cache = apply_render_cache(jobs_path, out_dir, godot, use_cache)
    t0 = time.time()
    args = (["xvfb-run", "-a", "-s", "-screen 0 1920x1400x24"] if (os.name != "nt" and not os.environ.get("DISPLAY") and __import__("shutil").which("xvfb-run")) else []) + [godot, "--audio-driver", "Dummy", "--path", str(ROOT), "--rendering-driver", "opengl3",
            "-s", "res://tests/deformation_refine/refine_render.gd", "--", f"--jobs=res://{jobs_path.relative_to(ROOT)}", f"--out=res://{out_dir.relative_to(ROOT)}/"]
    r = subprocess.run(args, capture_output=True, text=True, timeout=5400)
    log.write_text(r.stdout + r.stderr)
    if r.returncode != 0:
        raise SystemExit(f"godot render failed rc={r.returncode}: {r.stderr[-1500:]}")
    return time.time() - t0, cache


def summarise(audit: dict, variants: list) -> dict:
    out = {}
    for v in variants:
        per = collections.defaultdict(lambda: {"visible_deformation_gap_px": 0, "m06_excess_px": 0, "m06_largest_excess_max_px": 0, "inner_pad_gap_px": 0,
                                               "part_gap_px": 0, "production_inverted": 0, "stress_inverted": 0, "outline_breaks_max": 0, "jobs": 0})
        for k, m in audit.items():
            if m["variant"] != v:
                continue
            j = m["joint"] if m["group"] == "sweep" else "combo:" + str(m.get("combo"))
            r = per[j]
            r["jobs"] += 1
            if m["class"] == "STRESS":
                r["stress_inverted"] += m["cpu"]["inverted"]
                continue
            r["production_inverted"] += m["cpu"]["inverted"]
            r["visible_deformation_gap_px"] += max(0, m.get("visible_deformation_gap_px", 0))
            r["m06_excess_px"] += max(0, m.get("m06_excess_px", 0))
            r["m06_largest_excess_max_px"] = max(r["m06_largest_excess_max_px"], m.get("m06_largest_excess_px", 0))
            r["inner_pad_gap_px"] += m.get("inner_pad_gap_px", 0)
            r["part_gap_px"] += m.get("part_gap_px", 0)
            r["outline_breaks_max"] = max(r["outline_breaks_max"], m.get("outline_breaks_vs_rest", 0))
        out[v] = dict(per)
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--variants", required=True)
    ap.add_argument("--name", required=True)
    ap.add_argument("--extra", type=Path, default=None, help="json {variant: def} for variants not in jobs_06_1.variant_defs")
    ap.add_argument("--joints", default=None)
    ap.add_argument("--no-tint", action="store_true")
    ap.add_argument("--no-cache", action="store_true", help="re-render even if the PNG exists")
    ap.add_argument("--godot", default=GODOT)
    a = ap.parse_args()
    names = a.variants.split(",")
    extra = json.loads(a.extra.read_text()) if a.extra else {}
    known = [n for n in names if n not in extra]
    sk = Skeleton(MD / "skeleton_definition.json")
    jobs = measure_jobs(sk, names, a.joints.split(",") if a.joints else None, with_combos=a.joints is None, tint=not a.no_tint)
    jp = ROOT / f"tests/deformation_refine/jobs/{a.name}_jobs.json"
    write(jp, known, jobs, extra_variants=extra)
    rdir, adir = RES / f"{a.name}_render", RES / f"{a.name}_audit"
    secs, cache = render(jp, rdir, RES / f"godot_{a.name}_render.log", a.godot, not a.no_cache)
    subprocess.run([sys.executable, str(HERE / "deformation_audit.py"), "--jobs", str(jp), "--render", str(rdir), "--out", str(adir)], check=True)
    audit = json.loads((adir / "audit.json").read_text())["jobs"]
    summ = summarise(audit, names)
    doc = {"variants": names, "render_seconds": round(secs, 1), "render_cache": cache, "jobs": len(jobs), "per_joint": summ}
    (adir / "summary.json").write_text(json.dumps(doc, indent=1))
    print(f"render {secs:.0f}s jobs {len(jobs)} cache {cache['cache_hits']}/{cache['jobs']} hits")
    joints = sorted({j for v in summ for j in summ[v] if not j.startswith("combo:")})
    for j in joints:
        print(f"{j:14}", "  ".join(f"{v}: vis {summ[v].get(j, {}).get('visible_deformation_gap_px', 0):4} ex {summ[v].get(j, {}).get('m06_excess_px', 0):4} "
                                     f"lg {summ[v].get(j, {}).get('m06_largest_excess_max_px', 0):3} inv {summ[v].get(j, {}).get('production_inverted', 0)}/{summ[v].get(j, {}).get('stress_inverted', 0)}"
                                     for v in names))
    return 0


if __name__ == "__main__":
    sys.exit(main())
