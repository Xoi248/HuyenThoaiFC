#!/usr/bin/env python3
"""Module 08.3 - Visual Validator completion (spec s38-s42).

Unchanged: every visual_metrics_v2 / v3 / v3.1 metric, threshold and the 08.2 ground-truth records (visual_v3/visual_validation_v3.json).
New: line-art integrity metric lineart_v1 (lineart_v1.py) evaluated on the SAME Godot renders (group passes + full pass).

  python3 visual_validator_083.py render   new fixtures (test-only assets) + fresh holdout fixtures (seed 8302) + the refined sprint
                                           -> tests/animation/results/visual_v3_3/ (Godot frame_render, same renderer / camera as 08.2)
  python3 visual_validator_083.py merge    08.2 renders of the 5 unchanged Golden clips + 08.2 fixtures, new renders; lineart_v1 on every
                                           frame; ground truth (old 13 + new + holdout, holdout reported separately)
                                           -> tests/animation/results/visual_v3_3/visual_validation_v3.json
Ground truth of every new TEST-ASSET fixture is decided by CONSTRUCTION + VISIBILITY, never by the validator: a defect fixture whose
modified texture pixels change the full render (differential vs the byte-copy control, > 20 px) is a visible defect (DETECT);
if the change is not visible (occluded) the expected result is CLEAN. Fixture ids are never read by the decision code.
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter
from scipy import ndimage

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import anim_core as A  # noqa: E402
import lineart_v1 as LA  # noqa: E402
import visual_validator as V1  # noqa: E402
import visual_validator_v2 as V2  # noqa: E402
import visual_validator_v3 as V3  # noqa: E402

OUT = ROOT / "tests/animation/results/visual_v3_3"
OLD = ROOT / "tests/animation/results/visual_v3"
BASE = ROOT / "assets/characters/base/parts_completed_v2"
# production texture of each skinned part (mesh_definition_v1_3.json texture_path) - the override key is the production FILE NAME
PROD_TEX = {"arm_near.png": "parts_completed_v2/arm_near.png", "arm_far.png": "parts_completed_v2/arm_far.png", "torso.png": "parts_completed_v2/torso.png",
            "pelvis.png": "parts_completed_v2/pelvis.png", "leg_far.png": "parts_completed_v2/leg_far.png",
            "leg_near_v3.png": "parts_completed_v3/leg_near_v3.png", "neck_v3.png": "parts_completed_v3/neck_v3.png"}
RUN_MIN_DIFF = 12      # px: new uncovered boundary run vs the per-part byte-copy control (fixed before the fixtures were evaluated; copy vs copy = 0)
HOLDOUT_SEED = 8302
HOLDOUT2_SEED = 8305      # second fresh holdout, created during the (rejected) line-alpha tuning attempt; evaluated with the final rule
SKIN = (236, 190, 160)


def _load(name):
    return np.array(Image.open(ROOT / "assets/characters/base" / PROD_TEX[name]).convert("RGBA"))


def _lum(a):
    return 0.299 * a[..., 0] + 0.587 * a[..., 1] + 0.114 * a[..., 2]


def _outline(a):
    return (_lum(a) < 90) & (a[..., 3] > 128)


def _save(a, out: Path, name: str) -> str:
    out.mkdir(parents=True, exist_ok=True)
    Image.fromarray(a.astype(np.uint8)).save(out / name)
    return str(out / name)


def erase_segment(a, cx, cy, half):
    """outline pixels inside a box around (cx, cy) recoloured with the local fill colour (missing line-art segment)"""
    a = a.copy()
    ol = _outline(a)
    box = np.zeros_like(ol)
    box[max(0, cy - half):cy + half, max(0, cx - half):cx + half] = True
    sel = ol & box
    fill = a[(~ol) & (a[..., 3] > 200)]
    col = np.median(fill[:, :3], axis=0) if len(fill) else np.array(SKIN)
    a[sel, 0:3] = col
    return a, int(sel.sum())


def outline_points(a):
    ys, xs = np.nonzero(_outline(a))
    return list(zip(xs.tolist(), ys.tolist()))


def thin_outline(a):
    """thinner stroke: outline pixels with a fill (non-outline opaque) neighbour within 2 px take the fill colour; the outer 1-2 px stay"""
    a = a.copy()
    ol = _outline(a)
    fillm = (~ol) & (a[..., 3] > 200)
    near_fill = ndimage.binary_dilation(fillm, iterations=2)
    sel = ol & near_fill
    col = np.median(a[fillm][:, :3], axis=0)
    a[sel, 0:3] = col
    return a, int(sel.sum())


def antialias(a, sigma=1.0):
    im = Image.fromarray(a.astype(np.uint8))
    rgb = np.array(im.convert("RGB").filter(ImageFilter.GaussianBlur(sigma)))
    b = a.copy()
    op = a[..., 3] > 0
    b[op, 0:3] = rgb[op]
    return b, int(op.sum())


def shading(a):
    b = a.copy().astype(np.float64)
    ys, xs = np.nonzero(a[..., 3] > 200)
    y0, y1 = ys.min(), ys.max()
    g = 0.78 + 0.22 * (np.arange(a.shape[0]) - y0) / max(1, y1 - y0)
    g = np.clip(g, 0.78, 1.0)[:, None]
    fill = (~_outline(a)) & (a[..., 3] > 200)
    for c in range(3):
        ch = b[..., c]
        ch[fill] = (ch * g)[fill]
    return b, int(fill.sum())


def internal_line(a):
    b = a.copy()
    ys, xs = np.nonzero(a[..., 3] > 250)
    cy, cx = int(ys.mean()), int(xs.mean())
    for dx in range(-60, 61):
        for w in range(-1, 2):
            y, x = cy + dx // 3 + w, cx + dx
            if 0 <= y < b.shape[0] and 0 <= x < b.shape[1] and b[y, x, 3] > 250:
                b[y, x, 0:3] = (30, 25, 25)
    return b, 363


def make_assets(out: Path) -> dict:
    """the NEW fixture assets (test-only, never production) + byte copies used as the differential control"""
    A_ = {}
    leg = _load("leg_near_v3.png")
    pts = [p for p in outline_points(leg) if 140 < p[1] < 230]
    px, py = sorted(pts, key=lambda p: -p[0])[len(pts) // 4]
    seg, n = erase_segment(leg, px, py, 12)
    A_["GT_lineart_segment_missing"] = ({"leg_near_v3.png": _save(seg, out, "leg_near_segment.png")}, n,
                                        "missing line-art SEGMENT (~24 px box) on the near shin outline")
    arm = _load("arm_near.png")
    th, n = thin_outline(arm)
    A_["CTRL_lineart_thinner"] = ({"arm_near.png": _save(th, out, "arm_near_thin.png")}, n, "thinner near-arm outline (outer 1-2 px kept): valid")
    aa, n = antialias(arm, 1.2)
    A_["CTRL_lineart_antialiased"] = ({"arm_near.png": _save(aa, out, "arm_near_aa.png")}, n, "softer (anti-aliased, blur 1.2 px) near-arm outline: valid")
    tor = _load("torso.png")
    sh, n = shading(tor)
    A_["CTRL_natural_shading"] = ({"torso.png": _save(sh, out, "torso_shading.png")}, n, "natural shading gradient on the torso fill: valid")
    armf = _load("arm_far.png")
    ptsf = outline_points(armf)
    top = min(p[1] for p in ptsf)
    cand = [p for p in ptsf if p[1] < top + 40]
    ox, oy = cand[len(cand) // 2]
    occ, n = erase_segment(armf, ox, oy, 14)
    A_["CTRL_lineart_occluded_missing"] = ({"arm_far.png": _save(occ, out, "arm_far_occluded_segment.png")}, n,
                                           "missing outline segment at the TOP of the far upper arm (behind the torso at rest)")
    il, n = internal_line(tor)
    A_["GT_exposed_internal_outline"] = ({"torso.png": _save(il, out, "torso_internal_line.png")}, n,
                                         "dark internal line across the torso fill (exposed internal outline)")
    # copies (control)
    A_["_copies"] = {k: _save(_load(k), out, "copy_" + k) for k in PROD_TEX}
    return A_


def make_holdout(out: Path, seed: int = HOLDOUT_SEED, prefix: str = "HO_") -> dict:
    rnd = random.Random(seed)
    H = {}
    parts = ["leg_far.png", "arm_far.png", "torso.png", "leg_near_v3.png", "pelvis.png"]
    for i in range(2):
        part = rnd.choice(parts)
        a = _load(part)
        pts = outline_points(a)
        px, py = pts[rnd.randrange(len(pts))]
        half = rnd.randint(10, 22)
        b, n = erase_segment(a, px, py, half)
        H[f"{prefix}missing_segment_{i}"] = ({part: _save(b, out, f"ho_missing_{i}_{part}")}, n, f"holdout: missing outline box {2 * half} px on {part} at ({px},{py})", "defect")
    part = rnd.choice(parts)
    b, n = thin_outline(_load(part))
    H[f"{prefix}thin"] = ({part: _save(b, out, f"ho_thin_{part}")}, n, f"holdout: thinner outline on {part}", "valid")
    part = rnd.choice(parts)
    b, n = antialias(_load(part), rnd.uniform(0.8, 1.5))
    H[f"{prefix}antialias"] = ({part: _save(b, out, f"ho_aa_{part}")}, n, f"holdout: anti-aliased outline on {part}", "valid")
    return H


def jobs(rig) -> tuple:
    assets = make_assets(OUT / "test_assets")
    hold = make_holdout(OUT / "holdout_assets")
    J = []
    cp = assets.pop("_copies")
    for k, v in cp.items():                 # one control per overridden texture: same override path / filtering as the fixtures using it
        J.append({"id": "COPY_" + k.replace(".png", ""), "pose": {}, "pos": {}, "expect": "PATH_CONTROL", "metric": "all", "joint": None,
                  "ground_truth": f"byte copy of the production {k} through the override path (differential control)", "tex": {k: v},
                  "diag_tex": {k: V3.categorize(Path(v), Path(v).with_name("diag_" + Path(v).name))}})
    for fid, (tex, n, gt) in assets.items():
        J.append({"id": fid, "tex_key": next(iter(tex)), "pose": {}, "pos": {}, "expect": "BY_VISIBILITY" if fid.startswith("GT_") or "occluded" in fid else "CLEAN",
                  "construction": "defect" if (fid.startswith("GT_") or "occluded" in fid) else "valid", "metric": "lineart", "joint": None,
                  "ground_truth": gt, "modified_px": n, "tex": tex,
                  "diag_tex": {k: V3.categorize(Path(v), Path(v).with_name("diag_" + Path(v).name)) for k, v in tex.items()}})
    rest = ({}, {})
    rot = {b: rig.anat_to_raw(b, v) for b, v in {"forearm_near": 45, "shin_near": 35, "thigh_near": -15, "upper_arm_near": 10}.items()}
    J.append({"id": "CTRL_deformed_valid_083", "pose": rot, "pos": {}, "expect": "CLEAN", "construction": "valid", "metric": "all", "joint": None,
              "ground_truth": "moderate production deformation (elbow 45, knee 35, hip -15): valid"})
    for fid, (tex, n, gt, kind) in hold.items():
        J.append({"id": fid, "tex_key": next(iter(tex)), "pose": {}, "pos": {}, "expect": "BY_VISIBILITY" if kind == "defect" else "CLEAN", "construction": kind,
                  "metric": "lineart", "joint": None, "holdout": True, "ground_truth": gt, "modified_px": n, "tex": tex,
                  "diag_tex": {k: V3.categorize(Path(v), Path(v).with_name("diag_" + Path(v).name)) for k, v in tex.items()}})
    return J


def render_holdout2() -> None:
    rig = A.Rig()
    hold = make_holdout(OUT / "holdout2_assets", HOLDOUT2_SEED, "HO2_")
    J = []
    keys = sorted({next(iter(t)) for t, *_ in hold.values()})
    for k in keys:
        v = str(OUT / "test_assets" / ("copy_" + k))
        J.append({"id": "COPY_" + k.replace(".png", ""), "pose": {}, "pos": {}, "expect": "PATH_CONTROL", "metric": "all", "joint": None,
                  "ground_truth": f"byte copy of the production {k} (differential control)", "tex": {k: v},
                  "diag_tex": {k: V3.categorize(Path(v), Path(v).with_name("diag_" + Path(v).name))}})
    for fid, (tex, n, gt, kind) in hold.items():
        J.append({"id": fid, "tex_key": next(iter(tex)), "pose": {}, "pos": {}, "expect": "BY_VISIBILITY" if kind == "defect" else "CLEAN",
                  "construction": kind, "metric": "lineart", "joint": None, "holdout": True, "holdout_set": 2, "ground_truth": gt, "modified_px": n,
                  "tex": tex, "diag_tex": {k: V3.categorize(Path(v), Path(v).with_name("diag_" + Path(v).name)) for k, v in tex.items()}})
    FO = OUT / "holdout2"
    rep = V3.run(J, FO)
    for j in J:
        if "expect" in j:
            rep["clips"][j["id"]].update({k: j[k] for k in ("expect", "ground_truth", "construction", "modified_px", "holdout", "holdout_set", "tex_key") if k in j})
    FO.mkdir(parents=True, exist_ok=True)
    (FO / "visual_v3_3.holdout2.json").write_text(json.dumps(rep, indent=1) + "\n")
    print("rendered holdout 2", list(rep["clips"]))


def render(clips: list) -> None:
    rig = A.Rig()
    reg = {e["animation_id"]: e for e in json.loads(V3.REG3.read_text())["animations"]}
    if clips:                                 # clip renders (sprint) -> OUT / frames, shard file visual_v3_3.shard.json
        J = [{"id": c, "clip_path": reg[c]["source_clip"]} for c in clips]
        rep = V3.run(J, OUT)
        (OUT / "visual_v3_3.shard.json").write_text(json.dumps(rep, indent=1) + "\n")
        print("rendered clips", list(rep["clips"]))
        return
    J = jobs(rig)                             # fixtures -> OUT / fixtures / frames
    FO = OUT / "fixtures"
    rep = V3.run(J, FO)
    for j in J:
        if "expect" in j:
            rep["clips"][j["id"]].update({k: j[k] for k in ("expect", "ground_truth", "construction", "modified_px", "holdout", "tex_key") if k in j})
    FO.mkdir(parents=True, exist_ok=True)
    (FO / "visual_v3_3.fixtures.json").write_text(json.dumps(rep, indent=1) + "\n")
    print("rendered fixtures", list(rep["clips"]))


def _visible_change(fd: Path, name: str, ctrl: str) -> int:
    a = np.asarray(Image.open(fd / f"{name}__full.png").convert("RGBA")).astype(np.int32)
    b = np.asarray(Image.open(fd / f"{ctrl}__full.png").convert("RGBA")).astype(np.int32)
    return int((np.abs(a - b).sum(-1) > 30).sum())


def _prep(doc: dict, fd: Path, env: dict) -> None:
    """08.2 merge-time v3.1 hole metric + finalize (functions unchanged) on a new render batch"""
    rest_h = V3.holes_groups(fd, "rest")
    for cid, r in doc["clips"].items():
        r["frames_dir"] = str(fd.relative_to(ROOT))
        for f in r["frames"]:
            hg = V3.holes_groups(fd, f["frame_png"][:-6])
            f["enclosed_hole_v3_0_full_render_px"] = f["enclosed_hole_excess_px"]
            f["enclosed_hole_excess_px"] = max(0, max(hg[g] - rest_h[g] for g in hg))
            gst = max([v["status"] for v in f["joints"].values()] or ["PASS"], key=V1.ORDER.index)
            if not (V1.SIL[0] <= f["opaque_ratio"] <= V1.SIL[1]) and V1.ORDER.index(gst) < 2:
                gst = "NEEDS_REVIEW"
            if f["enclosed_hole_excess_px"] >= V3.HOLE_MIN and V1.ORDER.index(gst) < 2:
                gst = "NEEDS_REVIEW"
            f["gap_status"] = gst
    V3.finalize(doc, env)


def _new_uncovered_run(fd: Path, name: str, ctrl: str) -> int:
    """fixed-pose differential: largest run of boundary pixels uncovered in the fixture render and NOT in the control render"""
    best = 0
    for g in LA.GROUPS:
        a, b = fd / f"{name}__{g}.png", fd / f"{ctrl}__{g}.png"
        if not a.exists():
            continue
        ua = _uncovered_mask(a, fd / f"{name}__full.png")
        ub = ndimage.binary_dilation(_uncovered_mask(b, fd / f"{ctrl}__full.png"), iterations=1)
        lab, n = ndimage.label(ua & ~ub, structure=np.ones((3, 3)))
        if n:
            best = max(best, int(np.bincount(lab.ravel())[1:].max()))
    return best


def _uncovered_mask(group_png: Path, full_png: Path):
    g = LA._rgba(group_png)
    f = LA._rgba(full_png)
    op = g[..., 3] > 128
    b = op & ~ndimage.binary_erosion(op, structure=np.array([[0, 1, 0], [1, 1, 1], [0, 1, 0]]))
    lum = 0.299 * g[..., 0] + 0.587 * g[..., 1] + 0.114 * g[..., 2]
    line = ndimage.binary_dilation((lum < LA.DARK) & (g[..., 3] > LA.LINE_ALPHA), structure=LA._disk(LA.DIL))
    vis = (f[..., 3] > 128) & (np.abs(f[..., :3] - g[..., :3]).sum(-1) < LA.VIS_TOL)
    return b & ~line & vis


def merge() -> dict:
    old = json.loads((OLD / "visual_validation_v3.json").read_text())
    clips_new = json.loads((OUT / "visual_v3_3.shard.json").read_text())
    fx = json.loads((OUT / "fixtures/visual_v3_3.fixtures.json").read_text())
    h2p = OUT / "holdout2/visual_v3_3.holdout2.json"
    h2 = json.loads(h2p.read_text()) if h2p.exists() else None
    if h2 is not None:
        h2["clips"] = {("COPY2_" + k[5:] if k.startswith("COPY_") else k): v for k, v in h2["clips"].items()}
    clips_new["clips"] = {k: v for k, v in clips_new["clips"].items() if not k.startswith(("GT_", "CTRL_", "HO_", "COPY_"))}
    env = old["tear_envelope_static"]
    _prep(clips_new, OUT / "frames", env)
    _prep(fx, OUT / "fixtures/frames", env)
    if h2 is not None:
        _prep(h2, OUT / "holdout2/frames", env)
    doc = {"metric_version": old["metric_version"] + " + lineart_v1 (Module 08.3)", "thresholds": dict(old["thresholds"], lineart_run_min_px=LA.RUN_MIN,
           lineart_dark_luma=LA.DARK, lineart_dilation_px=LA.DIL, lineart_fixture_differential_run_min_px=RUN_MIN_DIFF), "tear_envelope_static": env,
           "clips": {}, "sources": {}}
    for cid, r in old["clips"].items():
        if cid == "sprint":
            continue                                  # refined in 08.3: re-rendered
        doc["clips"][cid] = r
        doc["sources"][cid] = "08.2 render (clip bytes unchanged)" if not cid.startswith(("GT_", "CTRL_")) else "08.2 fixture render"
    for src in (clips_new, fx) + ((h2,) if h2 is not None else ()):
        for cid, r in src["clips"].items():
            doc["clips"][cid] = r
            doc["sources"][cid] = "08.3 render"
    rests = {}
    for cid, r in doc["clips"].items():
        fd = ROOT / r["frames_dir"]
        if str(fd) not in rests:
            rests[str(fd)] = LA.frame_metric(fd, "rest")
        rest = rests[str(fd)]
        for f in r["frames"]:
            m = LA.frame_metric(fd, f["frame_png"][:-6])
            dec = LA.decide(m, rest)
            f["lineart"] = {"status": dec["status"], "largest_run_excess_px": dec["largest_run_excess_px"], "worst_group": dec["worst_group"],
                            "worst_bbox": dec["worst_bbox"], "uncovered_excess_px": {g: m[g]["uncovered_px"] - rest[g]["uncovered_px"] for g in m}}
            f["status_v3_1"] = f["status"]
            f["status"] = max(f["status"], dec["status"], key=V1.ORDER.index)
        r["lineart_status"] = max((f["lineart"]["status"] for f in r["frames"]), key=V1.ORDER.index)
        r["status_v3_1"] = r.get("status")
        r["status"] = max((f["status"] for f in r["frames"]), key=V1.ORDER.index)
        r["counts"] = {s: sum(f["status"] == s for f in r["frames"]) for s in V1.ORDER}
        r["lineart_max_run_excess_px"] = max(max(f["lineart"]["largest_run_excess_px"].values() or [0]) for f in r["frames"])
    gt = {}
    old_gt = old["ground_truth"]
    pc_old = doc["clips"]["CTRL_test_asset_path_copy"]["frames"][0]
    fd_old = ROOT / doc["clips"]["CTRL_test_asset_path_copy"]["frames_dir"]
    for cid, v in old_gt.items():
        if v["expected"] == "PATH_CONTROL":
            continue
        f = doc["clips"][cid]["frames"][0]
        la_prod = f["lineart"]["status"] == "NEEDS_REVIEW"
        la_diff = _new_uncovered_run(fd_old, f["frame_png"][:-6], pc_old["frame_png"][:-6]) if cid.endswith("_test_asset") else None
        la_det = (la_diff >= RUN_MIN_DIFF) if la_diff is not None else la_prod
        det = bool(v["detected"]) or la_det
        exp = v["expected"]
        gt[cid] = {"set": "08.2 ground truth (unchanged record)", "expected": exp, "ground_truth": v["ground_truth"], "detected_08_2": v["detected"],
                   "outcome_08_2": v["outcome"], "lineart_v1_production_rule": la_prod, "lineart_v1_fixture_differential_px": la_diff,
                   "lineart_v1_detected": la_det, "detected": det,
                   "outcome": ("TP" if det else "FN") if exp == "DETECT" else ("FP" if det else "TN"), "frame_png": v["frame_png"]}
    def fixture_gt(fxd: dict, fdn: Path, set_label_new: str, set_label_ho: str) -> None:
        ctrls = {cid: r for cid, r in fxd["clips"].items() if cid.startswith("COPY")}
        for cid, r in fxd["clips"].items():
            if cid.startswith("COPY") or cid == "rest":
                continue
            f = r["frames"][0]
            ctrl = [v for k, v in ctrls.items() if r.get("tex_key") and k.endswith(r["tex_key"].replace(".png", ""))]
            ctrl = ctrl[0] if ctrl else None
            is_asset = ctrl is not None
            cf = ctrl["frames"][0] if is_asset else None
            vis = _visible_change(fdn, f["frame_png"][:-6], cf["frame_png"][:-6]) if is_asset else None
            exp = ("DETECT" if vis is not None and vis > 20 else "CLEAN") if r["expect"] == "BY_VISIBILITY" else "CLEAN"
            la_prod = f["lineart"]["status"] == "NEEDS_REVIEW"
            la_diff = _new_uncovered_run(fdn, f["frame_png"][:-6], cf["frame_png"][:-6]) if is_asset else None
            la_det = (la_diff >= RUN_MIN_DIFF) if is_asset else la_prod
            other = [j_ for j_, v in f["joints"].items() if v["status"] in ("NEEDS_REVIEW", "REJECTED")
                     and (not is_asset or cf["joints"].get(j_, {}).get("status") not in ("NEEDS_REVIEW", "REJECTED"))]
            hole = (f["enclosed_hole_excess_px"] - (cf["enclosed_hole_excess_px"] if is_asset else 0)) >= V3.HOLE_MIN
            expo = f["exposure_status"] in ("NEEDS_REVIEW", "REJECTED") and (not is_asset or cf["exposure_status"] not in ("NEEDS_REVIEW", "REJECTED"))
            det = la_det or bool(other) or hole or expo
            io = (f["diag_excess"]["interior_outline_excess"] - cf["diag_excess"]["interior_outline_excess"]) if is_asset else f["diag_excess"]["interior_outline_excess"]
            gt[cid] = {"set": set_label_ho if r.get("holdout") else set_label_new,
                       "expected": exp, "expected_rule": "construction + visibility (full render vs the byte-copy control of the same texture, > 20 px changed)",
                       "visible_changed_px": vis, "ground_truth": r["ground_truth"], "detected": det,
                       "detected_by": {"lineart_v1_fixture_differential": la_det, "lineart_v1_differential_run_px": la_diff,
                                       "lineart_v1_production_rule": la_prod, "gap_joints": other, "enclosed_hole": hole, "exposure": expo},
                       "interior_outline_excess_vs_control_px (reported only)": io,
                       "outcome": ("TP" if det else "FN") if exp == "DETECT" else ("FP" if det else "TN"), "frame_png": f["frame_png"]}
    fixture_gt(fx, OUT / "fixtures/frames", "08.3 new fixture", "08.3 holdout #1 (seed %d, never used for tuning)" % HOLDOUT_SEED)
    if h2 is not None:
        fixture_gt(h2, OUT / "holdout2/frames", "08.3 holdout #2", "08.3 holdout #2 (seed %d, never used for tuning)" % HOLDOUT2_SEED)
    doc["ground_truth"] = gt

    def summ(sel):
        return {o: sum(1 for k, v in gt.items() if sel(k, v) and v["outcome"] == o) for o in ("TP", "TN", "FP", "FN")}
    doc["ground_truth_summary"] = {
        "08_2_set_with_lineart_v1": summ(lambda k, v: v["set"].startswith("08.2")),
        "08_2_set_as_recorded_in_08_2": {o: sum(1 for v in old_gt.values() if v.get("outcome") == o) for o in ("TP", "TN", "FP", "FN")},
        "new_fixtures_08_3": summ(lambda k, v: v["set"] == "08.3 new fixture"),
        "holdout_1_08_3": summ(lambda k, v: v["set"].startswith("08.3 holdout #1")),
        "holdout_2_08_3": summ(lambda k, v: v["set"].startswith("08.3 holdout #2")),
        "all_except_holdouts": summ(lambda k, v: not v["set"].startswith("08.3 holdout"))}
    (OUT / "visual_validation_v3.json").write_text(json.dumps(doc, indent=1) + "\n")
    print(json.dumps(doc["ground_truth_summary"]))
    for k, v in gt.items():
        print(f"{k:36s} exp {v['expected']:7s} {v['outcome']}  vis={v.get('visible_changed_px')} by={v.get('detected_by', v.get('lineart_v1_detected'))}")
    for cid in ("idle", "walk", "run", "sprint", "short_pass", "normal_shot"):
        r = doc["clips"][cid]
        print(cid, r["status"], "lineart", r["lineart_status"], r["counts"], "lineart max run excess", r["lineart_max_run_excess_px"])
    return doc


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["render", "merge", "holdout2"])
    ap.add_argument("--clips", default="", help="clips to render (empty = the fixtures)")
    a = ap.parse_args()
    if a.cmd == "holdout2":
        render_holdout2()
    elif a.cmd == "render":
        render([c for c in a.clips.split(",") if c])
    else:
        merge()
    return 0


if __name__ == "__main__":
    sys.exit(main())
