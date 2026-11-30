"""Runs the per-part reconstruction targets from the config and assembles completed textures.

Invariant: original visible pixels are copied verbatim and never overwritten; reconstructed
pixels only fill pixels the part did not own, under its declared occluders.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import cv2
import numpy as np

import contour_reconstructor as cr
import lineart_generator as lg
import shading_reconstructor as sr
from common import LOG, Module01, ReconError, joint_mask, unit
from overlap_generator import allowed_region


@dataclass
class PartResult:
    name: str
    original_mask: np.ndarray
    new_mask: np.ndarray
    rgba: np.ndarray                       # full-canvas completed texture
    targets: dict[str, Any] = field(default_factory=dict)


def _direction(m01: Module01, spec) -> np.ndarray:
    if isinstance(spec, list):
        return unit(spec)
    part = spec["auto_axis_of_part"]
    ys, xs = np.nonzero(m01.masks[part] & (m01.alpha >= 200))
    pts = np.stack([xs, ys], 1).astype(np.float64)
    _, _, vt = np.linalg.svd(pts - pts.mean(0), full_matrices=False)
    a = vt[0]
    want_down = spec["sign"] == "down"
    if (a[1] > 0) != want_down:
        a = -a
    return unit(a)


def _boundary_points(m01: Module01, spec) -> tuple[np.ndarray, np.ndarray]:
    if "joint" in spec:
        m = joint_mask(m01, spec["joint"])
        if "rows_norm" in spec:                       # sub-segment of a long contact (normalized y range)
            r0, r1 = int(spec["rows_norm"][0] * m01.h), int(spec["rows_norm"][1] * m01.h)
            m[:r0] = False
            m[r1:] = False
        if "exclude_seam_cut" in spec:
            pts = np.array(m01.seam_cuts[spec["exclude_seam_cut"]], np.int32)
            canvas = np.zeros(m01.owner.shape, np.uint8)
            cv2.polylines(canvas, [pts.reshape(-1, 1, 2)], False, 1, thickness=int(m01.px(spec.get("exclude_width_px", 14))))
            m &= ~canvas.astype(bool)
        ys, xs = np.nonzero(m)
        if len(xs) < 10:
            raise ReconError(f"boundary {spec} selects too few pixels")
        return xs, ys
    if "seam_cut" in spec:
        pts = np.array(m01.seam_cuts[spec["seam_cut"]], np.int32)
        canvas = np.zeros(m01.owner.shape, np.uint8)
        cv2.polylines(canvas, [pts.reshape(-1, 1, 2)], False, 1, thickness=3)
        ys, xs = np.nonzero(canvas)
        return xs, ys
    raise ReconError(f"unknown boundary spec {spec}")


def silhouette_outline(m01: Module01, occluders: list[str], band_px: float, g: dict[str, Any]) -> np.ndarray:
    from scipy import ndimage as ndi
    bg = (m01.alpha == 0) | m01.stray
    near_bg = ndi.distance_transform_edt(~bg) <= m01.px(band_px)
    occ = np.zeros(m01.owner.shape, bool)
    for o in occluders:
        occ |= m01.masks[o]
    return occ & m01.lineart & near_bg & (m01.alpha >= g["occluder_min_alpha"])


def run_target(m01: Module01, name: str, t: dict[str, Any], g: dict[str, Any]):
    part = t["part"]
    allowed = allowed_region(m01, part, t["occluders"], g["occluder_min_alpha"])
    if t["method"] == "tube":
        d = _direction(m01, t["direction"])
        xs, ys = _boundary_points(m01, t["boundary"])
        params = dict(t, name=name)
        params.setdefault("edge_zone_px", g["edge_zone_px"])
        res = cr.tube_extrapolate(m01.part_canvas(part), m01.masks[part], (xs, ys), allowed, d, params, m01.px)
        return res.rgba, res.mask, res.info
    if t["method"] == "far_arm":
        jm = joint_mask(m01, t["boundary"]["joint"])
        ys, _ = np.nonzero(jm)
        res = cr.far_arm_hidden(m01.part_canvas(part), m01.masks[part], allowed,
                                (int(ys.min()), int(ys.max())), t, m01.px)
        return res.rgba, res.mask, res.info
    if t["method"] == "shared_stroke_copy":
        rgba, mask, info = lg.shared_stroke_copy(m01, part, t["front"], allowed, t, m01.px)
        return rgba, mask, info
    raise ReconError(f"unknown method {t['method']}")


def reconstruct_all(m01: Module01, cfg: dict[str, Any]) -> dict[str, PartResult]:
    g = cfg["global"]
    results: dict[str, PartResult] = {}
    for part, pcfg in cfg["parts"].items():
        orig = m01.masks[part]
        rgba = m01.part_canvas(part)
        new = np.zeros(orig.shape, bool)
        tinfo = {}
        for tname in pcfg.get("targets", []):
            t = cfg["targets"][tname]
            if t["part"] != part:
                raise ReconError(f"target {tname} belongs to {t['part']}, listed under {part}")
            t_rgba, t_mask, info = run_target(m01, tname, t, g)
            t_mask &= ~orig & ~new           # never overwrite originals or an earlier target
            if t.get("inherit_silhouette_outline"):
                # where the extension coincides with the occluder's exterior silhouette outline, the
                # outline IS the shared silhouette (shoulder line = sleeve top): reuse the exact pixels
                sil = silhouette_outline(m01, t["occluders"], t.get("silhouette_band_px", 14), g)
                inh = t_mask & sil
                t_rgba[inh] = m01.source[inh]
                info["silhouette_outline_inherited_px"] = int(inh.sum())
            rgba[t_mask] = t_rgba[t_mask]
            new |= t_mask
            info["new_pixels_kept"] = int(t_mask.sum())
            info["method"] = t["method"]
            info["occluders"] = t["occluders"]
            tinfo[tname] = info
            LOG.info("  %-22s %-18s +%6d px", tname, t["method"], int(t_mask.sum()))
        if new.any():
            allowed_all = np.zeros(orig.shape, bool)
            for tname in pcfg.get("targets", []):
                allowed_all |= allowed_region(m01, part, cfg["targets"][tname]["occluders"], g["occluder_min_alpha"])
            closed = sr.close_seam_gaps(rgba, orig, new, allowed_all, int(round(m01.px(g.get("seam_gap_close_radius_px", 2)))))
            if closed:
                LOG.info("  %-22s closed %d sliver/pinhole px at the seam", part, closed)
                tinfo["seam_gap_close"] = {"method": "seam_gap_close", "new_pixels": closed, "occluders": None}
            fixed = sr.despeckle_new_pixels(rgba, orig, new)
            if fixed:
                LOG.info("  %-22s despeckled %d isolated new pixels", part, fixed)
        assert np.array_equal(rgba[orig], m01.source[orig]), f"{part}: original pixels changed"
        results[part] = PartResult(part, orig, new, rgba, tinfo)
        LOG.info("%-10s original %7d px | reconstructed %6d px | method %s",
                 part, int(orig.sum()), int(new.sum()), pcfg["method"])
    return results
