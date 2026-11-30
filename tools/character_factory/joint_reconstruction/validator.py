"""Section 13 / 16 — validation with PASS / FAIL / NEEDS_REVIEW.

Numbers alone do not prove reconstruction quality: checks that need eyes are reported as
NEEDS_REVIEW unless they are measurable."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image
from scipy import ndimage as ndi

from assembly_preview import LoadedPart, place, place_mask
from common import EIGHT, LOG, Module01, luminance, sha256


def _c(checks, cid, name, status, details=None):
    checks.append({"id": cid, "check": name, "status": status, "details": details})
    log = LOG.info if status == "PASS" else (LOG.warning if status == "NEEDS_REVIEW" else LOG.error)
    log("[%-12s] %s", status, f"{cid}. {name}")


def validate(m01: Module01, cfg: dict[str, Any], meta: dict[str, Any], parts: list[LoadedPart],
             mode_a: np.ndarray, comp_stats: dict[str, Any], probes: list[dict[str, Any]],
             targets_info: dict[str, Any], out_root: Path, preview_paths: list[str]) -> dict[str, Any]:
    h, w = m01.h, m01.w
    checks: list[dict[str, Any]] = []
    by = {p.name: p for p in parts}
    names = list(m01.parts)
    lum = luminance(m01.source[..., :3])

    files = [out_root / p["completed_texture_path"] for p in meta["parts"]]
    _c(checks, 1, "10 completed textures exist", "PASS" if all(f.is_file() for f in files) and len(meta["parts"]) == 10 else "FAIL")

    bad = {}
    for f in files:
        im = Image.open(f)
        a = np.array(im)[..., 3] if im.mode == "RGBA" else None
        if a is None or not (a == 0).any() or a[0, 0] or a[0, -1] or a[-1, 0] or a[-1, -1]:
            bad[f.name] = im.mode
    _c(checks, 2, "All completed PNGs are RGBA with real transparency", "FAIL" if bad else "PASS", bad or None)

    changed = {}
    for n in names:
        p = by[n]
        full = place(p, h, w)
        om = place_mask(p, p.orig, h, w)
        if not np.array_equal(om, m01.masks[n]) or not np.array_equal(full[om], m01.source[om]):
            changed[n] = int((np.any(full[om] != m01.source[om], axis=1)).sum()) if np.array_equal(om, m01.masks[n]) else "mask differs"
    _c(checks, 3, "Original visible pixels (parts_raw) preserved bit-exact", "FAIL" if changed else "PASS", changed or None)

    rec = {}
    for p in parts:
        alpha = p.rgba[..., 3] > 0
        if (p.orig & p.new).any() or not np.array_equal(alpha, p.orig | p.new):
            rec[p.name] = {"overlap": int((p.orig & p.new).sum()), "alpha_vs_masks": int((alpha != (p.orig | p.new)).sum())}
    _c(checks, 4, "Every added pixel is recorded in the reconstruction mask", "FAIL" if rec else "PASS", rec or None)

    vis = m01.source[..., 3] > 0
    diff_a = int((np.any(mode_a != m01.source, axis=2) & vis & ~m01.stray).sum())
    raw_off = {p["name"]: (p["raw_offset_inside_completed"], p["original_source_offset"], p["completed_source_offset"]) for p in meta["parts"]}
    off_bad = {n: v for n, v in raw_off.items() if [v[2][0] + v[0][0], v[2][1] + v[0][1]] != list(v[1])}
    _c(checks, 5, "Source offsets exact (mode A protected restore == source)", "PASS" if diff_a == 0 and not off_bad else "FAIL",
       {"mode_a_changed_pixels": diff_a, "offset_errors": off_bad or None})

    outside = {}
    for n in names:
        p = by[n]
        newm = place_mask(p, p.new, h, w)
        occ = np.zeros((h, w), bool)
        for o in cfg["parts"][n].get("occluders", []):
            occ |= m01.masks[o] & (m01.alpha >= cfg["global"]["occluder_min_alpha"])
        out = int((newm & ~occ).sum())
        if out:
            outside[n] = out
    _c(checks, 6, "No added background: new pixels only under declared occluders (alpha>=occluder_min_alpha)", "FAIL" if outside else "PASS", outside or None)

    frag = {}
    for p in parts:
        lab, k = ndi.label(p.rgba[..., 3] > 0, structure=EIGHT)
        if k != 1:
            frag[p.name] = int(k)
    _c(checks, 7, "No stray pixels: each completed part is one 8-connected piece (arms, legs+socks continuous)",
       "FAIL" if frag else "PASS", frag or None)

    sig = cfg["motion_probe"]["max_gap_pixels_significant"]
    worst = {r["probe"]: {"completed": r["max_completed_gap_pixels"], "baseline": r["max_raw_gap_pixels"],
                          "status": r["status"]} for r in probes}
    gap_fail = {k: v for k, v in worst.items() if v["completed"] > sig and v["status"] != "INFO"}
    _c(checks, 8, f"No significant joint gaps in motion probe (<= {sig} px per case)",
       "PASS" if not gap_fail else "NEEDS_REVIEW", {"per_probe_max_gap": worst, "above_threshold": gap_fail or None})

    # artificial outline at cuts: dark NEW pixels hugging the cut that do not continue an existing outline
    art, intended = {}, {}
    for n in names:
        p = by[n]
        newm = place_mask(p, p.new, h, w)
        orig = m01.masks[n]
        cut = orig & ndi.binary_dilation(newm, EIGHT) & ~ndi.binary_erosion(orig, EIGHT)
        dark_new = newm & (luminance(place(p, h, w)[..., :3]) < 100)
        own_dark = orig & m01.lineart
        near_cut = ndi.binary_dilation(cut, iterations=2)
        cont = ndi.binary_dilation(own_dark, iterations=4)
        bad_px = dark_new & near_cut & ~cont
        pol = cfg["parts"][n].get("lineart_policy", "continue_existing_outlines")
        if pol == "continue_existing_outlines":
            if bad_px.sum() > 25:
                art[n] = int(bad_px.sum())
        elif bad_px.any():
            intended[n] = {"policy": pol, "new_contour_pixels_next_to_cut": int(bad_px.sum())}
    _c(checks, 9, "No artificial dark outline drawn along cut boundaries", "FAIL" if art else "PASS",
       {"violations": art or None, "intentional_exterior_contours": intended or None})

    joins = {}
    for back, front in (("pelvis", "arm_near"), ("arm_far", "pelvis"), ("torso", "head")):
        newm = place_mask(by[back], by[back].new, h, w)
        k = int((newm & m01.masks[front]).sum())
        if k:
            joins[f"{back} under {front}"] = k
    head_new = int(by["head"].new.sum())
    _c(checks, 10, "No hand-to-shorts or head-to-shoulder bridging", "PASS" if not joins and head_new == 0 else "FAIL",
       {"bridges": joins or None, "head_new_pixels": head_new})

    shape_ok = comp_stats["unexplained_pixels"] == 0 and comp_stats["silhouette_added_pixels"] == 0 and comp_stats["silhouette_lost_pixels"] == 0
    _c(checks, 11, "Idle actual layer composite == source except explained sub-visible differences",
       "PASS" if shape_ok and comp_stats["rgb_max_difference"] <= 255 - cfg["global"]["occluder_min_alpha"] else "FAIL",
       dict(comp_stats, rgb_bound=f"<= 255 - occluder_min_alpha = {255 - cfg['global']['occluder_min_alpha']} (max bleed of a 240-alpha front pixel)"))

    neck = {t: targets_info["neck"][t]["overlap_length_px"] for t in ("neck_up", "neck_down")}
    neck_ok = neck["neck_up"] >= m01.px(25) and neck["neck_down"] >= m01.px(20)
    _c(checks, 12, "Neck has overlap under head and inside shirt", "PASS" if neck_ok else "FAIL", neck)

    fa = targets_info["arm_far"]["arm_far_hidden"]
    _c(checks, 13, "Far arm hidden area completed (sleeve + upper arm behind torso)",
       "NEEDS_REVIEW" if fa["new_pixels"] > 0 else "FAIL",
       {"new_pixels": fa["new_pixels"], "hidden_width_px_range": fa["hidden_width_px_range"],
        "why_review": "shape behind the torso is inferred (no source evidence in the image); needs a human look in motion"})

    sock = {}
    for leg, boot in (("leg_near", "boot_near"), ("leg_far", "boot_far")):
        p = by[leg]
        orig = m01.masks[leg]
        cut = orig & ndi.binary_dilation(m01.masks[boot], EIGHT)
        alpha = place(p, h, w)[..., 3] > 0
        near_cut = ndi.distance_transform_edt(~cut) <= m01.px(25)
        # a notch = transparent pixel BETWEEN the sock's left and right contour (row span) inside the boot
        notch = np.zeros((h, w), bool)
        for y in np.unique(np.nonzero(near_cut & m01.masks[boot])[0]):
            xs = np.nonzero(alpha[y])[0]
            if len(xs):
                notch[y, xs.min():xs.max() + 1] = ~alpha[y, xs.min():xs.max() + 1]
        # only where the boot is near-opaque: under the boot's semi-transparent silhouette fringe nothing
        # may be added without changing the Idle silhouette
        notch &= m01.masks[boot] & near_cut & (m01.alpha >= cfg["global"]["occluder_min_alpha"])
        ny, nx = np.nonzero(notch)
        sock[leg] = {"cut_pixels": int(cut.sum()), "notch_pixels_between_sock_contours": int(notch.sum()),
                     "notch_locations": [[int(a), int(b)] for a, b in zip(nx[:10], ny[:10])]}
    # tolerance: a residual 1-2 px between an original outline tail and the AA edge of the extension
    sock_ok = all(v["notch_pixels_between_sock_contours"] <= 5 for v in sock.values())
    _c(checks, 14, "Sock bottom no longer notched along the boot collar", "PASS" if sock_ok else "FAIL", sock)

    req = ["id", "name", "raw_texture_path", "completed_texture_path", "original_bounding_box", "completed_bounding_box",
           "original_source_offset", "completed_source_offset", "original_visible_mask_path", "reconstruction_mask_path",
           "final_alpha_mask_path", "original_pixel_count", "reconstructed_pixel_count", "reconstruction_method",
           "occluding_parts", "suggested_joint_regions", "confidence", "known_limitations"]
    miss = {p["name"]: [k for k in req if k not in p] for p in meta["parts"]}
    miss = {k: v for k, v in miss.items() if v}
    _c(checks, 15, "Metadata sufficient for Module 03 assembly", "FAIL" if miss else "PASS", miss or None)

    absent = [p for p in preview_paths if not (out_root / p).is_file()]
    _c(checks, 16, "All previews generated", "FAIL" if absent else "PASS", absent or None)

    src_ok = sha256(m01.source_path) == m01.body_parts["source_sha256"]
    m01_ok = all((m01.root / m01.parts[n]["texture_path"]).is_file() for n in names)
    _c(checks, 17, "Source image and Module 01 outputs untouched", "PASS" if src_ok and m01_ok else "FAIL")

    _c(checks, 18, "Visual quality of reconstructed regions", "NEEDS_REVIEW",
       "Automated checks cannot judge style; see debug/reconstruction/before_after.png and motion_probe_sheet.png")

    statuses = [c["status"] for c in checks]
    overall = "FAIL" if "FAIL" in statuses else ("NEEDS_REVIEW" if "NEEDS_REVIEW" in statuses else "PASS")
    return {"overall_status": overall,
            "counts": {s: statuses.count(s) for s in ("PASS", "NEEDS_REVIEW", "FAIL")},
            "checks": checks}
