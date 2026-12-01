#!/usr/bin/env python3
"""Module 08.1E - visual_metrics v2.1: joint-LOCAL texture exposure (versioned refinement of visual_metrics v2.0).

Why (false positive found on the library run, kept as evidence in visual_validation_v2.json): the v2.0 exposure measures were counted over the
WHOLE image. A whole-body motion changes which interior line art is occluded by hundreds of pixels (idle, a carried-over Module 08 VALIDATED
clip with breathing only, scored interior_outline +193 px > 150) -> every clip NEEDS_REVIEW, which says nothing about a defect.
v2.1 (v2.0 numbers are kept unchanged next to it):
  * the same diagnostic pixel classes are counted inside each joint ROI (same centres / radii as the Module 08 gap metric) and reported as
    EXCESS over the same ROI of the accepted rest render;
  * envelope = per-joint maximum of the same quantities over the 78 PRODUCTION single-joint poses of the ACCEPTED Module 06.2 deformation
    table (tests/deformation_refine/results_06_2/deformation_metrics.json per_pose_table), rendered with the same diagnostic pass;
  * per joint: PASS (rec_unexpected <= 10, boundary_fill <= 30 px excess) / ACCEPTED_BASELINE_LIMITATION (within the
    06.2 envelope of that joint) / NEEDS_REVIEW (above) / REJECTED (rec_unexpected > 400 or boundary_fill > 1500 px in one ROI).
  * interior line-art excess is reported but NOT gating (first v2.1 run: a stride control put +450 px of the other leg's line art into the
    knee ROI with no defect - occlusion, not exposure);
  * negative fixtures re-classified with v2.1 (must still be detected).
Mapping of the 06.2 table joints to bones (raw deltas): elbow->forearm, knee->shin, shoulder->upper_arm, hip->thigh, ankle->foot, wrist->hand,
neck->neck, head->head, waist->pelvis, spine->spine, chest->chest.
  python3 visual_exposure_roi.py   (reads tests/animation/results/visual_v2/*, renders the 79 envelope poses once)"""
from __future__ import annotations

import json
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
import visual_validator as V1  # noqa: E402
import visual_validator_v2 as V2  # noqa: E402

VD = ROOT / "tests/animation/results/visual_v2"
BONE = {"elbow": "forearm", "knee": "shin", "shoulder": "upper_arm", "hip": "thigh", "ankle": "foot", "wrist": "hand"}
SINGLE = {"neck": "neck", "head": "head", "waist": "pelvis", "spine": "spine", "chest": "chest"}
PASS_T = {"rec_unexpected": 10, "boundary_fill": 30}
REPORTED_ONLY = ["interior_outline"]      # measured and reported, NOT gating: a limb crossing the body brings other parts' interior line art into
                                          # a joint ROI (CTRL_stride: +450 px in the knee ROI with no defect) -> it cannot separate defects from occlusion
REJ_T = {"rec_unexpected": 400, "boundary_fill": 1500}
VERSION = "visual_metrics_v2.1 (joint-local exposure, Module 08.1)"


def classes(path: Path):
    a = np.array(Image.open(path).convert("RGBA")).astype(np.int32)
    op = a[..., 3] > 200
    cl = {}
    for k, c in V2.COL.items():
        d = np.abs(a[..., 0] - c[0]) + np.abs(a[..., 1] - c[1]) + np.abs(a[..., 2] - c[2])
        cl[k] = op & (d < 90)
    solid = a[..., 3] > 32
    inner = ndimage.binary_erosion(solid, iterations=4)
    edge = solid & ~ndimage.binary_erosion(solid, iterations=1)
    return {"rec_unexpected": cl["magenta"], "interior_outline": cl["green"] & inner, "boundary_fill": edge & ~cl["green"] & op}


def roi_counts(cls, cen):
    out = {}
    for j, (_, r) in V1.JOINTS.items():
        cx, cy = cen[j]
        if not (0 <= cx < V1.VW and 0 <= cy < V1.VH):
            continue
        m = V1.roi(cls["rec_unexpected"].shape, cen[j], r)
        out[j] = {k: int((v & m).sum()) for k, v in cls.items()}
    return out


def pose_of(joint, angle):
    if joint in SINGLE:
        return {SINGLE[joint]: float(angle)}
    base, side = joint.rsplit("_", 1)
    return {f"{BONE[base]}_{side}": float(angle)}


def envelope(rig, diag_map, rest_counts):
    t = json.loads((ROOT / "tests/deformation_refine/results_06_2/deformation_metrics.json").read_text())["per_pose_table"]
    poses = [(r["joint"], r["angle"]) for r in t if r["class"] == "PRODUCTION"]
    views = [{"name": f"env_{j}_{a}", "w": V1.VW, "h": V1.VH, "bg": None,
              "chars": [{"pose": pose_of(j, a), "pos": {}, "x": V1.OX, "y": V1.OY, "scale": V1.SC, "diag_textures": diag_map}]} for j, a in poses]
    mp = VD / "envelope_06_2" / "render_meta.json"
    meta = json.loads(mp.read_text()) if mp.exists() and len(json.loads(mp.read_text())["views"]) == len(views) else R.run(views, VD / "envelope_06_2", VD / "envelope_06_2.log")
    env = {}
    for (j, a), v in zip(poses, views):
        xf = meta["views"][v["name"]]["chars"][0]["xf"]
        cen = V1.joint_centres(rig, pose_of(j, a), {}, xf)
        rc = roi_counts(classes(VD / "envelope_06_2" / f"{v['name']}.png"), cen)
        for jj, c in rc.items():
            e = env.setdefault(jj, {k: 0 for k in PASS_T})
            for k in list(PASS_T) + REPORTED_ONLY:
                e[k] = max(e.get(k, 0), c[k] - rest_counts[jj][k])
    return env, len(poses)


