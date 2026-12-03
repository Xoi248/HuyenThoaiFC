#!/usr/bin/env python3
"""Module 08.1E - visual validator v2: Module 08 gap metric (unchanged, imported from visual_validator.py) + the two checks that were
NOT_INTEGRATED in Module 08, measured on a DIAGNOSTIC TEXTURE PASS (frame_render.gd `diag_textures`): every production texture is replaced,
for that render only, by a same-size category image (production files are never written):
    white   ordinary opaque texel               green   dark line-art texel (luma < 80, alpha > 128)
    blue    reconstruction EXPECTED to show       magenta reconstruction NOT expected to show
            (neck_v3: pose_needed_mask; leg_near_v3: hip_extension_mask U transition_mask)
            (reconstruction_mask minus the expected region; masks: assets/characters/base/reconstruction_masks_v4/neck, _v3/leg_near)
Metrics per sample (pixel classes of the composited render, NEAREST filtering, alpha > 200):
    rec_unexpected_px        magenta pixels visible              -> hidden reconstruction visibility (unexpected)
    rec_expected_px          blue pixels visible (reported; legitimate exposure when the joint moves)
    interior_outline_px      green pixels >= 4 px inside the silhouette -> hidden contour / unexpected dark outline exposure
    boundary_fill_px         silhouette-boundary pixels that are NOT line art -> missing outline / internal cap / cut edge exposure
  each reported as EXCESS over the same render of the accepted rest pose.
Thresholds (metric version visual_metrics_v2, fixed BEFORE the library run, not tuned on it):
    PASS          rec_unexpected excess <= 25 px, interior_outline excess <= 150 px, boundary_fill excess <= 150 px
    NEEDS_REVIEW  above any of those
    REJECTED      rec_unexpected excess > 400 px or boundary_fill excess > 1500 px
Sampling (FULL): 10 Hz frames + every contact acquisition / release instant + ball / gameplay events + phase
starts + loop seam (0 and d - 1/120 s); the report lists the sample count, the largest unsampled interval and the selection method.
  python3 visual_validator_v2.py --clips all|id,.. [--registry ...] [--out ...] [--fixtures] [--level FULL|BATCH]"""
from __future__ import annotations

import argparse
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

REG2 = ROOT / "assets/animations/registry/football_animation_registry_v2.json"
TEX = {"head.png": "parts_completed_v2", "boot_near.png": "parts_completed_v2", "boot_far.png": "parts_completed_v2", "neck_v3.png": "parts_completed_v3",
       "torso.png": "parts_completed_v2", "arm_near.png": "parts_completed_v2", "arm_far.png": "parts_completed_v2", "pelvis.png": "parts_completed_v2",
       "leg_near_v3.png": "parts_completed_v3", "leg_far.png": "parts_completed_v2"}
MASKS = {"neck_v3.png": ("reconstruction_masks_v4/neck/reconstruction_mask.png", ["reconstruction_masks_v4/neck/pose_needed_mask.png"]),
         "leg_near_v3.png": ("reconstruction_masks_v3/leg_near/reconstruction_mask.png",
                             ["reconstruction_masks_v3/leg_near/hip_extension_mask.png", "reconstruction_masks_v3/leg_near/transition_mask.png"])}
COL = {"white": (255, 255, 255), "green": (0, 255, 0), "blue": (0, 0, 255), "magenta": (255, 0, 255)}
TH = {"rec_unexpected_excess": 25, "interior_outline_excess": 150, "boundary_fill_excess": 150, "reject_rec_unexpected": 400, "reject_boundary_fill": 1500}
METRIC_VERSION = "visual_metrics_v2 (Module 08.1)"


def build_diag(out: Path) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    base = ROOT / "assets/characters/base"
    dm, stats = {}, {}
    for name, sub in TEX.items():
        a = np.array(Image.open(base / sub / name).convert("RGBA")).astype(np.int32)
        alpha = a[..., 3]
        luma = 0.299 * a[..., 0] + 0.587 * a[..., 1] + 0.114 * a[..., 2]
        img = np.zeros_like(a)
        img[..., :3] = 255
        line = (luma < 80) & (alpha > 128)
        img[line, 0], img[line, 1], img[line, 2] = 0, 255, 0
        nrec = nexp = 0
        if name in MASKS:
            rec = np.array(Image.open(base / MASKS[name][0]).convert("L")) > 127
            exp = np.zeros_like(rec)
            for m in MASKS[name][1]:
                exp |= np.array(Image.open(base / m).convert("L")) > 127
            unexp = rec & ~exp & (alpha > 0)
            ex = rec & exp & (alpha > 0)
            img[ex, 0], img[ex, 1], img[ex, 2] = COL["blue"]
            img[unexp, 0], img[unexp, 1], img[unexp, 2] = COL["magenta"]
            nrec, nexp = int(unexp.sum()), int(ex.sum())
        img[..., 3] = alpha
        p = out / f"diag_{name}"
        Image.fromarray(img.astype(np.uint8), "RGBA").save(p)
        dm[name] = str(p)
        stats[name] = {"line_art_texels": int(line.sum()), "reconstruction_unexpected_texels": nrec, "reconstruction_expected_texels": nexp}
    return {"map": dm, "stats": stats}


