#!/usr/bin/env python3
"""Module 06.1A outputs: baseline_audit.json, baseline_joint_metrics.json, baseline_visual_defects.png,
baseline_audit_report.md (from the Godot renders of the accepted Module 06 rig, measured by deformation_audit.py)."""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
RES = ROOT / "tests/deformation_refine/results"


def rgba(p):
    return np.asarray(Image.open(p).convert("RGBA")).astype(np.int32)


def defect_overlay(rdir: Path, name: str, roi_r: float, zoom: int = 2) -> Image.Image:
    """tex pass over grey; magenta = exposed padding (inner pocket), red = uncovered gap / notch, blue = occluded by another part"""
    tex, geo, full = rgba(rdir / f"{name}__tex.png"), rgba(rdir / f"{name}__geo.png"), rgba(rdir / f"{name}__full.png")
    H, W = tex.shape[:2]
    a = tex[..., 3]
    op = a > 0
    y, x = np.ogrid[-4:5, -4:5]
    closed = ndimage.binary_closing(op, structure=(x * x + y * y <= 16)) | ndimage.binary_fill_holes(op)
    yy, xx = np.mgrid[0:H, 0:W]
    roi = (xx + 0.5 - W / 2) ** 2 + (yy + 0.5 - H / 2) ** 2 <= roi_r ** 2
    inside = closed & (a == 0) & roi
    cov = geo[..., 3] > 0
    occl = inside & (full[..., 3] > 0)
    al = a[..., None] / 255
    rgb = tex[..., :3] * al + 200 * (1 - al)
    rgb[inside & cov] = [230, 0, 230]
    rgb[inside & ~cov] = [255, 0, 0]
    rgb[occl] = [40, 90, 255]
    im = Image.fromarray(rgb.astype(np.uint8)).resize((W * zoom, H * zoom), Image.NEAREST)
    d = ImageDraw.Draw(im)
    d.ellipse((W * zoom / 2 - roi_r * zoom, H * zoom / 2 - roi_r * zoom, W * zoom / 2 + roi_r * zoom, H * zoom / 2 + roi_r * zoom), outline=(0, 160, 0))
    return im


def label(im, text):
    d = ImageDraw.Draw(im)
    for i, line in enumerate(text.split("\n")):
        d.rectangle((2, 2 + 13 * i, 8 + 6 * len(line), 14 + 13 * i), fill=(255, 255, 255))
        d.text((4, 2 + 13 * i), line, fill=(0, 0, 0))
    return im


