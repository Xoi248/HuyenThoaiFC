#!/usr/bin/env python3
"""Module 06.1L - 13 test motions rendered in Godot (Module 06 vs 06.1 side by side), every intermediate frame measured.
Motions (anatomical degrees -> raw radians via joint_limits signs; production limits respected, stress parts labelled):
  joint:    elbow_near, elbow_far (0->120->0, >90 = STRESS), knee_near, knee_far (0->120->0, >100 = STRESS),
            neck (neck -10..+10 with head), shoulder (upper_arm -45..+45, |a|>30 = STRESS), hip (thigh -30..+30)
  gameplay: idle, run, sprint, pass, shoot, celebration
  python3 motions_06_1.py --final v12_w2 [--frames 24]"""
from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "tools/character_factory/auto_weights"))
from compare_variants import RES, render  # noqa: E402
from jobs_06_1 import JOINTS, MD, joint_char, measure_jobs, widths, write  # noqa: E402
from kinematics import Skeleton  # noqa: E402
from pose_library import PRODUCTION_POSES  # noqa: E402

JOINT_MOTIONS = {
    "elbow_near": ("forearm_near", 120, ["elbow_near"]), "elbow_far": ("forearm_far", 120, ["elbow_far"]),
    "knee_near": ("shin_near", 120, ["knee_near"]), "knee_far": ("shin_far", 120, ["knee_far"]),
}
GAMEPLAY_FOCUS = ["elbow_near", "elbow_far", "knee_near", "knee_far", "neck", "shoulder_near", "shoulder_far", "hip_near", "hip_far"]


def lerp_pose(a: dict, b: dict, t: float) -> dict:
    ks = set(a) | set(b)
    return {k: a.get(k, 0.0) * (1 - t) + b.get(k, 0.0) * t for k in ks}


def keyed(keys: list, t: float) -> dict:
    for (t0, p0), (t1, p1) in zip(keys, keys[1:]):
        if t0 <= t <= t1:
            u = (t - t0) / (t1 - t0)
            u = u * u * (3 - 2 * u)
            return lerp_pose(p0, p1, u)
    return dict(keys[-1][1])


def motions(n: int) -> dict:
    T = [i / n for i in range(n)]
    tri = lambda t: 1 - abs(1 - 2 * t)                     # 0 -> 1 -> 0
    out = {}
    for name, (bone, amax, _) in JOINT_MOTIONS.items():
        out[name] = [{bone: amax * tri(t)} for t in T]
    out["neck"] = [{"neck": -10 * math.sin(2 * math.pi * t), "head": -8 * math.sin(2 * math.pi * t)} for t in T]
    out["shoulder"] = [{"upper_arm_near": 45 * math.sin(2 * math.pi * t), "upper_arm_far": -45 * math.sin(2 * math.pi * t)} for t in T]
    out["hip"] = [{"thigh_near": 30 * math.sin(2 * math.pi * t), "thigh_far": -30 * math.sin(2 * math.pi * t)} for t in T]
    out["idle"] = [{"spine": 2 * math.sin(2 * math.pi * t), "chest": 1.5 * math.sin(2 * math.pi * t + 0.5), "neck": -2 * math.sin(2 * math.pi * t),
                    "upper_arm_near": 4 + 2 * math.sin(2 * math.pi * t), "upper_arm_far": -4 - 2 * math.sin(2 * math.pi * t),
                    "forearm_near": 12, "forearm_far": 12} for t in T]

    def run(t, amp_t, amp_s, amp_a, lean):
        s, k = math.sin(2 * math.pi * t), 0.5 - 0.5 * math.cos(2 * math.pi * t)
        return {"thigh_near": amp_t * s, "shin_near": 15 + amp_s * k, "thigh_far": -amp_t * s, "shin_far": 15 + amp_s * (1 - k),
                "upper_arm_near": -amp_a * s, "upper_arm_far": amp_a * s, "forearm_near": 75, "forearm_far": 75, "spine": lean,
                "foot_near": -10 * s, "foot_far": 10 * s}
    out["run"] = [run(t, 25, 70, 25, 6) for t in T]
    out["sprint"] = [run(t, 30, 85, 30, 12) for t in T]
    out["pass"] = [keyed([(0, {}), (0.45, PRODUCTION_POSES["passing_pose"]), (0.6, PRODUCTION_POSES["passing_pose"]), (1, {})], t) for t in T]
    out["shoot"] = [keyed([(0.0, {}), (0.3, PRODUCTION_POSES["shooting_backswing"]), (0.55, PRODUCTION_POSES["shooting_contact"]),
                           (0.8, PRODUCTION_POSES["shooting_follow_through"]), (1.0, {})], t) for t in T]
    out["celebration"] = [keyed([(0, {}), (0.4, PRODUCTION_POSES["celebration_pose"]), (0.7, PRODUCTION_POSES["celebration_pose"]), (1, {})], t) for t in T]
    return out


