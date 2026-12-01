#!/usr/bin/env python3
"""Module 08.2 - visual validator v3 (Golden Six): v2 metrics unchanged + a texture-tear detector + ground-truth fixtures + 30 Hz FULL.

Metric version visual_metrics_v3 (fixed BEFORE the Golden run; thresholds come from the ground-truth fixtures, never from the clips):
  gap (Module 08, visual_validator.py)         transparent pixels inside a closed silhouette per joint ROI (part-group renders), excess over rest
                                               + 06.2 v13 per-joint envelope -> PASS / ACCEPTED_BASELINE_LIMITATION / NEEDS_REVIEW / REJECTED
  exposure (08.1, visual_validator_v2.py)      diagnostic texture pass: rec_unexpected (magenta), boundary_fill, interior_outline.
                                               interior_outline stays REPORTED ONLY (08.1 decision kept: it counts occlusion - idle +193 px)
  tear (NEW, 08.2)                             line-art skeleton BRANCH POINTS inside the knee / elbow / ankle ROI of the part-group render,
                                               counted only where the group pixel is also visible in the full render (occluded tears ignored),
                                               excess over rest. A torn sock / sleeve edge at deep flexion becomes a zig-zag of line art (many
                                               branches); a clean crease does not. Detection: excess >= TEAR_MIN (4, from the fixtures).
                                               Rig-limitation test (spec 08.2 s35 class C, same conditions): the SAME joint angle rendered on the
                                               accepted rig with every other joint at rest (static tear envelope, rendered in the same run);
                                               frame tear <= envelope(angle) x 1.25 + 2 -> ACCEPTED_BASELINE_LIMITATION (A11/A20/A21, TD-16/TD-22:
                                               crease / stress deformation accepted with conditions in 06.2), above -> NEEDS_REVIEW (animation-made)
Sampling (Golden FULL): every 1/30 s authoring frame + contact acquisition / release + events + phase starts + loop seam + adaptive
midpoints wherever an ankle moves > 20 px between two 1/30 s frames. Reports total samples and the largest unsampled interval.
  python3 visual_validator_v3.py [--shard i/n] [--out DIR] [--fixtures-only] [--clips id,..]"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage
from skimage.morphology import skeletonize

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import anim_core as A  # noqa: E402
import golden_metrics as G  # noqa: E402
import render08 as R  # noqa: E402
import visual_validator as V1  # noqa: E402
import visual_validator_v2 as V2  # noqa: E402

REG3 = ROOT / "assets/animations/registry/football_animation_registry_v3.json"
GOLDEN = ["idle", "walk", "run", "sprint", "short_pass", "normal_shot"]
METRIC_VERSION = "visual_metrics_v3 (Module 08.2)"
TEAR_JOINTS = {"knee_near": "shin_near", "knee_far": "shin_far", "elbow_near": "forearm_near", "elbow_far": "forearm_far",
               "ankle_near": "foot_near", "ankle_far": "foot_far"}
TEAR_MIN = 4
# the tear detector gates ONLY the knees (where production-range fixtures prove it: knee tears at 90 deg TP, rest / stride TN). At the
# elbows and ankles a part-group render also shows OTHER parts' outlines crossing the ROI (forearm over the near leg, sleeve over the
# torso edge): branch points without any tear (idle elbow_far at 15 deg) -> elbows / ankles are REPORTED ONLY (limitation recorded)
TEAR_GATED = ("knee_near", "knee_far")
FIX_JOINT = {"GT_knee_near_tear_90": "knee_near", "GT_knee_far_tear_90": "knee_far", "GT_ankle_far_sockboot_15": "ankle_far",
             "GT_neck_seam_run081": "neck", "GT_elbow_gap_84": "elbow_near", "CTRL_run082_neutral_neck": "neck", "CTRL_knee_far_tear_occluded": "knee_far"}
# ground truth corrected after viewing the render (the 08.1 lesson: a fixture's ground truth is what the render shows, not what the pose
# was meant to show): CTRL_knee_far_tear_occluded shows the far-knee tear in FULL VIEW -> it is a positive (visible tear), kept under its id
GT_CORRECTED = {"CTRL_knee_far_tear_occluded": ("DETECT", "visible far-knee tear (the pose did NOT hide the far knee behind the near leg, "
                                                "see the annotated render); occlusion handling therefore has no verified fixture - limitation")}
ENV_ANGLES = {"shin_near": [20, 35, 50, 65, 80, 90, 100], "shin_far": [20, 35, 50, 65, 80, 90, 100],
              "forearm_near": [20, 40, 60, 72, 84, 90], "forearm_far": [20, 40, 60, 72, 84, 90],
              "foot_near": [-20, -10, 5, 10, 20], "foot_far": [-20, -10, 5, 10, 20]}


def golden_times(clip: dict, rig) -> tuple:
    d = clip["duration_seconds"]
    loop = clip["loop_mode"] == "loop"
    n = int(round(d * 30))
    ts = {round(k / 30.0, 6) for k in range(n + 1)}
    why = {t: "frame_30hz" for t in ts}
    for c in clip["metadata"].get("contacts", []):
        for e, tb in (("acquisition", c["from"]), ("release", c["to"])):
            t = round(min(max(tb, 0.0), d), 6)
            ts.add(t)
            why.setdefault(t, f"contact_{e}")
    for e in clip["events"]:
        t = round(e["time_seconds"], 6)
        ts.add(t)
        why.setdefault(t, f"event:{e['event_id']}")
    for p in clip["metadata"].get("phases", []):
        t = round(min(p["from"], d), 6)
        ts.add(t)
        why.setdefault(t, f"phase:{p['name']}")
    if loop:
        for t in (0.0, round(d - 1 / 120, 6)):
            ts.add(t)
            why.setdefault(t, "loop_seam")
    fc = G.FastClip(clip)
    for k in range(n):
        a, b = k / 30.0, min((k + 1) / 30.0, d)
        mv = max(math.dist(G.ankle(rig, fc, a, s, False), G.ankle(rig, fc, b, s, False)) for s in ("near", "far"))
        if mv > 20.0:
            t = round((a + b) / 2, 6)
            ts.add(t)
            why.setdefault(t, f"adaptive_subframe ({mv:.0f} px / frame)")
    ts = sorted(t for t in ts if t <= d + 1e-9)
    gaps = [b - a for a, b in zip(ts, ts[1:])]
    return ts, why, (max(gaps) if gaps else 0.0)


def tear_metric(group_png: Path, full_png: Path, c, r) -> int:
    g = np.asarray(Image.open(group_png).convert("RGBA")).astype(np.int16)
    f = np.asarray(Image.open(full_png).convert("RGBA")).astype(np.int16)
    op = g[..., 3] > 200
    lum = 0.299 * g[..., 0] + 0.587 * g[..., 1] + 0.114 * g[..., 2]
    line = op & (lum < 90)
    m = V1.roi(op.shape, c, r)
    inner = V1.roi(op.shape, c, r - 6)
    sk = skeletonize(line & m)
    nb = ndimage.convolve(sk.astype(int), np.ones((3, 3), int), mode="constant") - 1
    br = sk & (nb >= 3) & inner
    vis = np.abs(g - f).sum(axis=2) < 40          # the group pixel is what the full render shows (not occluded)
    vis = ndimage.binary_erosion(vis, iterations=1) | ~ndimage.binary_dilation(~vis, iterations=1)
    return int((br & vis).sum())


def categorize(src: Path, dst: Path) -> str:
    """same category rule as visual_validator_v2.build_diag for a texture without reconstruction masks: white fill, green line art"""
    a = np.array(Image.open(src).convert("RGBA")).astype(np.int32)
    luma = 0.299 * a[..., 0] + 0.587 * a[..., 1] + 0.114 * a[..., 2]
    img = np.zeros_like(a)
    img[..., 0:3] = 255
    line = (luma < 80) & (a[..., 3] > 128)
    img[line, 0], img[line, 1], img[line, 2] = 0, 255, 0
    img[..., 3] = a[..., 3]
    Image.fromarray(img.astype(np.uint8)).save(dst)
    return str(dst)


HOLE_MIN = 60          # px: largest fully enclosed transparent component, excess over rest (alpha holes / tears to the background)
HOLE_MAX = 2500        # px: larger enclosed regions are limb loops (background seen through a bent knee / arm = natural opening)
HOLE_CIRC = 0.45       # 4 pi A / P^2 (1 = disc): enclosed regions less compact than this are limb loops, not holes
MAG_ROIS = {"knee_near": "shin_near", "neck": "neck", "hip_near": "thigh_near"}


def holes_groups(frames_dir: Path, name: str) -> dict:
    """largest fully enclosed transparent component per PART GROUP render (g1..g5): limbs of other groups cannot close a loop around the
    background, so an enclosed hole is a hole inside the parts themselves (alpha artifact / tear to the background)"""
    # only g3 (neck, torso, head, pelvis): every group that also contains a limb can close a compact loop around the background (idle:
    # near arm + torso + far leg in g4 enclosed 2495 px) - the hole metric is therefore limited to the trunk parts (limitation recorded)
    return {g: holes(frames_dir / f"{name}__{g}.png") for g in ("g3",)}


def holes(full_png: Path) -> int:
    a = np.asarray(Image.open(full_png).convert("RGBA"))
    op = a[..., 3] > 32
    h = ndimage.binary_fill_holes(op) & ~op
    lab, n = ndimage.label(h)
    if not n:
        return 0
    sz = np.bincount(lab.ravel())[1:]
    best = 0
    for i in np.nonzero((sz >= 20) & (sz <= HOLE_MAX))[0]:
        comp = lab == (i + 1)
        per = int((comp & ~ndimage.binary_erosion(comp)).sum())
        circ = 4.0 * np.pi * sz[i] / max(per * per, 1)
        if circ >= HOLE_CIRC:          # a hole IN a texture is compact; background seen through a limb loop is elongated / irregular
            best = max(best, int(sz[i]))
    return best


def mag_roi(diag_png: Path, cen: dict) -> dict:
    a = np.asarray(Image.open(diag_png).convert("RGBA")).astype(np.int32)
    mag = (a[..., 3] > 200) & ((np.abs(a[..., 0] - 255) + np.abs(a[..., 1]) + np.abs(a[..., 2] - 255)) < 90)
    out = {}
    for jn in MAG_ROIS:
        r = V1.JOINTS[jn][1] + 25
        out[jn] = int((mag & V1.roi(mag.shape, cen[jn], r)).sum())
    return out


def make_test_assets(out: Path) -> dict:
    """test-only textures (NEVER production): alpha hole in the torso, a missing line-art segment on the near arm"""
    out.mkdir(parents=True, exist_ok=True)
    base = ROOT / "assets/characters/base/parts_completed_v2"
    t = np.array(Image.open(base / "torso.png").convert("RGBA"))
    ys, xs = np.nonzero(t[..., 3] > 200)
    cy, cx = int(ys.mean()), int(xs.mean())
    yy, xx = np.ogrid[:t.shape[0], :t.shape[1]]
    t[(yy - cy) ** 2 + (xx - cx) ** 2 <= 16 ** 2, 3] = 0
    Image.fromarray(t).save(out / "torso_alpha_hole.png")
    a = np.array(Image.open(base / "arm_near.png").convert("RGBA"))
    lum = 0.299 * a[..., 0] + 0.587 * a[..., 1] + 0.114 * a[..., 2]
    sel = (lum < 90) & (a[..., 3] > 128)          # the whole outline of the near arm erased (skin colour) - unambiguous missing line art
    a[sel, 0:3] = [236, 190, 160]
    Image.fromarray(a).save(out / "arm_near_lineart_cut.png")
    Image.open(base / "torso.png").save(out / "torso_copy.png")
    Image.open(base / "arm_near.png").save(out / "arm_near_copy.png")
    return {"torso.png": str(out / "torso_alpha_hole.png"), "arm_near.png": str(out / "arm_near_lineart_cut.png"),
            "torso_copy": str(out / "torso_copy.png"), "arm_near_copy": str(out / "arm_near_copy.png"),
            "diag_torso.png": categorize(out / "torso_alpha_hole.png", out / "diag_torso_alpha_hole.png"),
            "diag_arm_near.png": categorize(out / "arm_near_lineart_cut.png", out / "diag_arm_near_lineart_cut.png"),
            "diag_torso_copy": categorize(base / "torso.png", out / "diag_torso_copy.png"),
            "diag_arm_near_copy": categorize(base / "arm_near.png", out / "diag_arm_near_copy.png")}


def fixtures(rig, test_assets: dict) -> list:
    reg = {e["animation_id"]: e for e in json.loads(REG3.read_text())["animations"]}
    run_c = A.load(ROOT / "assets/animations/football_v2/locomotion/run.json")   # Module 08.1 run (the pose the 08.1 review flagged)
    ev = A.evaluate(run_c, 0.2)
    rp = (dict(ev["rotation_delta_degrees"]), {k: list(v) for k, v in ev["position_delta_px"].items()})
    ev3 = A.evaluate(A.load(ROOT / reg["run"]["source_clip"]), 0.0)
    rp3 = (dict(ev3["rotation_delta_degrees"]), {k: list(v) for k, v in ev3["position_delta_px"].items()})

    def P(base, over):
        rot = dict(base[0])
        for b, v in over.items():
            rot[b] = rig.anat_to_raw(b, v)
        return rot, base[1]
    rest = ({}, {})
    F = [
        # id, pose, expected, metric targeted, ground truth (verified on the annotated render)
        ("GT_knee_near_tear_90", P(rest, {"thigh_near": -15, "shin_near": 90}), "DETECT", "tear",
         "texture tear: the sock top edge of the near leg is torn into a zig-zag with skin showing (production knee range, accepted rig)"),
        ("GT_knee_far_tear_90", P(rest, {"thigh_far": -15, "shin_far": 90}), "DETECT", "tear", "texture tear on the far knee"),
        ("GT_ankle_far_sockboot_15", P(rest, {"shin_far": 20, "foot_far": 15}), "DETECT", "gap",
         "sock-boot separation: transparent notch between the far sock and the boot heel"),
        ("GT_neck_seam_run081", rp, "DETECT", "gap",
         "neck seam separation: Module 08.1 run pose (neck -2.2, head -3.7 against a forward lean) opens the front of the neck"),
        ("GT_elbow_gap_84", P(rp, {"neck": 0, "head": 0, "forearm_near": 84}), "DETECT", "gap",
         "actual visible joint gap at the near elbow (84 deg flexion in the run pose)"),
        ("GT_alpha_hole_test_asset", ({}, {}), "DETECT", "gap", "alpha artifact: TEST-ONLY torso texture with a 16 px transparent hole"),
        ("GT_missing_lineart_test_asset", ({}, {}), "DETECT", "boundary_fill",
         "missing line art: TEST-ONLY near-arm texture with its whole outline erased (skin colour)"),
        ("CTRL_rest", rest, "CLEAN", "all", "accepted rest pose"),
        ("CTRL_test_asset_path_copy", ({}, {}), "CLEAN", "all",
         "control for the two test-asset fixtures: byte copies of the production torso / arm textures through the same override path "
         "(NEAREST filtering) - proves a detection comes from the injected defect, not from the override path"),
        ("CTRL_arm_swing", P(rest, {"upper_arm_near": 25, "upper_arm_far": -25, "forearm_near": 40}), "CLEAN", "all",
         "natural silhouette opening between arm and torso (background visible between them is NOT a gap)"),
        ("CTRL_stride", P(rest, {"thigh_near": -20, "shin_near": 30, "thigh_far": 18, "shin_far": 10}), "CLEAN", "all",
         "legitimate space between the legs"),
        ("CTRL_neck_nod_expected_rec", P(rest, {"neck": 8, "head": 4}), "CLEAN", "exposure",
         "valid reconstruction visibility: a forward nod shows the EXPECTED neck reconstruction (blue class), not a defect"),
        ("CTRL_knee_far_tear_occluded", P(rest, {"thigh_far": 12, "shin_far": 90, "thigh_near": 14, "shin_near": 10}), "CLEAN", "tear",
         "occluded defect: a far-knee crease hidden behind the near leg is not visible in the full render (must not be reported as visible)"),
        ("CTRL_run082_neutral_neck", rp3, "CLEAN", "gap", "Module 08.2 run pose at t=0 (neck 0, head 0)"),
    ]
    JT = {"GT_knee_near_tear_90": "knee_near", "GT_knee_far_tear_90": "knee_far", "GT_ankle_far_sockboot_15": "ankle_far",
          "GT_neck_seam_run081": "neck", "GT_elbow_gap_84": "elbow_near", "CTRL_neck_nod_expected_rec": None, "CTRL_run082_neutral_neck": "neck",
          "CTRL_knee_far_tear_occluded": "knee_far"}
    out = []
    for fid, (pose, pos), exp, metric, gt in F:
        j = {"id": fid, "pose": pose, "pos": pos, "expect": exp, "metric": metric, "ground_truth": gt, "joint": JT.get(fid)}
        if fid == "GT_alpha_hole_test_asset":
            j["tex"] = {"torso.png": test_assets["torso.png"]}
            j["diag_tex"] = {"torso.png": test_assets["diag_torso.png"]}
        if fid == "GT_missing_lineart_test_asset":
            j["tex"] = {"arm_near.png": test_assets["arm_near.png"]}
            j["diag_tex"] = {"arm_near.png": test_assets["diag_arm_near.png"]}
        if fid == "CTRL_test_asset_path_copy":
            j["tex"] = {"torso.png": test_assets["torso_copy"], "arm_near.png": test_assets["arm_near_copy"]}
            j["diag_tex"] = {"torso.png": test_assets["diag_torso_copy"], "arm_near.png": test_assets["diag_arm_near_copy"]}
        out.append(j)
    return out


def envelope_jobs(rig) -> list:
    jobs = []
    for b, angs in ENV_ANGLES.items():
        for a in angs:
            pose = {b: rig.anat_to_raw(b, a)}
            if b.startswith("shin"):
                pose["thigh_" + b.split("_")[1]] = rig.anat_to_raw("thigh_" + b.split("_")[1], -15)
            jobs.append({"id": f"ENV_{b}_{a}", "pose": pose, "pos": {}, "env": (b, a)})
    return jobs


def run(jobs: list, out: Path) -> dict:
    rig = A.Rig()
    env = V1.envelope()
    diag = V2.build_diag(out / "diag_textures")
    views = V1._views("rest", {"pose": {}, "pos": {}}) + [{"name": "rest__diag", "w": V1.VW, "h": V1.VH, "bg": None,
                                                          "chars": [{"pose": {}, "pos": {}, "x": V1.OX, "y": V1.OY, "scale": V1.SC, "diag_textures": diag["map"]}]}]
    plan, cover = [], {}
    for j in jobs:
        if "clip_path" in j:
            c = A.load(ROOT / j["clip_path"])
            ts, why, gap = golden_times(c, rig)
            cover[j["id"]] = {"duration_s": c["duration_seconds"], "visual_samples": len(ts), "largest_unsampled_interval_s": round(gap, 4),
                              "frames_30hz": sum(1 for t in ts if why[t] == "frame_30hz"),
                              "contact_boundary_samples": sum(1 for t in ts if why[t].startswith("contact")),
                              "adaptive_subframes": sum(1 for t in ts if why[t].startswith("adaptive")), "loop": c["loop_mode"] == "loop",
                              "method": "1/30 s frames + contact edges + events + phase starts + loop seam + adaptive midpoints (ankle > 20 px/frame)"}
            fc = G.FastClip(c)
            for k, t in enumerate(ts):
                name = f"{j['id']}__{k:03d}"
                ch = {"clip": R.res(j["clip_path"]), "t0": t}
                views += V1._views(name, ch) + [{"name": f"{name}__diag", "w": V1.VW, "h": V1.VH, "bg": None,
                                                 "chars": [dict(ch, x=V1.OX, y=V1.OY, scale=V1.SC, diag_textures=diag["map"])]}]
                rot, pos = fc.at(t, wrap=False)
                plan.append((j["id"], name, t, why[t], dict(rot), dict(pos)))
        else:
            name = f"{j['id']}__000"
            ch = {"pose": j["pose"], "pos": j.get("pos", {})}
            if j.get("tex"):
                ch["diag_textures"] = j["tex"]
            dm = dict(diag["map"], **j.get("diag_tex", {}))
            views += V1._views(name, ch) + [{"name": f"{name}__diag", "w": V1.VW, "h": V1.VH, "bg": None,
                                             "chars": [dict(ch, x=V1.OX, y=V1.OY, scale=V1.SC, diag_textures=dm)]}]
            plan.append((j["id"], name, 0.0, "fixture", j["pose"], {k2: tuple(v) for k2, v in j.get("pos", {}).items()}))
    meta = R.run(views, out / "frames", out / "frame_render.log")
    xf_rest = meta["views"]["rest__full"]["chars"][0]["xf"]
    rc = V1.joint_centres(rig, {}, {}, xf_rest)
    rest = {"_opaque": float(V1.masks(out / "frames/rest__full.png")[0].sum())}
    for jn, (_, r) in V1.JOINTS.items():
        op, gap, outline = V1.masks(out / f"frames/rest__{V1.group_of(jn)}.png")
        m = V1.roi(op.shape, rc[jn], r)
        lab, n = ndimage.label(gap & m)
        rest[jn] = {"gap_px": int((gap & m).sum()), "largest_component_px": int(np.bincount(lab.ravel())[1:].max()) if n else 0,
                    "outline_components": V1.big_components(outline & m)}
    rest_tear = {jn: tear_metric(out / f"frames/rest__{V1.group_of(jn)}.png", out / "frames/rest__full.png", rc[jn], V1.JOINTS[jn][1]) for jn in TEAR_JOINTS}
    rest_diag = V2.diag_metrics(out / "frames/rest__diag.png")
    rest_hole = holes(out / "frames/rest__full.png")
    rest_mag = mag_roi(out / "frames/rest__diag.png", rc)
    res = {}
    for cid, name, t, why, rot, pos in plan:
        xf = meta["views"][f"{name}__full"]["chars"][0]["xf"]
        cen = V1.joint_centres(rig, rot, pos, xf)
        fm = {}
        for jn, (_, r) in V1.JOINTS.items():
            cx, cy = cen[jn]
            fm[jn] = V1.joint_metrics(out / f"frames/{name}__{V1.group_of(jn)}.png", cen[jn], r, rest[jn]) if 0 <= cx < V1.VW and 0 <= cy < V1.VH else \
                {"gap_px": 0, "excess_px": 0, "largest_component_px": 0, "outline_components": 0, "outline_breaks": 0, "outside_view": True}
        sil = round(float(V1.masks(out / f"frames/{name}__full.png")[0].sum()) / rest["_opaque"], 4)
        cls = {jn: V1.classify(jn, fm[jn], env) for jn in V1.JOINTS}
        gstat = max(cls.values(), key=V1.ORDER.index)
        if not (V1.SIL[0] <= sil <= V1.SIL[1]) and V1.ORDER.index(gstat) < 2:
            gstat = "NEEDS_REVIEW"
        dmet = V2.diag_metrics(out / f"frames/{name}__diag.png")
        dex = {"rec_unexpected_excess": dmet["rec_unexpected_px"] - rest_diag["rec_unexpected_px"],
               "interior_outline_excess": dmet["interior_outline_px"] - rest_diag["interior_outline_px"],
               "boundary_fill_excess": dmet["boundary_fill_px"] - rest_diag["boundary_fill_px"]}
        if dex["rec_unexpected_excess"] > V2.TH["reject_rec_unexpected"] or dex["boundary_fill_excess"] > V2.TH["reject_boundary_fill"]:
            dstat = "REJECTED"
        elif dex["rec_unexpected_excess"] > V2.TH["rec_unexpected_excess"] or dex["boundary_fill_excess"] > V2.TH["boundary_fill_excess"]:
            dstat = "NEEDS_REVIEW"
        else:
            dstat = "PASS"
        hl = holes(out / f"frames/{name}__full.png")
        hole_ex = max(0, hl - rest_hole)
        mg = mag_roi(out / f"frames/{name}__diag.png", cen)
        mag_ex = {k: mg[k] - rest_mag.get(k, 0) for k in mg}
        if hole_ex >= HOLE_MIN and V1.ORDER.index(gstat) < 2:
            gstat = "NEEDS_REVIEW"
        tears = {}
        for jn, bone in TEAR_JOINTS.items():
            cx, cy = cen[jn]
            if not (0 <= cx < V1.VW and 0 <= cy < V1.VH):
                continue
            v = tear_metric(out / f"frames/{name}__{V1.group_of(jn)}.png", out / f"frames/{name}__full.png", cen[jn], V1.JOINTS[jn][1]) - rest_tear[jn]
            tears[jn] = {"branch_excess": v, "angle_anat_deg": round(rig.raw_to_anat(bone, float(rot.get(bone, 0.0))), 2)}
        r = res.setdefault(cid, {"frames": [], "samples": 0})
        r["samples"] += 1
        r["frames"].append({"t": t, "why": why, "frame_png": f"{name}__full", "diag_png": f"{name}__diag", "gap_status": gstat,
                            "exposure_status": dstat, "opaque_ratio": sil, "diag": dmet, "diag_excess": dex, "tears": tears,
                            "enclosed_hole_excess_px": hole_ex, "rec_unexpected_roi_excess": mag_ex,
                            "joints": {jn: dict(fm[jn], status=cls[jn]) for jn in V1.JOINTS if cls[jn] != "PASS"}})
    for cid, r in res.items():
        r["coverage"] = cover.get(cid)
    return {"metric_version": METRIC_VERSION, "method": __doc__.split("\n  python3")[0], "thresholds": dict(V2.TH, tear_min_branch_excess=TEAR_MIN,
            interior_outline="reported only", tear_envelope_rule="tear <= 1.25 x static envelope(angle) + 2 -> ACCEPTED_BASELINE_LIMITATION"),
            "rest_diag": rest_diag, "rest_tear": rest_tear, "envelope_06_2": env, "clips": res}


def tear_envelope(res: dict) -> dict:
    env = {}
    for cid, r in res["clips"].items():
        if cid.startswith("ENV_"):
            b, a = cid[4:].rsplit("_", 1)
            jn = next(k for k, v in TEAR_JOINTS.items() if v == b)
            env.setdefault(jn, []).append((float(a), r["frames"][0]["tears"].get(jn, {}).get("branch_excess", 0)))
    for jn in env:
        env[jn].sort()
    return env


def env_at(env: dict, jn: str, a: float) -> float:
    pts = env.get(jn) or [(0.0, 0)]
    if a <= pts[0][0]:
        return pts[0][1]
    for (a0, v0), (a1, v1) in zip(pts, pts[1:]):
        if a0 <= a <= a1:
            return v0 + (v1 - v0) * (a - a0) / (a1 - a0 if a1 > a0 else 1)
    return pts[-1][1]


def mag_envelope(res: dict) -> dict:
    env = {}
    for cid, r in res["clips"].items():
        if cid.startswith("ENV_shin_near_"):
            env.setdefault("knee_near", []).append((float(cid.rsplit("_", 1)[1]), r["frames"][0]["rec_unexpected_roi_excess"].get("knee_near", 0)))
    for k in env:
        env[k].sort()
    return env


def finalize(res: dict, env: dict) -> None:
    magenv = mag_envelope(res)
    res["rec_unexpected_knee_envelope_static"] = magenv
    for cid, r in res["clips"].items():
        for f in r["frames"]:
            ts_ = "PASS"
            for jn, tv in f["tears"].items():
                if jn not in TEAR_GATED:
                    tv["status"] = "REPORTED_ONLY"
                    continue
                if tv["branch_excess"] >= TEAR_MIN:
                    lim = env_at(env, jn, tv["angle_anat_deg"])
                    tv["static_envelope"] = round(lim, 2)
                    tv["status"] = "ACCEPTED_BASELINE_LIMITATION" if tv["branch_excess"] <= 1.25 * lim + 2 else "NEEDS_REVIEW"
                    ts_ = max(ts_, tv["status"], key=V1.ORDER.index)
            f["tear_status"] = ts_
            if f["exposure_status"] == "NEEDS_REVIEW" and f["diag_excess"]["boundary_fill_excess"] <= V2.TH["boundary_fill_excess"]:
                # rec_unexpected attribution: the part inside the knee_near ROI that the SAME knee angle shows on the accepted rig
                kn = f["tears"].get("knee_near", {}).get("angle_anat_deg")
                expl = 0.0
                if kn is not None:
                    expl = min(max(f["rec_unexpected_roi_excess"].get("knee_near", 0), 0), 1.25 * env_at(magenv, "knee_near", kn) + 10)
                f["rec_unexpected_explained_by_rig"] = round(expl, 1)
                if f["diag_excess"]["rec_unexpected_excess"] - expl <= V2.TH["rec_unexpected_excess"]:
                    f["exposure_status"] = "ACCEPTED_BASELINE_LIMITATION"
            f["status"] = max(f["gap_status"], f["exposure_status"], ts_, key=V1.ORDER.index)
        fr = r["frames"]
        r["status"] = max((f["status"] for f in fr), key=V1.ORDER.index)
        for k in ("gap_status", "exposure_status", "tear_status"):
            r[k] = max((f[k] for f in fr), key=V1.ORDER.index)
        w = max(fr, key=lambda f: (V1.ORDER.index(f["status"]), max([v["largest_component_px"] for v in f["joints"].values()] or [0])))
        r["worst_frame"] = {"t": w["t"], "why": w["why"], "frame_png": w["frame_png"], "diag_png": w["diag_png"], "status": w["status"],
                            "joints": w["joints"], "diag_excess": w["diag_excess"], "tears": w["tears"]}
        r["max"] = {"enclosed_hole_excess_px": max(f["enclosed_hole_excess_px"] for f in fr), "excess_px": max([v["excess_px"] for f in fr for v in f["joints"].values()] or [0]),
                    "largest_component_px": max([v["largest_component_px"] for f in fr for v in f["joints"].values()] or [0]),
                    "outline_breaks": max([v.get("outline_breaks", 0) for f in fr for v in f["joints"].values()] or [0]),
                    "rec_unexpected_excess": max(f["diag_excess"]["rec_unexpected_excess"] for f in fr),
                    "interior_outline_excess": max(f["diag_excess"]["interior_outline_excess"] for f in fr),
                    "boundary_fill_excess": max(f["diag_excess"]["boundary_fill_excess"] for f in fr),
                    "tear_branch_excess": max([t_["branch_excess"] for f in fr for t_ in f["tears"].values()] or [0])}
        r["counts"] = {s: sum(f["status"] == s for f in fr) for s in V1.ORDER}
        r["joint_counts"] = {}
        for f in fr:
            for jn, v in f["joints"].items():
                r["joint_counts"].setdefault(jn, {}).setdefault(v["status"], 0)
                r["joint_counts"][jn][v["status"]] += 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=ROOT / "tests/animation/results/visual_v3")
    ap.add_argument("--shard", default="0/1")
    ap.add_argument("--clips", default=",".join(GOLDEN))
    ap.add_argument("--fixtures-only", action="store_true")
    ap.add_argument("--merge", nargs="*", type=Path)
    a = ap.parse_args()
    rig = A.Rig()
    if a.merge:
        docs = [json.loads(p.read_text()) for p in a.merge]
        doc = docs[0]
        for dd, p in zip(docs, a.merge):
            for v in dd["clips"].values():
                v["frames_dir"] = str((p.parent / "frames").relative_to(ROOT)) if str(p.parent).startswith(str(ROOT)) else str(p.parent / "frames")
        for dd in docs[1:]:
            doc["clips"].update(dd["clips"])
        # metric v3.1 (merge-time recompute from the stored renders; renders unchanged): enclosed holes per part group, not on the full
        # render (v3.0 counted limb loops - background seen between arm and torso / between the legs - as holes: idle 2494 px)
        rest_h = None
        for cid, r in doc["clips"].items():
            fd = Path(r["frames_dir"])
            fd = fd if fd.is_absolute() else ROOT / fd
            if rest_h is None:
                rest_h = holes_groups(fd, "rest")
            for f in r["frames"]:
                hg = holes_groups(fd, f["frame_png"][:-6])
                f["enclosed_hole_v3_0_full_render_px"] = f["enclosed_hole_excess_px"]
                f["enclosed_hole_excess_px"] = max(0, max(hg[g] - rest_h[g] for g in hg))
                gst = max([v["status"] for v in f["joints"].values()] or ["PASS"], key=V1.ORDER.index)
                if not (V1.SIL[0] <= f["opaque_ratio"] <= V1.SIL[1]) and V1.ORDER.index(gst) < 2:
                    gst = "NEEDS_REVIEW"
                if f["enclosed_hole_excess_px"] >= HOLE_MIN and V1.ORDER.index(gst) < 2:
                    gst = "NEEDS_REVIEW"
                f["gap_status"] = gst
        doc["metric_version"] = METRIC_VERSION + " / v3.1 hole metric per part group (merge-time)"
        env = tear_envelope(doc)
        finalize(doc, env)
        doc["tear_envelope_static"] = env
        gt = {}
        pc = doc["clips"].get("CTRL_test_asset_path_copy", {}).get("frames", [{}])[0]
        for cid, r in doc["clips"].items():
            if cid.startswith(("GT_", "CTRL_")):
                f = r["frames"][0]
                m = r.get("fixture_metric")
                detected = r["status"] in ("NEEDS_REVIEW", "REJECTED") or (r["tear_status"] not in ("PASS",))
                jt = FIX_JOINT.get(cid)
                if jt:                                       # joint-targeted ground truth: only the joint the fixture is about decides
                    jv = f["joints"].get(jt, {}).get("status", "PASS")
                    tv = f["tears"].get(jt, {})
                    detected = jv in ("NEEDS_REVIEW", "REJECTED") or tv.get("branch_excess", 0) >= TEAR_MIN
                if cid.endswith("_test_asset") and pc:      # differential vs the override-path control (NEAREST filtering artifacts)
                    newj = [j_ for j_, v in f["joints"].items() if v["status"] in ("NEEDS_REVIEW", "REJECTED")
                            and pc["joints"].get(j_, {}).get("status") not in ("NEEDS_REVIEW", "REJECTED")]
                    detected = (f["enclosed_hole_excess_px"] - pc["enclosed_hole_excess_px"] >= HOLE_MIN
                                or f["diag_excess"]["boundary_fill_excess"] - pc["diag_excess"]["boundary_fill_excess"] > V2.TH["boundary_fill_excess"]
                                or bool(newj))
                if cid == "CTRL_test_asset_path_copy":
                    gt[cid] = {"expected": "PATH_CONTROL", "status": r["status"], "joints": f["joints"], "diag_excess": f["diag_excess"],
                               "enclosed_hole_excess_px": f["enclosed_hole_excess_px"], "outcome": "N/A (reference for the test-asset fixtures)",
                               "ground_truth": r.get("ground_truth"), "frame_png": f["frame_png"]}
                    continue
                exp = r.get("expect")
                if cid in GT_CORRECTED:
                    exp = GT_CORRECTED[cid][0]
                    r["ground_truth"] = (r.get("ground_truth") or "") + " | CORRECTED: " + GT_CORRECTED[cid][1]
                gt[cid] = {"expected": exp, "metric": m, "ground_truth": r.get("ground_truth"), "status": r["status"], "gap": r["gap_status"],
                           "exposure": r["exposure_status"], "tear": r["tear_status"], "detected": detected,
                           "outcome": ("TP" if detected else "FN") if exp == "DETECT" else ("FP" if detected else "TN"),
                           "joints": f["joints"], "diag_excess": f["diag_excess"], "enclosed_hole_excess_px": f["enclosed_hole_excess_px"],
                           "rec_unexpected_roi_excess": f["rec_unexpected_roi_excess"],
                           "tears": {k: v for k, v in f["tears"].items() if v["branch_excess"] > 0},
                           "frame_png": f["frame_png"]}
        doc["ground_truth"] = gt
        doc["ground_truth_summary"] = {o: sum(1 for v in gt.values() if v["outcome"] == o) for o in ("TP", "TN", "FP", "FN")}
        for v in gt.values():
            if "enclosed_hole_excess_px" not in v:
                pass
        out = a.out / "visual_validation_v3.json"
        out.write_text(json.dumps(doc, indent=1) + "\n")
        print(json.dumps(doc["ground_truth_summary"]), {k: (v["outcome"], v["status"], v.get("tear")) for k, v in gt.items()})
        for cid in GOLDEN:
            if cid in doc["clips"]:
                r = doc["clips"][cid]
                print(cid, r["status"], r["gap_status"], r["exposure_status"], r["tear_status"], r["counts"], r["max"], r["coverage"]["visual_samples"])
        return
    reg = {e["animation_id"]: e for e in json.loads(REG3.read_text())["animations"]}
    si, sn = (int(x) for x in a.shard.split("/"))
    jobs = []
    if si == 0:
        ta = make_test_assets(a.out / "test_assets")
        jobs += fixtures(rig, ta) + envelope_jobs(rig)
    if not a.fixtures_only:
        cl = [c for c in a.clips.split(",") if c]
        jobs += [{"id": c, "clip_path": reg[c]["source_clip"]} for c in cl[si::sn]]
    rep = run(jobs, a.out)
    for j in jobs:
        if "expect" in j:
            rep["clips"][j["id"]].update({"expect": j["expect"], "fixture_metric": j["metric"], "ground_truth": j["ground_truth"]})
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / f"visual_v3.shard{si}.json").write_text(json.dumps(rep, indent=1) + "\n")
    print("shard", si, "clips", list(rep["clips"])[:40])


if __name__ == "__main__":
    main()