def diag_metrics(path: Path) -> dict:
    a = np.array(Image.open(path).convert("RGBA")).astype(np.int32)
    op = a[..., 3] > 200
    cls = {}
    for k, c in COL.items():
        d = np.abs(a[..., 0] - c[0]) + np.abs(a[..., 1] - c[1]) + np.abs(a[..., 2] - c[2])
        cls[k] = op & (d < 90)
    solid = a[..., 3] > 32
    inner = ndimage.binary_erosion(solid, iterations=4)
    edge = solid & ~ndimage.binary_erosion(solid, iterations=1)
    return {"rec_unexpected_px": int(cls["magenta"].sum()), "rec_expected_px": int(cls["blue"].sum()),
            "interior_outline_px": int((cls["green"] & inner).sum()), "boundary_fill_px": int((edge & ~cls["green"] & op).sum()),
            "opaque_px": int(op.sum())}


def sample_times_full(clip: dict) -> tuple:
    d = clip["duration_seconds"]
    loop = clip["loop_mode"] == "loop"
    ts = {round(k / 10.0, 6) for k in range(int(d * 10) + 1)}
    why = {t: "frame_10hz" for t in ts}
    for c in clip["metadata"].get("contacts", []):
        for e, tb in (("acquisition", c["from"]), ("release", c["to"])):
            for dt in (0.0,):
                t = round(min(max(tb + dt, 0.0), d), 6)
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
    ts = sorted(t for t in ts if t <= d + 1e-9)
    gaps = [b - a for a, b in zip(ts, ts[1:])]
    return ts, why, (max(gaps) if gaps else 0.0)


def classify2(m: dict, rest: dict) -> tuple:
    ex = {"rec_unexpected_excess": m["rec_unexpected_px"] - rest["rec_unexpected_px"],
          "interior_outline_excess": m["interior_outline_px"] - rest["interior_outline_px"],
          "boundary_fill_excess": m["boundary_fill_px"] - rest["boundary_fill_px"]}
    if ex["rec_unexpected_excess"] > TH["reject_rec_unexpected"] or ex["boundary_fill_excess"] > TH["reject_boundary_fill"]:
        return "REJECTED", ex
    if any(ex[k] > TH[k] for k in ("rec_unexpected_excess", "interior_outline_excess", "boundary_fill_excess")):
        return "NEEDS_REVIEW", ex
    return "PASS", ex


