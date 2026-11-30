#!/usr/bin/env python3
"""Module 05.1 - texture / mesh-data checks C01-C06, C10 (Python measures files only; Godot render checks are separate).
Writes tests/auto_mesh/results_v1_1/module05_1_texture_checks.json"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

ROOT = Path(__file__).resolve().parents[3]
B = ROOT / "assets/characters/base"
MD = B / "metadata"
OUT = ROOT / "tests/auto_mesh/results_v1_1"


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def rgba(p: Path) -> np.ndarray:
    return np.asarray(Image.open(p).convert("RGBA"))


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    prov = json.loads((MD / "leg_near_v3_provenance.json").read_text())
    c2 = json.loads((MD / "character_definition.json").read_text())
    c3 = json.loads((MD / "character_definition_v3.json").read_text())
    m1 = json.loads((MD / "mesh_definition.json").read_text())
    m11 = json.loads((MD / "mesh_definition_v1_1.json").read_text())
    p2 = {p["id"]: p for p in c2["parts"]}
    p3 = {p["id"]: p for p in c3["parts"]}
    v2p, v3p = B / "parts_completed_v2/leg_near.png", B / "parts_completed_v3/leg_near_v3.png"
    v2, v3 = rgba(v2p).astype(int), rgba(v3p).astype(int)
    dx, dy = prov["v2_pixel_shift_in_new_texture"]
    h2, w2 = v2.shape[:2]
    win = v3[dy:dy + h2, dx:dx + w2]
    mdir = B / "reconstruction_masks_v3/leg_near"
    ovis3 = rgba(mdir / "original_visible_mask.png")[..., 0] > 127
    add = rgba(mdir / "hip_extension_mask.png")[..., 0] > 127
    trans = rgba(mdir / "transition_mask.png")[..., 0] > 127
    ovis2 = ovis3[dy:dy + h2, dx:dx + w2]
    tr2 = trans[dy:dy + h2, dx:dx + w2]
    diff = np.abs(win - v2).max(axis=2) > 0
    res: dict = {}
    # C01
    v2_ok = sha(v2p) == prov["parent_texture_sha256"] == m1["meshes"]["leg_near"]["texture_hash"]
    other_tex_same = all(p3[k]["texture_path"] == p2[k]["texture_path"] for k in p2 if k != "leg_near")
    res["C01"] = {"name": "Baseline texture preserved", "status": "PASS" if v2_ok and other_tex_same and "parts_completed_v2/leg_near.png" in p2["leg_near"]["texture_path"] else "FAIL",
                  "v2_sha256": sha(v2p), "v2_sha_matches_module05_mesh_definition": v2_ok, "character_definition_v2_unchanged_sha": sha(MD / "character_definition.json"),
                  "other_parts_texture_paths_identical_in_v3_definition": other_tex_same}
    # C02
    changed_vis = int((diff & ovis2).sum())
    a2 = v2[..., 3]
    filled_transparent = int((diff & (a2 == 0)).sum())          # allowed: new pixels in fully transparent V2 area
    outside_tr = int((diff & (a2 > 0) & ~tr2).sum())            # any existing (alpha>0) V2 pixel changed outside transition = FAIL
    res["C02"] = {"name": "Original visible pixels preserved", "status": "PASS" if changed_vis == 0 and outside_tr == 0 else "FAIL",
                  "v2_pixels_compared": int(h2 * w2), "original_visible_pixels": int(ovis2.sum()), "original_visible_changed": changed_vis,
                  "v2_pixels_changed_total": int(diff.sum()), "v2_transparent_pixels_filled_by_extension": filled_transparent,
                  "v2_nonzero_alpha_pixels_changed": int((diff & (a2 > 0)).sum()), "v2_nonzero_alpha_changed_outside_transition_mask": outside_tr,
                  "transition_pixels": int(trans.sum()), "transition_v2_alpha_max": int(v2[..., 3][tr2].max()) if tr2.any() else None}
    # C03
    o2, o3 = np.array(p2["leg_near"]["source_offset"], float), np.array(p3["leg_near"]["source_offset"], float)
    exp = o2 - np.array([dx, dy], float)
    mesh_pos = np.array(m11["meshes"]["leg_near"]["polygon_position_character"], float)
    origin = np.array(c3["character_origin"]["source"], float)
    res["C03"] = {"name": "Source offset alignment", "status": "PASS" if np.allclose(o3, exp) and np.allclose(mesh_pos, o3 - origin) and float(o3[0]).is_integer() and float(o3[1]).is_integer() else "FAIL",
                  "old_offset": o2.tolist(), "new_offset": o3.tolist(), "v2_shift_in_v3": [dx, dy], "expected_new_offset": exp.tolist(),
                  "polygon_position_character": mesh_pos.tolist(), "integer_offset_no_resample": True,
                  "old_size": [w2, h2], "new_size": [v3.shape[1], v3.shape[0]]}
    # C04 / C05
    cv0 = json.loads((MD / "mesh_coverage_report.json").read_text())["joints"]["hip_near"]
    cv1 = json.loads((MD / "mesh_coverage_report_v1_1.json").read_text())["joints"]["hip_near"]
    keys = ("joint_inside_child_alpha", "child_width_px", "joint_radius_px", "parent_child_overlap_px_in_radius", "child_coverage_in_radius", "parent_coverage_in_radius", "mesh_joint_rows", "status")
    res["C04"] = {"name": "Anatomical hip coverage", "status": "PASS" if cv1["status"] == "OK" and cv1["joint_inside_child_alpha"] else "FAIL",
                  "before": {k: cv0.get(k) for k in keys}, "after": {k: cv1.get(k) for k in keys}}
    pv0 = [t for t in json.loads((MD / "mesh_python_validation.json").read_text())["tests"] if t["part"] == "leg_near" and t["id"] == "M16"][0]["details"]["hip_near"]
    pv1 = [t for t in json.loads((MD / "mesh_python_validation_v1_1.json").read_text())["tests"] if t["part"] == "leg_near" and t["id"] == "M16"][0]["details"]["hip_near"]
    res["C05"] = {"name": "Hip joint vertex rows", "status": "PASS" if pv1["rows"] >= 3 and pv1["inside_domain"] else "FAIL", "before": pv0, "after": pv1}
    # C06
    a = v3[..., 3]
    filled = ndimage.binary_fill_holes(a > 0)
    holes = int((filled & (a == 0)).sum())
    lab, n = ndimage.label(a > 0)
    a2c = v2[..., 3]
    holes2 = int((ndimage.binary_fill_holes(a2c > 0) & (a2c == 0)).sum())
    n2 = ndimage.label(a2c > 0)[1]
    near_add = ndimage.binary_dilation(add, iterations=2)
    holes_near_add = int((filled & (a == 0) & near_add).sum())
    add_rgb = v3[..., :3][add & (a > 0)]
    lum = add_rgb @ np.array([0.299, 0.587, 0.114])
    opaque_add = add & (a == 255)
    aa_add = add & (a > 0) & (a < 255)
    # alpha step between added region and V2 at their shared border (inside the shape): neighbouring opaque pixels
    border = ndimage.binary_dilation(add, iterations=1) & ~add & (a > 0)
    # added pixels relative to the pelvis at rest
    pel = p3["pelvis"]
    pa = rgba(B / pel["texture_path"].split("assets/characters/base/", 1)[1])[..., 3].astype(int)
    po = np.array(pel["source_offset"], int)
    ys, xs = np.nonzero(add)
    sx, sy = xs + int(o3[0]) - po[0], ys + int(o3[1]) - po[1]
    inside = (sx >= 0) & (sy >= 0) & (sx < pa.shape[1]) & (sy < pa.shape[0])
    pav = np.zeros(len(xs), int)
    pav[inside] = pa[sy[inside], sx[inside]]
    res["C06"] = {"name": "Reconstruction alpha continuity", "status": "PASS" if holes == holes2 and holes_near_add == 0 and n == n2 and int((lum > 250).sum()) == 0 and int((lum < 40).sum()) == 0 and int((pav < 250).sum()) == 0 else "FAIL",
                  "added_pixels": int(add.sum()), "added_opaque": int(opaque_add.sum()), "added_antialiased_edge": int(aa_add.sum()),
                  "internal_alpha_holes_v3": holes, "internal_alpha_holes_v2_preexisting": holes2, "alpha_holes_within_2px_of_extension": holes_near_add,
                  "connected_components_v3": int(n), "connected_components_v2_preexisting": int(n2),
                  "note": "V2 already has 244 hole px / 11 tiny specks (Module 02.1 data, outside the hip area); the extension adds none",
                  "added_rgb_unique": np.unique(add_rgb, axis=0).tolist()[:4], "white_px": int((lum > 250).sum()), "dark_px": int((lum < 40).sum()),
                  "seam_neighbours_alpha_min": int(a[border].min()) if border.any() else None,
                  "added_pixels_under_pelvis_alpha_ge_250": int((pav >= 250).sum()), "added_pixels_exposed_pelvis_alpha_lt_250": int((pav < 250).sum()),
                  "pelvis_alpha_values_over_added": sorted(set(int(x) for x in np.unique(pav)))}
    # C10
    same = {pid: m1["meshes"][pid] == m11["meshes"][pid] for pid in m1["meshes"] if pid != "leg_near"}
    L0, L1 = m1["meshes"]["leg_near"], m11["meshes"]["leg_near"]
    res["C10"] = {"name": "Unmodified mesh data consistency", "status": "PASS" if all(same.values()) and sha(MD / "mesh_definition.json") == m11["parent_mesh_set"]["sha256"] else "FAIL",
                  "identical_parts": same, "accepted_mesh_definition_sha256": sha(MD / "mesh_definition.json"),
                  "leg_near_before": {k: L0[k] for k in ("vertex_count", "triangle_count", "boundary_vertex_count", "internal_vertex_count")},
                  "leg_near_after": {k: L1[k] for k in ("vertex_count", "triangle_count", "boundary_vertex_count", "internal_vertex_count")},
                  "totals_before": m1.get("totals"), "totals_after": m11.get("totals")}
    (OUT / "module05_1_texture_checks.json").write_text(json.dumps(res, indent=1))
    for k, v in res.items():
        print(k, v["status"], {kk: vv for kk, vv in v.items() if kk not in ("name", "status", "before", "after", "identical_parts")})


if __name__ == "__main__":
    main()