def classify(ex, env_j):
    if ex["rec_unexpected"] > REJ_T["rec_unexpected"] or ex["boundary_fill"] > REJ_T["boundary_fill"]:
        return "REJECTED"
    if all(ex[k] <= PASS_T[k] for k in PASS_T):
        return "PASS"
    if all(ex[k] <= max(env_j.get(k, 0), PASS_T[k]) for k in PASS_T):
        return "ACCEPTED_BASELINE_LIMITATION"
    return "NEEDS_REVIEW"


def analyse(rep: dict, frames_root: Path, rig, rest_counts, env, clips_src: dict | None):
    out = {}
    for cid, r in rep["clips"].items():
        fdir = frames_root / r.get("frames_dir", "frames")
        meta = json.loads((fdir / "render_meta.json").read_text())
        c = A.load(ROOT / clips_src[cid]) if clips_src and cid in clips_src else None
        per = []
        for f in r["frames"]:
            xf = meta["views"][f["frame_png"]]["chars"][0]["xf"]
            if c is not None:
                ev = A.evaluate(c, f["t"])
                rot, pos = ev["rotation_delta_degrees"], {k: tuple(v) for k, v in ev["position_delta_px"].items()}
            else:
                rot, pos = clips_src["__poses__"][cid], {}
            cen = V1.joint_centres(rig, rot, pos, xf)
            rc = roi_counts(classes(fdir / f"{f['diag_png']}.png"), cen)
            js = {}
            for j, cc in rc.items():
                ex = {k: cc[k] - rest_counts[j][k] for k in list(PASS_T) + REPORTED_ONLY}
                js[j] = {"excess": ex, "status": classify(ex, env.get(j, {}))}
            st = max([v["status"] for v in js.values()] or ["PASS"], key=V1.ORDER.index)
            per.append({"t": f["t"], "why": f["why"], "status": st, "joints": {j: v for j, v in js.items() if v["status"] != "PASS"}})
        stc = max((p["status"] for p in per), key=V1.ORDER.index)
        w = max(per, key=lambda p: (V1.ORDER.index(p["status"]), max([max(v["excess"].values()) for v in p["joints"].values()] or [0])))
        out[cid] = {"exposure_status_v2_1": stc, "exposure_status_v2_0": r.get("exposure_status"), "gap_status": r.get("gap_status"),
                    "status_v2_1": max(stc, r.get("gap_status", "PASS"), key=V1.ORDER.index), "worst": w,
                    "counts": {s: sum(p["status"] == s for p in per) for s in V1.ORDER}}
    return out


def main():
    rig = A.Rig()
    diag = V2.build_diag(VD / "diag_textures")
    rest_meta = json.loads((VD / "s0/frames/render_meta.json").read_text())
    rest_cen = V1.joint_centres(rig, {}, {}, rest_meta["views"]["rest__full"]["chars"][0]["xf"])
    rest_counts = roi_counts(classes(VD / "s0/frames/rest__diag.png"), rest_cen)
    env, n = envelope(rig, diag["map"], rest_counts)
    vv = json.loads((VD / "visual_validation_v2.json").read_text())
    reg = json.loads((ROOT / "assets/animations/registry/football_animation_registry_v2.json").read_text())
    src = {e["animation_id"]: e["source_clip"] for e in reg["animations"] + reg.get("supporting", [])}
    lib = analyse(vv, VD, rig, rest_counts, env, src)
    fx = json.loads((VD / "visual_fixtures_v2.json").read_text())
    for k in fx["clips"]:
        fx["clips"][k]["frames_dir"] = "frames"
    fxr = analyse(fx, VD, rig, rest_counts, env, {"__poses__": {f["id"]: f["pose"] for f in V2.FIXTURES}})
    for k, v in fxr.items():
        exp = fx["clips"][k]["expected"]
        got = "PASS" if v["status_v2_1"] in ("PASS", "ACCEPTED_BASELINE_LIMITATION") else "FAIL"
        v["expected"], v["detected_as_expected_v2_1"], v["detected_as_expected_v2_0"] = exp, got == exp, fx["clips"][k]["detected_as_expected"]
    doc = {"metric_version": VERSION, "method": __doc__.split("\n  python3")[0], "pass_thresholds_per_roi": PASS_T, "reported_only": REPORTED_ONLY, "reject_thresholds_per_roi": REJ_T,
           "envelope_06_2_poses": n, "envelope_06_2_per_joint": env, "rest_roi_counts": rest_counts, "clips": lib, "fixtures": fxr}
    (VD / "visual_exposure_v2_1.json").write_text(json.dumps(doc, indent=1) + "\n")
    from collections import Counter
    print("library v2.1:", Counter(v["status_v2_1"] for v in lib.values()), "exposure:", Counter(v["exposure_status_v2_1"] for v in lib.values()))
    print("fixtures:", {k: (v["status_v2_1"], v["detected_as_expected_v2_1"]) for k, v in fxr.items()})


if __name__ == "__main__":
    main()