def run(jobs: list, out: Path, level: str = "FULL") -> dict:
    rig = A.Rig()
    env = V1.envelope()
    diag = build_diag(out / "diag_textures")
    views = V1._views("rest", {"pose": {}, "pos": {}}) + [{"name": "rest__diag", "w": V1.VW, "h": V1.VH, "bg": None,
                                                          "chars": [{"pose": {}, "pos": {}, "x": V1.OX, "y": V1.OY, "scale": V1.SC, "diag_textures": diag["map"]}]}]
    plan, cover = [], {}
    for j in jobs:
        if "clip_path" in j:
            c = A.load(ROOT / j["clip_path"])
            ts, why, gap = sample_times_full(c)
            cover[j["id"]] = {"duration_s": c["duration_seconds"], "visual_samples": len(ts), "largest_unsampled_interval_s": round(gap, 4),
                              "contact_boundary_samples": sum(1 for t in ts if why[t].startswith("contact")), "loop": c["loop_mode"] == "loop",
                              "method": "10 Hz frames + contact edges + events + phase starts + loop seam"}
            for k, t in enumerate(ts):
                name = f"{j['id']}__{k:03d}"
                ch = {"clip": R.res(j["clip_path"]), "t0": t}
                views += V1._views(name, ch) + [{"name": f"{name}__diag", "w": V1.VW, "h": V1.VH, "bg": None,
                                                 "chars": [dict(ch, x=V1.OX, y=V1.OY, scale=V1.SC, diag_textures=diag["map"])]}]
                ev = A.evaluate(c, t)
                plan.append((j["id"], name, t, why[t], ev["rotation_delta_degrees"], {k2: tuple(v) for k2, v in ev["position_delta_px"].items()}))
        else:
            name = f"{j['id']}__000"
            ch = {"pose": j["pose"], "pos": j.get("pos", {})}
            views += V1._views(name, ch) + [{"name": f"{name}__diag", "w": V1.VW, "h": V1.VH, "bg": None,
                                             "chars": [dict(ch, x=V1.OX, y=V1.OY, scale=V1.SC, diag_textures=diag["map"])]}]
            plan.append((j["id"], name, 0.0, "fixture", j["pose"], {k2: tuple(v) for k2, v in j.get("pos", {}).items()}))
    meta = R.run(views, out / "frames", out / "frame_render.log")
    xf_rest = meta["views"]["rest__full"]["chars"][0]["xf"]
    rc = V1.joint_centres(rig, {}, {}, xf_rest)
    rest = {"_opaque": float(V1.masks(out / "frames/rest__full.png")[0].sum())}
    for j, (_, r) in V1.JOINTS.items():
        op, gap, outline = V1.masks(out / f"frames/rest__{V1.group_of(j)}.png")
        m = V1.roi(op.shape, rc[j], r)
        lab, n = ndimage.label(gap & m)
        rest[j] = {"gap_px": int((gap & m).sum()), "largest_component_px": int(np.bincount(lab.ravel())[1:].max()) if n else 0,
                   "outline_components": V1.big_components(outline & m)}
    rest_diag = diag_metrics(out / "frames/rest__diag.png")
    res = {}
    for cid, name, t, why, rot, pos in plan:
        xf = meta["views"][f"{name}__full"]["chars"][0]["xf"]
        cen = V1.joint_centres(rig, rot, pos, xf)
        fm = {}
        for j, (_, r) in V1.JOINTS.items():
            cx, cy = cen[j]
            fm[j] = V1.joint_metrics(out / f"frames/{name}__{V1.group_of(j)}.png", cen[j], r, rest[j]) if 0 <= cx < V1.VW and 0 <= cy < V1.VH else \
                {"gap_px": 0, "excess_px": 0, "largest_component_px": 0, "outline_components": 0, "outline_breaks": 0, "outside_view": True}
        sil = round(float(V1.masks(out / f"frames/{name}__full.png")[0].sum()) / rest["_opaque"], 4)
        cls = {j: V1.classify(j, fm[j], env) for j in V1.JOINTS}
        gstat = max(cls.values(), key=V1.ORDER.index)
        if not (V1.SIL[0] <= sil <= V1.SIL[1]) and V1.ORDER.index(gstat) < 2:
            gstat = "NEEDS_REVIEW"
        dmet = diag_metrics(out / f"frames/{name}__diag.png")
        dstat, dex = classify2(dmet, rest_diag)
        fstat = max(gstat, dstat, key=V1.ORDER.index)
        r = res.setdefault(cid, {"frames": [], "samples": 0})
        r["samples"] += 1
        r["frames"].append({"t": t, "why": why, "frame_png": f"{name}__full", "diag_png": f"{name}__diag", "status": fstat, "gap_status": gstat,
                            "exposure_status": dstat, "opaque_ratio": sil, "diag": dmet, "diag_excess": dex,
                            "joints": {j: dict(fm[j], status=cls[j]) for j in V1.JOINTS if cls[j] != "PASS"}})
    for cid, r in res.items():
        fr = r["frames"]
        r["status"] = max((f["status"] for f in fr), key=V1.ORDER.index)
        r["gap_status"] = max((f["gap_status"] for f in fr), key=V1.ORDER.index)
        r["exposure_status"] = max((f["exposure_status"] for f in fr), key=V1.ORDER.index)
        w = max(fr, key=lambda f: (V1.ORDER.index(f["status"]), max([v["largest_component_px"] for v in f["joints"].values()] or [0])))
        r["worst_frame"] = {"t": w["t"], "why": w["why"], "frame_png": w["frame_png"], "diag_png": w["diag_png"], "status": w["status"], "joints": w["joints"], "diag_excess": w["diag_excess"]}
        r["max"] = {"excess_px": max([v["excess_px"] for f in fr for v in f["joints"].values()] or [0]),
                    "largest_component_px": max([v["largest_component_px"] for f in fr for v in f["joints"].values()] or [0]),
                    "outline_breaks": max([v["outline_breaks"] for f in fr for v in f["joints"].values()] or [0]),
                    "rec_unexpected_excess": max(f["diag_excess"]["rec_unexpected_excess"] for f in fr),
                    "interior_outline_excess": max(f["diag_excess"]["interior_outline_excess"] for f in fr),
                    "boundary_fill_excess": max(f["diag_excess"]["boundary_fill_excess"] for f in fr),
                    "rec_expected_px": max(f["diag"]["rec_expected_px"] for f in fr),
                    "opaque_ratio_range": [min(f["opaque_ratio"] for f in fr), max(f["opaque_ratio"] for f in fr)]}
        r["counts"] = {s: sum(f["status"] == s for f in fr) for s in V1.ORDER}
        r["coverage"] = cover.get(cid)
        r["not_integrated"] = []
    return {"metric_version": METRIC_VERSION, "level": level, "method": __doc__.split("\n  python3")[0], "thresholds": TH,
            "gap_thresholds_module08": {"pass_excess_px": V1.PASS_EXCESS, "pass_largest_px": V1.PASS_LARGEST, "silhouette_ratio": V1.SIL},
            "diag_textures": diag["stats"], "rest_diag": rest_diag, "rest": rest, "envelope_06_2": env, "clips": res}


