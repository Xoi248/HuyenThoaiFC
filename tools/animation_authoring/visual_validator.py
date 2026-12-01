#!/usr/bin/env python3
"""Module 08E - Full Visual Deformation Validator (image-based part, Godot renders; geometry part = AnimValidator.geometry in Godot).

Levels (assets/animations/registry/animation_quality_profiles.json):
  FAST  : geometry + joint limits + transform validation + basic ground (Godot anim_cli validate / Python validator) - no render
  FULL  : FAST + continuous motion + ground contact + events + THIS image-based validator on sampled frames of one clip
  BATCH : FULL for many clips + worst cases + contact sheets + machine-readable reports

Image metrics reuse the Module 06 / 06.2 gap metric (tools/character_factory/auto_weights/analyze_weighted_renders.py,
deformation_refine/defect_localization.py): opaque mask of the Godot render, morphological closing r = 4 (+ enclosed holes) minus the
opaque mask = crack / joint gap; measured inside a joint ROI and reported as EXCESS over the same ROI of the accepted rest render
(the art has cracks of its own). Differences to 06.2 (documented, not hidden):
  - 06.2 measured renders with only the two joined parts visible; Module 08 measures the FULL production render (what the player sees),
    so occlusion by other parts is included.
  - "hidden reconstruction visibility" / "texture exposure" need the per-part tinted render passes of the 06.2 refine renderer;
    frame_render.gd renders production textures only -> reported NOT_INTEGRATED (never PASS).
Per joint and frame: gap_excess_px, largest_component_px (connected excess component), outline_breaks (dark-outline components vs rest
in the ROI), and per frame the opaque-area ratio vs rest (silhouette distortion).
Classification against the ACCEPTED 06.2 envelope (tests/deformation_refine/results_06_2/deformation_metrics.json, v13 per joint):
  PASS                         excess <= 5 px and largest <= 4 px (indistinguishable from rest)
  ACCEPTED_BASELINE_LIMITATION within the 06.2 accepted per-joint maxima (excess and largest)
  NEEDS_REVIEW                 above the 06.2 envelope (new / worse than the accepted baseline)
  REJECTED                     largest component > max(3 x envelope, 150 px)   (visible hole at gameplay scale)
  silhouette: opaque ratio outside [0.70, 1.12] -> NEEDS_REVIEW (stretch / collapse)
Thresholds are fixed here and never lowered to pass.
  python3 visual_validator.py --clips id1,id2|all [--samples 16] [--out tests/animation/results/visual] [--fixtures]"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import anim_core as A  # noqa: E402
import render08 as R  # noqa: E402

REG = ROOT / "assets/animations/registry/football_animation_registry.json"
BASE = ROOT / "tests/deformation_refine/results_06_2/deformation_metrics.json"
VW, VH, OX, OY, SC = 2600, 1560, 1300, 1380, 1.0
# joint -> (bone whose START is the joint centre, ROI radius source px)
JOINTS = {"neck": ("neck", 70), "shoulder_near": ("upper_arm_near", 60), "shoulder_far": ("upper_arm_far", 60),
          "elbow_near": ("forearm_near", 50), "elbow_far": ("forearm_far", 50), "wrist_near": ("hand_near", 40), "wrist_far": ("hand_far", 40),
          "waist": ("spine", 70), "hip_near": ("thigh_near", 60), "hip_far": ("thigh_far", 60), "knee_near": ("shin_near", 55),
          "knee_far": ("shin_far", 55), "ankle_near": ("foot_near", 45), "ankle_far": ("foot_far", 45)}
PASS_EXCESS, PASS_LARGEST = 5, 4
SIL = (0.70, 1.12)


def disk(r):
    y, x = np.ogrid[-r:r + 1, -r:r + 1]
    return x * x + y * y <= r * r


def envelope() -> dict:
    d = json.loads(BASE.read_text())["per_joint_summary"]["v13"]
    return {j: {"excess": int(v["m06_excess_px"]), "largest": int(v["m06_largest_excess_max_px"]), "outline_breaks": int(v["outline_breaks_max"])}
            for j, v in d.items() if not j.startswith("combo")}


def masks(path: Path):
    im = np.asarray(Image.open(path).convert("RGBA")).astype(np.int16)
    op = im[..., 3] > 0
    gap = (ndimage.binary_closing(op, structure=disk(4)) | ndimage.binary_fill_holes(op)) & ~op
    lum = 0.299 * im[..., 0] + 0.587 * im[..., 1] + 0.114 * im[..., 2]
    outline = op & (lum < 70)
    return op, gap, outline


def big_components(mask, min_px=8):
    """outline strokes: connected dark components of >= min_px (anti-aliasing specks ignored)"""
    lab, n = ndimage.label(mask, structure=np.ones((3, 3)))
    return int((np.bincount(lab.ravel())[1:] >= min_px).sum()) if n else 0


def roi(shape, c, r):
    yy, xx = np.ogrid[0:shape[0], 0:shape[1]]
    return (xx - c[0]) ** 2 + (yy - c[1]) ** 2 <= r * r


def joint_centres(rig, rot, pos, xf):
    jp = rig.joint_positions(rot, pos)
    return {j: R.to_screen(xf, jp[b]["start"]) for j, (b, _) in JOINTS.items()}


def frame_metrics(path, centres, rest, rest_centres):
    op, gap, outline = masks(path)
    out = {}
    for j, (_, r) in JOINTS.items():
        m = roi(op.shape, centres[j], r)
        g = gap & m
        # excess vs rest: compare counts (the joint moved), largest = biggest connected crack component in this frame's ROI minus the
        # rest's biggest (rest cracks are art, not deformation)
        lab, n = ndimage.label(g)
        largest = int(np.bincount(lab.ravel())[1:].max()) if n else 0
        ob = big_components(outline & m)
        out[j] = {"gap_px": int(g.sum()), "excess_px": max(0, int(g.sum()) - rest[j]["gap_px"]),
                  "largest_component_px": max(0, largest - rest[j]["largest_component_px"]),
                  "outline_components": int(ob), "outline_breaks": max(0, int(ob) - rest[j]["outline_components"])}
    out["_opaque_ratio"] = round(float(op.sum()) / rest["_opaque"], 4)
    return out


def classify(j, m, env):
    e = env.get(j, {"excess": 20, "largest": 12, "outline_breaks": 2})
    if m["excess_px"] <= PASS_EXCESS and m["largest_component_px"] <= PASS_LARGEST:
        return "PASS"
    if m["largest_component_px"] > max(3 * e["largest"], 150):
        return "REJECTED"
    if m["excess_px"] <= max(e["excess"], PASS_EXCESS) and m["largest_component_px"] <= max(e["largest"], PASS_LARGEST) \
            and m["outline_breaks"] <= max(e["outline_breaks"], 1):
        return "ACCEPTED_BASELINE_LIMITATION"
    return "NEEDS_REVIEW"


ORDER = ["PASS", "ACCEPTED_BASELINE_LIMITATION", "NEEDS_REVIEW", "REJECTED"]


def sample_times(clip, n):
    d, fps = clip["duration_seconds"], clip["authoring_fps"]
    frames = int(round(d * fps))
    step = max(1, frames // n)
    ts = {round(k / fps, 6) for k in range(0, frames + 1, step)}
    ts |= {round(e["time_seconds"], 6) for e in clip["events"]}
    for p in (clip.get("metadata") or {}).get("phases", []):
        ts.add(round(min(p["from"], d), 6))
    return sorted(t for t in ts if t <= d + 1e-9)


def run(jobs: list, out: Path, samples: int) -> dict:
    """jobs = [{"id", "clip_path"} | {"id", "pose": {...}, "pos": {...}}]"""
    rig = A.Rig()
    env = envelope()
    views = [{"name": "rest", "w": VW, "h": VH, "bg": None, "chars": [{"x": OX, "y": OY, "scale": SC, "pose": {}, "pos": {}}]}]
    plan = []
    for j in jobs:
        if "clip_path" in j:
            c = A.load(ROOT / j["clip_path"])
            for k, t in enumerate(sample_times(c, samples)):
                name = f"{j['id']}__{k:03d}"
                views.append({"name": name, "w": VW, "h": VH, "bg": None, "chars": [{"x": OX, "y": OY, "scale": SC, "clip": R.res(j["clip_path"]), "t0": t}]})
                ev = A.evaluate(c, t)
                plan.append((j["id"], name, t, ev["rotation_delta_degrees"], {k2: tuple(v) for k2, v in ev["position_delta_px"].items()}))
        else:
            name = f"{j['id']}__000"
            views.append({"name": name, "w": VW, "h": VH, "bg": None, "chars": [{"x": OX, "y": OY, "scale": SC, "pose": j["pose"], "pos": j.get("pos", {})}]})
            plan.append((j["id"], name, 0.0, j["pose"], {k2: tuple(v) for k2, v in j.get("pos", {}).items()}))
    meta = R.run(views, out / "frames", out / "frame_render.log")
    xf_rest = meta["views"]["rest"]["chars"][0]["xf"]
    rc = joint_centres(rig, {}, {}, xf_rest)
    op, gap, outline = masks(out / "frames/rest.png")
    rest = {"_opaque": float(op.sum())}
    for j, (_, r) in JOINTS.items():
        m = roi(op.shape, rc[j], r)
        lab, n = ndimage.label(gap & m)
        rest[j] = {"gap_px": int((gap & m).sum()), "largest_component_px": int(np.bincount(lab.ravel())[1:].max()) if n else 0,
                   "outline_components": big_components(outline & m)}
    res = {}
    for cid, name, t, rot, pos in plan:
        xf = meta["views"][name]["chars"][0]["xf"]
        fm = frame_metrics(out / f"frames/{name}.png", joint_centres(rig, rot, pos, xf), rest, rc)
        cls = {j: classify(j, fm[j], env) for j in JOINTS}
        sil = fm["_opaque_ratio"]
        fstat = max(cls.values(), key=ORDER.index)
        if not (SIL[0] <= sil <= SIL[1]) and ORDER.index(fstat) < 2:
            fstat = "NEEDS_REVIEW"
        r = res.setdefault(cid, {"frames": [], "samples": 0})
        r["samples"] += 1
        r["frames"].append({"t": t, "frame_png": name, "status": fstat, "opaque_ratio": sil,
                            "joints": {j: dict(fm[j], status=cls[j]) for j in JOINTS if cls[j] != "PASS"}})
    for cid, r in res.items():
        r["status"] = max((f["status"] for f in r["frames"]), key=ORDER.index)
        worst = max(r["frames"], key=lambda f: (ORDER.index(f["status"]), max([v["largest_component_px"] for v in f["joints"].values()] or [0])))
        r["worst_frame"] = {"t": worst["t"], "frame_png": worst["frame_png"], "status": worst["status"], "joints": worst["joints"]}
        r["max"] = {"excess_px": max([v["excess_px"] for f in r["frames"] for v in f["joints"].values()] or [0]),
                    "largest_component_px": max([v["largest_component_px"] for f in r["frames"] for v in f["joints"].values()] or [0]),
                    "outline_breaks": max([v["outline_breaks"] for f in r["frames"] for v in f["joints"].values()] or [0]),
                    "opaque_ratio_range": [min(f["opaque_ratio"] for f in r["frames"]), max(f["opaque_ratio"] for f in r["frames"])]}
        r["counts"] = {s: sum(f["status"] == s for f in r["frames"]) for s in ORDER}
        r["not_integrated"] = ["hidden_reconstruction_visibility", "texture_exposure"]
    return {"method": __doc__.split("\n\n")[0], "envelope_06_2": env, "thresholds": {"pass_excess_px": PASS_EXCESS, "pass_largest_px": PASS_LARGEST,
            "silhouette_ratio": SIL, "reject_largest_px": "max(3 x envelope largest, 150)"}, "viewport": [VW, VH], "scale": SC, "rest": rest, "clips": res}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--clips", default="all")
    ap.add_argument("--samples", type=int, default=16)
    ap.add_argument("--out", type=Path, default=ROOT / "tests/animation/results/visual")
    ap.add_argument("--fixtures", action="store_true", help="negative fixtures: knee/elbow beyond the stress range (real gaps)")
    a = ap.parse_args()
    reg = json.loads(REG.read_text())["animations"]
    jobs = [{"id": e["animation_id"], "clip_path": e["source_clip"]} for e in reg if a.clips == "all" or e["animation_id"] in a.clips.split(",")]
    if a.fixtures:
        jobs = [{"id": "NEG_knee_near_145", "pose": {"thigh_near": -30.0, "shin_near": 145.0}},
                {"id": "NEG_elbow_far_150", "pose": {"forearm_far": -150.0}},
                {"id": "NEG_rest_control", "pose": {}}]
    rep = run(jobs, a.out, a.samples)
    a.out.mkdir(parents=True, exist_ok=True)
    name = "visual_fixtures.json" if a.fixtures else "visual_validation.json"
    (a.out / name).write_text(json.dumps(rep, indent=1) + "\n")
    print(json.dumps({k: {"status": v["status"], "samples": v["samples"], "max": v["max"]} for k, v in rep["clips"].items()}, indent=0)[:6000])


if __name__ == "__main__":
    main()
