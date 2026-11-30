"""Acceptance checks (section 11). Re-reads everything from disk; never trusts in-memory state.

Pixel preservation (reconstruction) and *semantic* correctness (anatomy) are
checked separately: a perfect reconstruction says nothing about whether the
masks cut the body in the right places.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image
from scipy import ndimage as ndi

from common import LOG, Profile, write_json
from image_analyzer import SourceImage
from mask_generator import Ownership
from reconstruction import Reconstruction

EIGHT = np.ones((3, 3), bool)


def _tones(rgba: np.ndarray, mask: np.ndarray) -> dict[str, float]:
    sel = mask & (rgba[..., 3] >= 128)
    px = rgba[sel][:, :3].astype(int)
    if not len(px):
        return {"skin": 0.0, "white": 0.0, "dark": 0.0}
    r, g, b = px[:, 0], px[:, 1], px[:, 2]
    lum = 0.299 * r + 0.587 * g + 0.114 * b
    skin = (r - b > 50) & (r > 170) & (lum >= 100)
    white = (np.abs(r - g) < 25) & (np.abs(b - g) < 30) & (lum >= 150)
    dark = lum < 100
    n = len(px)
    return {"skin": round(float(skin.sum() / n), 3), "white": round(float(white.sum() / n), 3),
            "dark": round(float(dark.sum() / n), 3)}


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def validate(src: SourceImage, profile: Profile, own: Ownership, recon: Reconstruction,
             out_root: Path, preview_paths: dict[str, str]) -> dict[str, Any]:
    meta = json.loads((out_root / "metadata" / "body_parts.json").read_text(encoding="utf-8"))
    joints = json.loads((out_root / "metadata" / "joint_boundaries.json").read_text(encoding="utf-8"))
    checks: list[dict[str, Any]] = []

    def check(cid: int | str, name: str, ok: bool, details: Any = None):
        checks.append({"id": cid, "check": name, "passed": bool(ok), "details": details})
        (LOG.info if ok else LOG.error)("[%s] %-55s %s", "PASS" if ok else "FAIL", f"{cid}. {name}", "" if ok else details)

    names = profile.part_names
    vis = src.character_mask
    alpha_src = src.alpha

    # 1-3 files and alpha
    crop_files = {n: out_root / "parts_raw" / f"{n}.png" for n in names}
    full_files = {n: out_root / "parts_full_canvas" / f"{n}.png" for n in names}
    check(1, "10 cropped PNG files exist", all(p.is_file() for p in crop_files.values()) and len(crop_files) == 10,
          [n for n, p in crop_files.items() if not p.is_file()])
    check(2, "10 full-canvas PNG files exist", all(p.is_file() for p in full_files.values()) and len(full_files) == 10,
          [n for n, p in full_files.items() if not p.is_file()])
    alpha_details = {}
    for n in names:
        for kind, p in (("crop", crop_files[n]), ("full", full_files[n])):
            im = Image.open(p)
            a = np.array(im)[..., 3] if im.mode == "RGBA" else None
            alpha_details[f"{n}/{kind}"] = {
                "mode": im.mode,
                "has_transparent_px": bool(a is not None and (a == 0).any()),
                "corner_alphas": [int(a[0, 0]), int(a[0, -1]), int(a[-1, 0]), int(a[-1, -1])] if a is not None else None,
            }
    bad_alpha = {k: v for k, v in alpha_details.items() if v["mode"] != "RGBA" or not v["has_transparent_px"]}
    full_size_ok = all(Image.open(full_files[n]).size == (src.width, src.height) for n in names)
    check(3, "All part files are RGBA with real transparency (no baked background)",
          not bad_alpha and full_size_ok, bad_alpha or ("full canvas size mismatch" if not full_size_ok else None))

    # 4 parts contain only their own pixels (file content vs ownership map)
    foreign = {}
    for p in meta["parts"]:
        full = np.array(Image.open(out_root / p["full_canvas_texture_path"]))
        part_vis = full[..., 3] > 0
        wrong = int((part_vis & (own.owner != p["id"])).sum())
        if wrong:
            foreign[p["name"]] = wrong
    check(4, "Each part contains only pixels it owns", not foreign, foreign or None)

    # 5-6 continuity of limbs (solid pixels must form one 8-connected piece)
    conn = {}
    for n in names:
        solid = own.masks[n] & (alpha_src >= 128)
        lab, k = ndi.label(solid, structure=EIGHT)
        sizes = sorted(ndi.sum(solid, lab, range(1, k + 1)).astype(int).tolist(), reverse=True) if k else []
        whole = own.masks[n]
        lab2, k2 = ndi.label(whole, structure=EIGHT)
        conn[n] = {"solid_components": k, "solid_component_sizes": sizes[:5], "all_visible_components": int(k2)}
    check(5, "arm_near and arm_far are each one continuous image",
          conn["arm_near"]["all_visible_components"] == 1 and conn["arm_far"]["all_visible_components"] == 1,
          {k: conn[k] for k in ("arm_near", "arm_far")})
    check(6, "leg_near and leg_far (skin + sock) are each one continuous image",
          conn["leg_near"]["all_visible_components"] == 1 and conn["leg_far"]["all_visible_components"] == 1,
          {k: conn[k] for k in ("leg_near", "leg_far")})
    others_fragmented = {n: c for n, c in conn.items() if c["all_visible_components"] != 1}
    check("6b", "Every part is one continuous piece (all alpha>0 px, 8-connected)", not others_fragmented, others_fragmented or None)

    # 7-10 pixel bookkeeping from files on disk
    missing = int((vis & (recon.coverage == 0)).sum())
    dup = int((recon.coverage > 1).sum())
    outside = int(((recon.coverage > 0) & ~vis).sum())
    changed_mask = np.any(recon.restored != src.rgba, axis=2) & (alpha_src > 0) & vis
    changed = int(changed_mask.sum())
    comp_changed = int((np.any(recon.composited != src.rgba, axis=2) & vis).sum())
    comp_alpha0_rgb = int((np.any(recon.composited[..., :3] != src.rgba[..., :3], axis=2) & (alpha_src == 0)).sum())
    check(7, "No visible character pixel is missing", missing == 0, {"missing": missing})
    check(8, "No pixel is owned by more than one part", dup == 0, {"duplicated": dup})
    check(9, "Extracted pixels keep the exact source RGBA", changed == 0,
          {"changed": changed, "pixels_outside_character": outside})
    check(10, "Reconstruction == source at every visible character pixel",
          missing == 0 and dup == 0 and changed == 0 and outside == 0,
          {"ownership_restore_diff": changed, "alpha_composite_diff": comp_changed})

    # 11 metadata sufficiency
    meta_keys = ["id", "name", "texture_path", "full_canvas_texture_path", "x", "y", "width", "height",
                 "bounding_box", "normalized_bounding_box", "source_offset", "pixel_count", "suggested_z_index"]
    missing_keys = {p["name"]: [k for k in meta_keys if k not in p] for p in meta["parts"]}
    missing_keys = {k: v for k, v in missing_keys.items() if v}
    fc_mismatch = {k: v for k, v in recon.full_canvas_mismatch.items() if v}
    count_mismatch = {p["name"]: (p["pixel_count"], int(own.masks[p["name"]].sum())) for p in meta["parts"]
                      if p["pixel_count"] != int(own.masks[p["name"]].sum())}
    check(11, "Metadata alone restores every part to its source position",
          not missing_keys and not fc_mismatch and not count_mismatch and meta["part_count"] == 10,
          {"missing_keys": missing_keys, "crop_vs_full_canvas_mismatch": fc_mismatch,
           "pixel_count_mismatch": count_mismatch} if (missing_keys or fc_mismatch or count_mismatch) else None)

    # 12 previews
    absent = [k for k, v in preview_paths.items() if not (out_root / v).is_file()]
    check(12, "All previews generated", not absent, absent or None)

    # source untouched
    check("src", "Source image file unchanged (sha256)", _sha(src.path) == src.sha256, src.sha256)

    # 14 anatomy / costume sanity (independent of pixel preservation)
    ac = profile.raw["anatomy_checks"]
    cent = {}
    for n in names:
        ys, xs = np.nonzero(own.masks[n] & (alpha_src >= 128))
        cent[n] = (float(xs.mean()), float(ys.mean()))
    order_ok = all(cent[a][1] < cent[b][1] for seq in (ac["vertical_order"], ac["vertical_order_far"])
                   for a, b in zip(seq, seq[1:]))
    lr_ok = all(cent[a][0] < cent[b][0] for a, b in ac["near_left_of_far"])
    tones = {n: _tones(src.rgba, own.masks[n]) for n in names}
    tone_fail = {}
    for n, t in ac["dominant_tone"].items():
        others = [k for k in ("skin", "white") if k != t]
        if not all(tones[n][t] > tones[n][o] for o in others):
            tone_fail[n] = tones[n]
    for n, req in ac["must_contain_tones"].items():
        if not all(tones[n][t] >= 0.08 for t in req):
            tone_fail[n] = tones[n]
    joint_fail = [j["name"] for j in joints["joints"] if not j.get("adjacent")]
    check(14, "Anatomy/costume sanity: order, near/far side, tones, joints touch",
          order_ok and lr_ok and not tone_fail and not joint_fail,
          {"vertical_order_ok": order_ok, "near_left_of_far_ok": lr_ok, "tone_failures": tone_fail,
           "joints_not_touching": joint_fail})

    passed = all(c["passed"] for c in checks)
    report = {
        "schema_version": "1.0.0",
        "overall_passed": passed,
        "automated_checks_passed": sum(c["passed"] for c in checks),
        "automated_checks_total": len(checks),
        "manual_review_required": [
            "Criterion 13 (re-run without edits) is verified by running main.py twice / tests/test_pipeline.py.",
            "Criterion 14 also needs a human look at debug/boundary_overlay.png and debug/exploded_view.png: "
            "automated checks only catch gross errors (wrong side, wrong tone, broken limb).",
        ],
        "pixel_stats": {
            "source_visible_pixels_total": int((alpha_src > 0).sum()),
            "character_pixels": int(vis.sum()),
            "stray_noise_pixels_excluded": int(src.stray_mask.sum()),
            "stray_noise_max_alpha": src.report["stray_pixels_max_alpha"],
            "missing_pixels": missing,
            "duplicated_pixels": dup,
            "changed_rgba_pixels": changed,
            "alpha_composite_changed_pixels": comp_changed,
            "alpha_composite_rgb_changed_where_alpha0": comp_alpha0_rgb,
        },
        "part_tones": tones,
        "part_centroids": {k: [round(v[0], 1), round(v[1], 1)] for k, v in cent.items()},
        "part_connectivity": conn,
        "checks": checks,
        "source_analysis": src.report,
    }
    write_json(out_root / "debug" / "validation_report.json", report)
    return report