FOCUS = {"elbow_near": ["elbow_near"], "elbow_far": ["elbow_far"], "knee_near": ["knee_near"], "knee_far": ["knee_far"], "neck": ["neck", "head"],
         "shoulder": ["shoulder_near", "shoulder_far"], "hip": ["hip_near", "hip_far"]}
VIEW = {"elbow_near": "elbow_near", "elbow_far": "elbow_far", "knee_near": "knee_near", "knee_far": "knee_far", "neck": "neck", "shoulder": "shoulder_near", "hip": "hip_near"}


def build_jobs(sk, variants: list, n: int) -> tuple:
    W = widths()
    M = motions(n)
    jobs = [j for j in measure_jobs(sk, variants, None, with_combos=False, tint=False) if j["angle"] == 0]   # rest refs
    meta = {}
    for mn, frames in M.items():
        raws = [sk.anat(f) for f in frames]
        cls = []
        for fi, raw in enumerate(raws):
            raw = {b: float(r) for b, r in raw.items()}
            c = "PRODUCTION"
            for b, r in raw.items():
                lim = sk.limits.get(b, {})
                sd = lim.get("soft_deg")
                if sd and not (min(sd) - 1e-6 <= math.degrees(r) <= max(sd) + 1e-6):
                    c = "STRESS"
            cls.append(c)
            focus = FOCUS.get(mn, GAMEPLAY_FOCUS)
            for jn in focus:
                for v in variants:
                    jobs.append({"name": f"mo__{mn}#{fi:03d}__{jn}__{v}", "group": "combo", "combo": f"motion:{mn}#{fi:03d}", "joint": jn, "class": c,
                                 "variant": v, "raw": raw, "parts": JOINTS[jn][1], "size": [JOINTS[jn][2]] * 2, "scale": 1.0,
                                 "center_char": joint_char(sk, raw, jn), "roi_radius": round(0.6 * W[jn], 1), "passes": ["tex", "geo", "full"]})
            for v in variants:
                if mn in VIEW:     # joint motion: whole character around the joint (all parts), fixed camera at the rest joint
                    jn = VIEW[mn]
                    jobs.append({"name": f"gv__{mn}#{fi:03d}__{v}", "group": "gif", "variant": v, "raw": raw, "parts": None, "size": [340, 340], "scale": 1.0,
                                 "center_char": joint_char(sk, {}, jn), "passes": ["tex"]})
                else:
                    jobs.append({"name": f"gv__{mn}#{fi:03d}__{v}", "group": "gif", "variant": v, "raw": raw, "parts": None, "size": [300, 430], "scale": 0.33,
                                 "center_char": [0.0, -470.0], "passes": ["tex"]})
        meta[mn] = {"frames": len(frames), "anat_deg": frames, "class": cls, "focus": FOCUS.get(mn, GAMEPLAY_FOCUS)}
    crowd = [{"name": f"crowd_run__{v}", "variant": v, "frames": [{b: float(r) for b, r in sk.anat(f).items()} for f in M["run"]], "phase_step": 3} for v in variants]
    return jobs, crowd, meta


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--final", default="v12_w2")
    ap.add_argument("--variants", default=None, help="Module 06.2: explicit comma list, e.g. m06,v12_w2,v13_final")
    ap.add_argument("--out-dir", type=Path, default=None, help="Module 06.2: results folder (default 06.1 results)")
    ap.add_argument("--extra", type=Path, default=None)
    ap.add_argument("--frames", type=int, default=24)
    ap.add_argument("--no-cache", action="store_true")
    a = ap.parse_args()
    sk = Skeleton(MD / "skeleton_definition.json")
    variants = a.variants.split(",") if a.variants else ["m06", a.final]
    extra = json.loads(a.extra.read_text()) if a.extra else {}
    OUT = a.out_dir or RES
    jobs, crowd, meta = build_jobs(sk, variants, a.frames)
    jp = ROOT / ("tests/deformation_refine/jobs/motion_jobs.json" if a.out_dir is None else "tests/deformation_refine/jobs/motion_jobs_06_2.json")
    write(jp, [v for v in variants if v not in extra], jobs, crowd=crowd, extra_variants=extra)
    rdir, adir = OUT / "motion_render", OUT / "motion_audit"
    secs, cache = render(jp, rdir, OUT / "godot_motion_render.log", use_cache=not a.no_cache)
    subprocess.run([sys.executable, str(HERE / "deformation_audit.py"), "--jobs", str(jp), "--render", str(rdir), "--out", str(adir)], check=True)
    audit = json.loads((adir / "audit.json").read_text())["jobs"]
    res = {"render_seconds": round(secs, 1), "render_cache": cache, "variants": variants, "motions": {}}
    for mn, m in meta.items():
        per = {}
        for v in variants:
            rows = {k: x for k, x in audit.items() if x["variant"] == v and str(x.get("combo", "")).startswith(f"motion:{mn}#")}
            fr = []
            for fi in range(m["frames"]):
                fx = [x for k, x in rows.items() if x["combo"] == f"motion:{mn}#{fi:03d}"]
                fr.append({"frame": fi, "class": m["class"][fi], "visible_deformation_gap_px": int(sum(max(0, x.get("visible_deformation_gap_px", 0)) for x in fx)),
                           "m06_excess_px": int(sum(max(0, x.get("m06_excess_px", 0)) for x in fx)), "inverted": int(sum(x["cpu"]["inverted"] for x in fx)),
                           "outline_breaks_max": int(max([x.get("outline_breaks_vs_rest", 0) for x in fx] or [0]))})
            prod = [f for f in fr if f["class"] == "PRODUCTION"]
            prod24 = [f for f in prod if f["frame"] % 2 == 0] if m["frames"] == 48 else prod
            per[v] = {"frames": fr, "production_frames": len(prod), "stress_frames": len(fr) - len(prod),
                      "production_visible_gap_sum_px_24f_equivalent": sum(f["visible_deformation_gap_px"] for f in prod24),
                      "frames_with_gap_gt5": sum(1 for f in prod if f["visible_deformation_gap_px"] > 5),
                      "worst_frame": max(prod, key=lambda f: f["visible_deformation_gap_px"])["frame"] if prod else None,
                      "production_visible_gap_sum_px": sum(f["visible_deformation_gap_px"] for f in prod),
                      "production_visible_gap_max_px": max([f["visible_deformation_gap_px"] for f in prod] or [0]),
                      "production_inverted": sum(f["inverted"] for f in prod), "stress_inverted": sum(f["inverted"] for f in fr if f["class"] == "STRESS"),
                      "frame_to_frame_jump_max_px": max([abs(fr[i]["visible_deformation_gap_px"] - fr[i - 1]["visible_deformation_gap_px"]) for i in range(1, len(fr))] or [0])}
        res["motions"][mn] = {"anat_deg_frames": m["anat_deg"], "focus_joints": m["focus"], **per}
    res["sampling"] = {"frames": a.frames, "note": "t = i/frames; with 48 frames the even frames are exactly the 06.1 24-frame sampling -> *_24f_equivalent sums compare 1:1 with 06.1"}
    (OUT / "motion_metrics.json").write_text(json.dumps(res, indent=1))
    for mn in meta:
        print(f"{mn:12}", {v: (res['motions'][mn][v]['production_visible_gap_sum_px_24f_equivalent'], res['motions'][mn][v]['production_visible_gap_sum_px'], res['motions'][mn][v]['production_inverted'], res['motions'][mn][v]['stress_inverted']) for v in variants})
    return 0


if __name__ == "__main__":
    sys.exit(main())
