#!/usr/bin/env python3
"""Module 08.3 - Golden Six visual acceptance dossier (spec s43-s49).

Input: tests/animation/results/visual_v3_3/visual_validation_v3.json (validator v3.1 + lineart_v1; 5 unchanged clips = their 08.2 renders,
sprint = 08.3 render). Every warning sample is grouped per (clip, warning type, joint); consecutive samples form one defect group with a
duration. Classification (rule fixed here, applied mechanically; the owner decides):
  V2 EXISTING ACCEPTED RIG LIMITATION  the validator classified the sample ACCEPTED_BASELINE_LIMITATION, i.e. it is inside the envelope
       measured on the ACCEPTED Module 06.2 rig at the same joint (gap: 06.2 per-joint v13 envelope; tear / rec_unexpected: static rig at the
       same joint angle). Reference = the 06.2 acceptance record condition naming that joint (A08 elbow far, A09 knee far, A10 neck,
       A11 creases / outline / stress, A15 idle & pass gap) - joints only covered by the generic A11 wording are flagged as such
  V3 MEASUREMENT ARTIFACT              gap warning whose largest connected component is <= 2 px and total excess <= 12 px (isolated
       anti-aliasing specks, no opening) - evidence: source-scale zoom + gameplay-scale renders
  V4 MINOR ISSUE (user acceptance)     real but small: gap largest component <= 15 px, tear <= 2 x static envelope + 2, rec_unexpected
       excess <= 100 px; motion correctness unaffected
  V1 NEW PRODUCTION DEFECT             anything larger, any line-art (lineart_v1) warning
Gameplay scale: the worst frame of every V1 / V3 / V4 gap group is rendered by Godot at character heights 64 / 96 / 128 / 192 / 256 px
(same frame_render, linear filtering as in game); the enclosed see-through pixels inside the joint ROI are MEASURED on each render and the
same ROI of the accepted rest pose rendered at the same height is subtracted (visible = excess >= 1 px).
  python3 golden_visual_083.py      -> review/module08_3/golden_visual_acceptance.json + GOLDEN_VISUAL_ACCEPTANCE.md + images
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import anim_core as A  # noqa: E402
import golden_metrics as G  # noqa: E402
import render08 as R  # noqa: E402
import visual_validator as V1  # noqa: E402

VIS = ROOT / "tests/animation/results/visual_v3_3/visual_validation_v3.json"
OUT = ROOT / "review/module08_3"
IMG = OUT / "images"
GS = ROOT / "tests/animation/results/visual_v3_3/gameplay_scale"
GOLDEN = ["idle", "walk", "run", "sprint", "short_pass", "normal_shot"]
HEIGHTS = [64, 96, 128, 192, 256]
CHAR_H = 1170.0
REF = {"elbow_far": "A08 (elbow far mid-angle regression)", "knee_far": "A09 (knee far +60)", "neck": "A10 (neck coverage)",
       "wrist_far": "A15 (idle / pass gap metric) - generic", "elbow_near": "A11 (creases / outline / stress) - generic",
       "knee_near": "A11 (creases) / TD-16 / TD-22 - generic", "shoulder_far": "A11 (stress deformation) - generic",
       "shoulder_near": "A11 - generic", "ankle_far": "A11 - generic", "ankle_near": "A11 - generic", "hip_near": "A11 - generic",
       "hip_far": "A11 - generic", "waist": "A11 - generic", "wrist_near": "A15 - generic"}


def warnings(r: dict, clip_id: str) -> list:
    out = []
    for f in r["frames"]:
        for jn, v in f["joints"].items():
            out.append({"t": f["t"], "type": "gap", "joint": jn, "status": v["status"], "excess_px": v["excess_px"],
                        "largest_px": v["largest_component_px"], "frame": f["frame_png"]})
        for jn, v in f["tears"].items():
            if v.get("status") in ("NEEDS_REVIEW", "ACCEPTED_BASELINE_LIMITATION"):
                out.append({"t": f["t"], "type": "texture_tear", "joint": jn, "status": v["status"], "branch_excess": v["branch_excess"],
                            "static_envelope": v.get("static_envelope"), "angle_deg": v["angle_anat_deg"], "frame": f["frame_png"]})
        if f["exposure_status"] in ("NEEDS_REVIEW", "ACCEPTED_BASELINE_LIMITATION"):
            out.append({"t": f["t"], "type": "reconstruction_exposure", "joint": "knee_near/neck ROI", "status": f["exposure_status"],
                        "rec_unexpected_excess": f["diag_excess"]["rec_unexpected_excess"], "explained_by_rig": f.get("rec_unexpected_explained_by_rig"),
                        "frame": f["frame_png"]})
        if f.get("enclosed_hole_excess_px", 0) >= 60:
            out.append({"t": f["t"], "type": "enclosed_hole", "joint": "-", "status": "NEEDS_REVIEW", "hole_px": f["enclosed_hole_excess_px"], "frame": f["frame_png"]})
        if f.get("lineart", {}).get("status") == "NEEDS_REVIEW":
            out.append({"t": f["t"], "type": "lineart", "joint": f["lineart"]["worst_group"], "status": "NEEDS_REVIEW",
                        "run_excess": max(f["lineart"]["largest_run_excess_px"].values()), "frame": f["frame_png"]})
    return out


def classify(w: dict) -> str:
    if w["type"] == "lineart":
        return "V1"
    if w["status"] == "ACCEPTED_BASELINE_LIMITATION":
        return "V2"
    if w["type"] == "gap":
        if w["largest_px"] <= 2 and w["excess_px"] <= 12:
            return "V3"
        return "V4" if w["largest_px"] <= 15 else "V1"
    if w["type"] == "texture_tear":
        env = w.get("static_envelope") or 0.0
        return "V4" if w["branch_excess"] <= 2.0 * env + 2 else "V1"
    if w["type"] == "reconstruction_exposure":
        return "V4" if w["rec_unexpected_excess"] <= 100 else "V1"
    return "V1"


def groups(ws: list, ts_all: list) -> list:
    G_ = {}
    for w in ws:
        cls = classify(w)
        G_.setdefault((w["type"], w["joint"], cls), []).append(w)
    out = []
    step = min((b - a) for a, b in zip(ts_all, ts_all[1:]) if b > a) if len(ts_all) > 1 else 1 / 30
    for (tp, jn, cls), lst in G_.items():
        ts = sorted({w["t"] for w in lst})
        idx = {t: i for i, t in enumerate(ts_all)}
        runs, cur = [], [ts[0]]
        for t in ts[1:]:
            if idx.get(t, -9) == idx.get(cur[-1], -99) + 1:
                cur.append(t)
            else:
                runs.append(cur)
                cur = [t]
        runs.append(cur)
        key = {"gap": "largest_px", "texture_tear": "branch_excess", "reconstruction_exposure": "rec_unexpected_excess", "enclosed_hole": "hole_px",
               "lineart": "run_excess"}[tp]
        worst = max(lst, key=lambda w: w[key])
        out.append({"type": tp, "joint": jn, "class": cls, "samples": len(lst), "occurrences": len(runs),
                    "longest_duration_s": round(max((r[-1] - r[0]) + step for r in runs), 4), "time_ranges_s": [[r[0], r[-1]] for r in runs][:12],
                    "worst": worst, "reference": REF.get(jn) if cls == "V2" else None,
                    "proposed_action": {"V1": "fix (local animation correction) or owner decision", "V2": "keep (accepted rig limitation)",
                                        "V3": "none (measurement artifact) - owner confirms on the zoom", "V4": "owner acceptance (conditional)"}[cls]})
    return sorted(out, key=lambda g: ("V1V4V3V2".index(g["class"]), -g["samples"]))


def gameplay_renders(items: list) -> dict:
    """items: [(key, clip_id, t, joint)] -> per key per height: see-through pixels inside the joint ROI (measured)"""
    rig = A.Rig()
    reg = {e["animation_id"]: e for e in json.loads((ROOT / "assets/animations/registry/football_animation_registry_v3.json").read_text())["animations"]}
    views = []
    for key, cid, t, jn in items:
        for h in HEIGHTS + [int(CHAR_H)]:
            s = h / CHAR_H
            W, H = max(48, int(h * 1.3)), int(h * 1.25)
            views.append({"name": f"{key}__h{h}", "w": W, "h": H, "bg": None,
                          "chars": [{"clip": R.res(reg[cid]["source_clip"]), "t0": t, "x": W * 0.5, "y": H * 0.92, "scale": s}]})
    for h in HEIGHTS + [int(CHAR_H)]:          # the accepted rest pose at the same scale: the ROI's natural see-through area is subtracted
        s = h / CHAR_H
        W, H = max(48, int(h * 1.3)), int(h * 1.25)
        views.append({"name": f"rest__h{h}", "w": W, "h": H, "bg": None, "chars": [{"pose": {}, "pos": {}, "x": W * 0.5, "y": H * 0.92, "scale": s}]})
    meta = R.run(views, GS, GS / "render.log")

    def gap_in_roi(png, cen, jn, h):
        a = np.asarray(Image.open(png).convert("RGBA")).astype(np.int32)
        op = a[..., 3] >= 128
        r = max(1, int(round(4 * h / CHAR_H)))
        yy, xx = np.ogrid[-r:r + 1, -r:r + 1]
        gap = (ndimage.binary_closing(op, structure=(xx * xx + yy * yy <= r * r)) | ndimage.binary_fill_holes(op)) & ~op
        if cen is not None:
            gap &= V1.roi(op.shape, cen, max(2, int(round(V1.JOINTS[jn][1] * h / CHAR_H))))
        lab, n = ndimage.label(gap)
        return int(gap.sum()), (int(np.bincount(lab.ravel())[1:].max()) if n else 0)
    res = {}
    for key, cid, t, jn in items:
        fc = G.FastClip(A.load(ROOT / reg[cid]["source_clip"]))
        rot, pos = fc.at(t, wrap=False)
        rr = {}
        for h in HEIGHTS + [int(CHAR_H)]:
            nm = f"{key}__h{h}"
            xf = meta["views"][nm]["chars"][0]["xf"]
            cen = V1.joint_centres(rig, rot, pos, xf)[jn] if jn in V1.JOINTS else None
            xr = meta["views"][f"rest__h{h}"]["chars"][0]["xf"]
            cr = V1.joint_centres(rig, {}, {}, xr)[jn] if jn in V1.JOINTS else None
            g, lg = gap_in_roi(GS / f"{nm}.png", cen, jn, h)
            g0, lg0 = gap_in_roi(GS / f"rest__h{h}.png", cr, jn, h)
            rr[str(h)] = {"see_through_px": g, "largest_px": lg, "rest_see_through_px": g0, "excess_over_rest_px": g - g0,
                          "visible": (g - g0) >= 1 and lg >= 1, "png": str((GS / f"{nm}.png").relative_to(ROOT))}
        res[key] = rr
    return res


def main() -> int:
    doc = json.loads(VIS.read_text())
    gs = json.loads((OUT / "golden_six_validation.json").read_text()) if (OUT / "golden_six_validation.json").exists() else {"clips": {}}
    clips = {}
    todo = []
    for cid in GOLDEN:
        r = doc["clips"][cid]
        ws = warnings(r, cid)
        ts_all = sorted({f["t"] for f in r["frames"]})
        gr = groups(ws, ts_all)
        for i, g in enumerate(gr):
            if g["type"] == "gap" and g["class"] in ("V1", "V3", "V4"):
                key = f"{cid}_{g['joint']}_{i}"
                g["gameplay_key"] = key
                todo.append((key, cid, g["worst"]["t"], g["joint"]))
        clips[cid] = {"samples": len(r["frames"]), "frames_dir": r["frames_dir"], "groups": gr}
    gp = gameplay_renders(todo) if todo else {}
    rows = {}
    for cid, c in clips.items():
        for g in c["groups"]:
            if g.get("gameplay_key"):
                g["gameplay_scale"] = gp[g["gameplay_key"]]
                vis_at = [h for h in HEIGHTS if g["gameplay_scale"][str(h)]["visible"]]
                g["visible_at_heights_px"] = vis_at
                g["visibility"] = ("visible at source scale only" if not vis_at else f"visible down to {min(vis_at)} px")
        cnt = {k: sum(1 for g in c["groups"] if g["class"] == k) for k in ("V1", "V2", "V3", "V4")}
        tech = gs.get("clips", {}).get(cid, {})
        tech_status = "PASS" if tech and not tech.get("class_a") else ("FAIL" if tech.get("class_a") else "NOT_RUN")
        vis_status = "NEEDS_VISUAL_REFINEMENT" if cnt["V1"] else "READY_FOR_VISUAL_ACCEPTANCE"
        rows[cid] = {"technical_validation": tech_status, "technical_class_a": tech.get("class_a"), "visual_warning_samples": sum(g["samples"] for g in c["groups"]),
                     "warning_groups": len(c["groups"]), "class_counts": cnt, "groups": c["groups"],
                     "new_defects_V1": [f"{g['type']}:{g['joint']}" for g in c["groups"] if g["class"] == "V1"],
                     "accepted_limitations_V2": [f"{g['type']}:{g['joint']} ({g['reference']})" for g in c["groups"] if g["class"] == "V2"],
                     "measurement_artifacts_V3": [f"{g['type']}:{g['joint']}" for g in c["groups"] if g["class"] == "V3"],
                     "minor_issues_V4": [f"{g['type']}:{g['joint']}" for g in c["groups"] if g["class"] == "V4"],
                     "worst_case_frames": [g["worst"]["frame"] for g in c["groups"] if g["class"] in ("V1", "V4")][:6],
                     "recommended_status": ("TECHNICALLY_VALIDATED / " if tech_status == "PASS" else "") + vis_status,
                     "approved": False}
    res = {"schema": "huyen_thoai_fc.golden_visual_acceptance", "module": "08.3", "rule": __doc__.split("Input:")[1].split("  python3")[0],
           "source": str(VIS.relative_to(ROOT)), "heights_px": HEIGHTS, "clips": rows,
           "note": "No clip is APPROVED here. READY_FOR_VISUAL_ACCEPTANCE means: no V1 group; V2 / V3 / V4 groups are listed for the owner's decision."}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "golden_visual_acceptance.json").write_text(json.dumps(res, indent=1, default=str) + "\n")
    L = ["# Golden Six - Visual Acceptance Dossier (Module 08.3)", "",
         "Phạm vi: chỉ Golden Six. Không clip nào được đánh dấu APPROVED - quyết định thuộc về chủ dự án.", "",
         "Phân loại: V1 lỗi production mới · V2 giới hạn rig đã chấp nhận (06.2) · V3 measurement artifact · V4 lỗi nhỏ cần người dùng chấp nhận.", "",
         "| Clip | Technical | Visual đề xuất | V1 | V2 | V3 | V4 | Samples cảnh báo |", "|---|---|---|---|---|---|---|---|"]
    for cid, r in rows.items():
        c = r["class_counts"]
        L.append(f"| {cid} | {r['technical_validation']} | {r['recommended_status']} | {c['V1']} | {c['V2']} | {c['V3']} | {c['V4']} | {r['visual_warning_samples']} |")
    for cid, r in rows.items():
        L += ["", f"## {cid}", "", "| Nhóm | Loại | Khớp | Samples | Thời lượng dài nhất | Worst | Hiển thị ở gameplay scale | Đề xuất |", "|---|---|---|---|---|---|---|---|"]
        for g in r["groups"]:
            w = g["worst"]
            wv = {"gap": f"excess {w.get('excess_px')} px, largest {w.get('largest_px')} px", "texture_tear": f"branch {w.get('branch_excess')} (env {w.get('static_envelope')})",
                  "reconstruction_exposure": f"rec_unexpected {w.get('rec_unexpected_excess')} px", "enclosed_hole": f"{w.get('hole_px')} px",
                  "lineart": f"run {w.get('run_excess')} px"}[g["type"]]
            L.append(f"| {g['class']} | {g['type']} | {g['joint']} | {g['samples']} | {g['longest_duration_s']} s | t={w['t']}: {wv} | "
                     f"{g.get('visibility', 'n/a (texture-level metric, xem ảnh)')} | {g['proposed_action']}{' - ' + g['reference'] if g.get('reference') else ''} |")
    (OUT / "GOLDEN_VISUAL_ACCEPTANCE.md").write_text("\n".join(L) + "\n")
    print({cid: (r["recommended_status"], r["class_counts"]) for cid, r in rows.items()})
    return 0


if __name__ == "__main__":
    sys.exit(main())