def main() -> int:
    a = json.loads((RES / "audit/audit.json").read_text())["jobs"]
    jm = json.loads((RES / "audit/joint_metrics.json").read_text())
    from pinned import evidence
    m6 = json.loads(evidence("tests/auto_weights/results/render_metrics.json").read_text())["seam"]
    jobs = {j["name"]: j for j in json.loads((ROOT / "tests/deformation_refine/jobs/audit_jobs.json").read_text())["jobs"]}
    keys = [("elbow_near", "+75"), ("elbow_near", "+90"), ("elbow_far", "+75"), ("elbow_far", "+90"), ("knee_near", "+60"), ("knee_far", "+60"),
            ("knee_far", "+75"), ("neck", "-5"), ("neck", "-10"), ("shoulder_near", "+30"), ("shoulder_far", "+30"), ("hip_near", "+30")]
    repro = {}
    for j, ang in keys:
        n = jm[f"{j}|m06"][ang]
        o = m6.get(f"{j}|optimized", {}).get(ang)
        repro[f"{j}@{ang}"] = {"module06_render_metrics": {"excess": o["excess_over_rest_px"], "largest_excess": o["largest_excess_px"]} if o else None,
                               "reproduced_06_1": {"excess": n["m06_excess_px"], "largest_excess": n["m06_largest_excess_px"]},
                               "difference_px": [n["m06_excess_px"] - o["excess_over_rest_px"], n["m06_largest_excess_px"] - o["largest_excess_px"]] if o else None,
                               "classification": {k: n[k] for k in ("inner_pad_gap_px", "part_gap_px", "visible_gap_px", "occluded_gap_px", "outline_breaks_vs_rest", "overlap_change_px")},
                               "cpu": n["cpu"], "class": n["class"]}
    reproduced = all(abs(v["difference_px"][0]) <= 5 and abs(v["difference_px"][1]) <= 5 for v in repro.values() if v["difference_px"])
    # rest pose of Module 06 re-rendered by the 06.1 renderer must equal the accepted Module 06 rest render
    r0 = rgba(evidence("tests/auto_weights/results/render/rest_optimized_1254.png"))
    r1 = rgba(RES / "audit_render/rest__m06__tex.png")
    dd = np.abs(r0 - r1).max(axis=2)
    audit = {"module": "06.1A baseline audit (accepted Module 06 rig: mesh v1_1 + skin_weights_definition_v1)",
             "reproduction_of_module06_defects": repro, "reproduced_within_5px": reproduced,
             "rest_render_06_1_renderer_vs_module06": {"identical": bool((dd == 0).all()), "changed_px": int((dd > 0).sum())},
             "method": "deformation_audit.py (Module 06 metric + 8-class classification); renders: refine_render.gd joint-centred, integer pixel offset",
             "classes": {"1_part_gap_or_notch": "uncovered by any mesh, inside the closed silhouette", "2_inner_pad_gap": "exposed transparent mesh padding (pocket)",
                         "3_silhouette": "valid transparent area outside the closed silhouette", "5_antialias": "0 < alpha < 255", "6_occluded": "hidden by another part in the full render",
                         "7_present_at_rest": "*_rest fields", "8_deformation": "deformation_gap_px = classes 1+2 minus rest"},
             "summary": {}}
    worst = sorted([(m.get("visible_deformation_gap_px", 0), k) for k, m in a.items() if m["class"] == "PRODUCTION"], reverse=True)[:12]
    audit["summary"]["worst_visible_deformation_gaps_production"] = [{"job": k, "px": v} for v, k in worst]
    audit["summary"]["production_inverted_total"] = sum(m["cpu"]["inverted"] for m in a.values() if m["class"] == "PRODUCTION")
    audit["summary"]["stress_inverted_total"] = sum(m["cpu"]["inverted"] for m in a.values() if m["class"] == "STRESS")
    audit["summary"]["max_boundary_turn_change_production"] = max((m["cpu"]["boundary_turn_change_deg"], k) for k, m in a.items() if m["class"] == "PRODUCTION")
    audit["summary"]["outline_breaks_production"] = sorted([(m.get("outline_breaks_vs_rest", 0), k) for k, m in a.items() if m["class"] == "PRODUCTION"], reverse=True)[:8]
    (RES / "baseline_audit.json").write_text(json.dumps(audit, indent=1))
    shutil.copy(RES / "audit/joint_metrics.json", RES / "baseline_joint_metrics.json")
    # visual defects sheet
    tiles = []
    for j, ang in keys:
        name = f"sw__{j}@{ang}__m06"
        im = defect_overlay(RES / "audit_render", name, jobs[name]["roi_radius"])
        n = jm[f"{j}|m06"][ang]
        label(im, f"Module 06 {j} {ang} {n['class']}\nm06 excess {n['m06_excess_px']} / largest {n['m06_largest_excess_px']}\npad {n['inner_pad_gap_px']} uncov {n['part_gap_px']} occl {n['occluded_gap_px']}")
        tiles.append(im.resize((340, 340)) if im.width != 340 else im)
    W = 4
    sheet = Image.new("RGB", (W * 346, ((len(tiles) + W - 1) // W) * 346 + 44), (255, 255, 255))
    d = ImageDraw.Draw(sheet)
    d.text((8, 6), "Module 06.1A - Module 06 baseline defects (Godot renders of the measured parts). magenta = exposed mesh padding (inner pocket),", fill=(0, 0, 0))
    d.text((8, 22), "red = uncovered gap / boundary notch, blue = hidden by another part in the full render, green circle = ROI (0.6 x joint width, as Module 06)", fill=(0, 0, 0))
    for i, t in enumerate(tiles):
        sheet.paste(t.resize((340, 340)), ((i % W) * 346, 44 + (i // W) * 346))
    sheet.save(RES / "baseline_visual_defects.png")
    lines = ["# Module 06.1A - Baseline audit (Module 06 production rig)", "",
             f"- Module 06 defects reproduced with the 06.1 renderer: **{reproduced}** (difference <= 5 px per pose).",
             f"- Rest render by the 06.1 renderer identical to the Module 06 rest render: **{audit['rest_render_06_1_renderer_vs_module06']['identical']}**.", "",
             "| joint | angle | class | M06 excess / largest | 06.1 reproduced | exposed padding px | uncovered px | visible px | occluded px |", "|---|---|---|---|---|---|---|---|---|"]
    for k, v in repro.items():
        j, ang = k.split("@")
        o = v["module06_render_metrics"]
        c = v["classification"]
        lines.append(f"| {j} | {ang} | {v['class']} | {o['excess'] if o else '-'} / {o['largest_excess'] if o else '-'} | {v['reproduced_06_1']['excess']} / {v['reproduced_06_1']['largest_excess']} | "
                     f"{c['inner_pad_gap_px']} | {c['part_gap_px']} | {c['visible_gap_px']} | {c['occluded_gap_px']} |")
    lines += ["", "Findings:", "- Elbow / knee / neck gaps are dominated by **exposed transparent mesh padding** (class 2), i.e. a mesh-topology cause (fixed 4 px padding), not missing texture.",
              "- The rest of the gap at elbow_far +90 / knee_far +75 is a narrow notch of the bent mesh boundary (class 1, inside one mesh).",
              "- Shoulders/hips: small, partly occluded.", f"- Production inversions in the measured joints: {audit['summary']['production_inverted_total']}; stress: {audit['summary']['stress_inverted_total']}."]
    (RES / "baseline_audit_report.md").write_text("\n".join(lines))
    print("reproduced", reproduced, audit["rest_render_06_1_renderer_vs_module06"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