FIXTURES = [  # negative fixtures (must NOT pass) + controls (must pass); poses only, production textures never modified
    {"id": "NEG_neck_60", "pose": {"neck": 60.0}, "expect": "FAIL", "defect": "neck seam / hidden reconstruction exposure"},
    {"id": "NEG_neck_m55_head_m40", "pose": {"neck": -55.0, "head": -40.0}, "expect": "FAIL", "defect": "neck reconstruction exposure (other side)"},
    {"id": "NEG_knee_near_175", "pose": {"thigh_near": -30.0, "shin_near": 175.0}, "expect": "FAIL", "defect": "knee fold: texture tear / missing outline"},
    {"id": "NEG_elbow_near_m175", "pose": {"forearm_near": -175.0}, "expect": "FAIL", "defect": "elbow fold: texture tear / missing outline"},
    {"id": "NEG_hip_near_120", "pose": {"thigh_near": -120.0}, "expect": "FAIL", "defect": "hip: actual visible gap"},
    {"id": "NEG_ankle_far_80", "pose": {"foot_far": 80.0}, "expect": "FAIL", "defect": "sock-boot separation"},
    {"id": "NEG_spine_m60", "pose": {"spine": -60.0, "chest": -30.0}, "expect": "FAIL", "defect": "waist seam"},
    {"id": "CTRL_rest", "pose": {}, "expect": "PASS", "defect": "control: accepted rest pose"},
    {"id": "CTRL_arm_swing", "pose": {"upper_arm_near": 25.0, "upper_arm_far": -25.0, "forearm_near": 40.0}, "expect": "PASS",
     "defect": "control: natural silhouette opening between arm and torso (not a gap)"},
    {"id": "CTRL_stride", "pose": {"thigh_near": -20.0, "shin_near": 30.0, "thigh_far": 18.0, "shin_far": 10.0}, "expect": "PASS",
     "defect": "control: legitimate space between the legs (not a gap)"}]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--clips", default="all")
    ap.add_argument("--registry", type=Path, default=REG2)
    ap.add_argument("--out", type=Path, default=ROOT / "tests/animation/results/visual_v2")
    ap.add_argument("--fixtures", action="store_true")
    ap.add_argument("--level", default="FULL")
    ap.add_argument("--shard", default="0/1", help="i/n: this process validates every n-th clip (parallel renders)")
    a = ap.parse_args()
    reg = json.loads(a.registry.read_text())
    ents = reg["animations"] + reg.get("supporting", [])
    jobs = [{"id": e["animation_id"], "clip_path": e["source_clip"]} for e in ents if a.clips == "all" or e["animation_id"] in a.clips.split(",")]
    si, sn = (int(x) for x in a.shard.split("/"))
    jobs = jobs[si::sn]
    if a.fixtures:
        jobs = [dict(f) for f in FIXTURES]
    rep = run(jobs, a.out, a.level)
    if a.fixtures:
        for f in FIXTURES:
            r = rep["clips"][f["id"]]
            got = "PASS" if r["status"] in ("PASS", "ACCEPTED_BASELINE_LIMITATION") else "FAIL"     # detected = NEEDS_REVIEW / REJECTED
            r["expected"], r["defect"], r["detected_as_expected"] = f["expect"], f["defect"], got == f["expect"]
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / ("visual_fixtures_v2.json" if a.fixtures else f"visual_validation_v2{'' if sn == 1 else f'.shard{si}'}.json")).write_text(json.dumps(rep, indent=1) + "\n")
    print(json.dumps({k: {"status": v["status"], "gap": v["gap_status"], "exposure": v["exposure_status"], "samples": v["samples"],
                          "max": {q: v["max"][q] for q in ("largest_component_px", "rec_unexpected_excess", "interior_outline_excess", "boundary_fill_excess")},
                          **({"ok": v.get("detected_as_expected")} if a.fixtures else {})} for k, v in rep["clips"].items()}, indent=0)[:5000])


if __name__ == "__main__":
    main()
