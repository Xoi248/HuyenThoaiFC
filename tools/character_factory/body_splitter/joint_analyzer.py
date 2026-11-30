"""Step 6.5 — Joint Boundary Analysis (record only, no inpainting).

For each configured joint it records where the two parts touch, which part is
in front, whether the boundary follows black lineart or a seam cut, and the
zone Module 02 will have to reconstruct (back-part content hidden under the
front part) so the joint can overlap when it rotates.
"""
from __future__ import annotations

import itertools
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image
from scipy import ndimage as ndi

from common import LOG, Profile, SplitterError
from image_analyzer import SourceImage
from mask_generator import Ownership
from region_detector import RegionResult

FOUR = ndi.generate_binary_structure(2, 1)


def _contact(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    return (a & ndi.binary_dilation(b, FOUR)) | (b & ndi.binary_dilation(a, FOUR))


def _ordered_polyline(ys: np.ndarray, xs: np.ndarray, max_pts: int) -> list[list[float]]:
    pts = np.stack([xs, ys], 1).astype(np.float64)
    c = pts.mean(0)
    if len(pts) < 3:
        return [[round(float(x), 1), round(float(y), 1)] for x, y in pts]
    _, _, vt = np.linalg.svd(pts - c, full_matrices=False)
    t = (pts - c) @ vt[0]
    bins = np.linspace(t.min(), t.max() + 1e-6, min(max_pts, max(2, len(pts) // 4)) + 1)
    idx = np.digitize(t, bins) - 1
    out = []
    for i in range(len(bins) - 1):
        sel = pts[idx == i]
        if len(sel):
            m = sel.mean(0)
            out.append([round(float(m[0]), 1), round(float(m[1]), 1)])
    return out


def _bbox(mask: np.ndarray) -> list[int] | None:
    ys, xs = np.nonzero(mask)
    if not len(xs):
        return None
    return [int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1]


def analyze(src: SourceImage, profile: Profile, own: Ownership, regions: RegionResult,
            out_root: Path) -> dict[str, Any]:
    w, h = src.width, src.height
    jcfg = profile.raw["joint_analysis"]
    overlap = max(1, int(round(profile.px(jcfg["suggested_overlap_px_at_1254"]))))
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * overlap + 1, 2 * overlap + 1))
    mask_dir = out_root / "metadata" / "joint_masks"
    mask_dir.mkdir(parents=True, exist_ok=True)

    joints = []
    for j in profile.raw["joints"]:
        a, b = j["parts"]
        ma, mb = own.masks[a], own.masks[b]
        contact = _contact(ma, mb)
        n = int(contact.sum())
        front, back = (a, b) if profile.z_of(a) > profile.z_of(b) else (b, a)
        entry: dict[str, Any] = {"name": j["name"], "parts": [a, b], "adjacent": n > 0,
                                 "front_part": front, "back_part": back}
        if n == 0:
            LOG.error("Joint %s: parts %s and %s do not touch", j["name"], a, b)
            entry["error"] = "parts do not touch"
            joints.append(entry)
            continue

        ys, xs = np.nonzero(contact)
        poly = _ordered_polyline(ys, xs, jcfg["max_polyline_points"])
        length = float(sum(np.hypot(p[0] - q[0], p[1] - q[1]) for p, q in zip(poly, poly[1:])))
        on_line = float((contact & regions.lineart_mask).sum() / n)
        on_cut = float((contact & ndi.binary_dilation(regions.cut_mask, iterations=2)).sum() / n)
        back_contact = contact & own.masks[back]
        back_edge_lineart = float((back_contact & regions.lineart_mask).sum() / max(1, back_contact.sum()))

        # Zone Module 02 must paint for the back part: hidden under the front part near the joint.
        near_joint = cv2.dilate(contact.astype(np.uint8), kernel).astype(bool)
        zone = near_joint & own.masks[front]
        zone_path = mask_dir / f"{j['name']}_reconstruction_zone.png"
        Image.fromarray((zone * 255).astype(np.uint8)).save(zone_path)
        contact_path = mask_dir / f"{j['name']}_boundary.png"
        Image.fromarray((contact * 255).astype(np.uint8)).save(contact_path)

        bb = _bbox(contact)
        zb = _bbox(zone)
        entry.update({
            "boundary_type": "seam_cut" if on_cut > 0.2 else ("lineart" if on_line > 0.3 else "fill_contact"),
            "boundary_pixel_count": n,
            "boundary_length_px": round(length, 1),
            "boundary_bbox": bb,
            "boundary_bbox_normalized": [round(bb[0] / w, 5), round(bb[1] / h, 5), round(bb[2] / w, 5), round(bb[3] / h, 5)],
            "boundary_centroid": [round(float(xs.mean()), 1), round(float(ys.mean()), 1)],
            "boundary_polyline": poly,
            "boundary_endpoints": [poly[0], poly[-1]],
            "lineart_ratio": round(on_line, 3),
            "seam_cut_ratio": round(on_cut, 3),
            "back_part_edge_lineart_ratio": round(back_edge_lineart, 3),
            "boundary_mask_path": str(contact_path.relative_to(out_root)).replace("\\", "/"),
            "reconstruction": {
                "target_part": back,
                "reason": f"'{back}' is hidden under '{front}' at this joint; it needs painted overlap so the joint does not open when rotating.",
                "zone_pixel_count": int(zone.sum()),
                "zone_bbox": zb,
                "zone_mask_path": str(zone_path.relative_to(out_root)).replace("\\", "/"),
                "suggested_overlap_px": overlap,
                "do_not_close_with_black_outline": True,
                "status": "pending_module_02",
            },
        })
        LOG.info("Joint %-20s front=%-9s type=%-9s contact=%5d px length=%.0f px",
                 j["name"], front, entry["boundary_type"], n, length)
        joints.append(entry)

    # all adjacencies (including non-anatomical ones such as hand-over-shorts) for information
    others = []
    configured = {tuple(sorted(j["parts"])) for j in profile.raw["joints"]}
    for a, b in itertools.combinations(profile.part_names, 2):
        if tuple(sorted((a, b))) in configured:
            continue
        n = int(_contact(own.masks[a], own.masks[b]).sum())
        if n:
            others.append({"parts": [a, b], "boundary_pixel_count": n,
                           "front_part": a if profile.z_of(a) > profile.z_of(b) else b})

    return {"joints": joints, "other_adjacencies": others}
