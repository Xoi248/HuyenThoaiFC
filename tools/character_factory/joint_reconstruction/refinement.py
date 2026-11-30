"""Module 02.1 — applies the joint-aware refinement on top of the Module 02 (v1) reconstruction.

For each joint in joints_v2: the v1 reconstructed pixels near that joint are replaced by the optimised
cap region (adaptive_geometry.cap_region), cel-filled, and outlined only where the exposure analysis says
the edge can become visible. recolor_v2 targets keep the v1 shape but get the cel fill (no streaks).
Original pixels are never touched; reconstructed pixels stay under the declared occluders.
"""
from __future__ import annotations

from typing import Any

import numpy as np
from scipy import ndimage as ndi

import adaptive_geometry as ag
import joint_optimizer as jo
from common import LOG, Module01, joint_mask, luminance
from overlap_generator import allowed_region
from part_reconstructor import PartResult


def _rel_transforms(ctx: jo.JointCtx, pivot, m01: Module01) -> list:
    """Occluder motion relative to the reconstructed part for every test angle."""
    import cv2
    out = []
    part_moves = ctx.part in ctx.jc["moving"]
    for ang in list(ctx.jc["angles"]) + list(ctx.jc.get("stress_angles", [])):
        M = jo.rot(pivot, ang)
        out.append(cv2.invertAffineTransform(M) if part_moves else M)
    return out


def _paint(m01: Module01, cfg: dict[str, Any], part: str, region: np.ndarray, final_mask: np.ndarray,
           center, W: float, occluders: list[str], rel: list, outline_mode: str,
           cls_map=None, continue_internal: bool = False) -> tuple[np.ndarray, dict[str, Any]]:
    src = m01.source
    orig = m01.masks[part]
    split = None
    if continue_internal and cls_map is not None:
        split = ag.internal_boundary_line(src, orig, cls_map, center, W, cfg["global"]["lineart_luminance_threshold"])
    rgba, cinfo = ag.cel_fill(src, orig, region, center, W, cfg["cel_fill"], cfg["global"]["lineart_luminance_threshold"], split)
    if split:
        cinfo["continued_internal_boundary"] = {k: (np.round(v, 2).tolist() if isinstance(v, list) else v) for k, v in split.items()}
    E = m01.px(cfg["global"]["edge_zone_px"])
    occ_alpha = np.zeros(orig.shape, np.float32)
    for o in occluders:
        occ_alpha = np.maximum(occ_alpha, (m01.masks[o] * m01.alpha / 255.0).astype(np.float32))
    if outline_mode == "exposed_except_seam":
        import cv2
        seam = np.zeros(orig.shape, np.uint8)
        for pts in m01.seam_cuts.values():
            cv2.polylines(seam, [np.array(pts, np.int32).reshape(-1, 1, 2)], False, 1, thickness=3)
        mode_arg = seam.astype(bool)
    else:
        mode_arg = outline_mode == "exposed_silhouette_only"
    exposed = ag.exposure(region, final_mask, occ_alpha, rel, mode_arg, m01.alpha, E) if rel else np.zeros(orig.shape, bool)
    depth_src, band = ag.outline_profile(src, orig, center, W, E)
    # original dark pixels sitting on this part's cut edge (half-strokes left by Module 01)
    cut_edge = orig & ndi.binary_dilation(region, iterations=2) & (luminance(src[..., :3]) < cfg["global"]["lineart_luminance_threshold"])
    painted = ag.apply_outline(rgba, region, final_mask, exposed, depth_src, band, src, E, cut_edge)
    return rgba, {**cinfo, "exposed_boundary_px": int(exposed.sum()), "outline_px": painted,
                  "outline_band_px": int(band.sum())}


def apply_v2(m01: Module01, cfg: dict[str, Any], cls_map, v1: dict[str, PartResult], opt: dict[str, Any],
             ctxs: dict[str, jo.JointCtx]) -> tuple[dict[str, PartResult], dict[str, Any]]:
    out: dict[str, PartResult] = {}
    info: dict[str, Any] = {}
    # 1) regions per part
    regions: dict[str, list] = {n: [] for n in m01.parts}
    replaced = {n: np.zeros(m01.owner.shape, bool) for n in m01.parts}
    for name, ctx in ctxs.items():
        b = opt[name]["best"]
        pivot = np.array(b["pivot"])
        reg = ag.cap_region(ctx.base, ctx.orig, ctx.allowed, pivot, ctx.a_in, ctx.W, b["kr"], b["kd"], b["cs"],
                           trim=ctx.jc.get("trim_base", True))
        regions[ctx.part].append(("joint", name, reg, pivot, ctx))
        replaced[ctx.part] |= ctx.base
    for name, rc in cfg.get("recolor_v2", {}).items():
        part = rc["part"]
        W = m01.px(rc["limb_width_px"])
        jm = joint_mask(m01, rc["joint"])
        d = ndi.distance_transform_edt(~jm)
        reg = v1[part].new_mask & (d <= 1.2 * W)
        regions[part].append(("recolor", name, reg, np.array(np.nonzero(jm)[::-1]).mean(1), rc))
        replaced[part] |= reg

    for part, res in v1.items():
        orig = res.original_mask
        keep_v1 = res.new_mask & ~replaced[part]
        new_union = keep_v1.copy()
        for _, _, reg, _, _ in regions[part]:
            new_union |= reg
        final = orig | new_union
        rgba = res.rgba.copy()
        rgba[res.new_mask & ~keep_v1] = 0
        tinfo = dict(res.targets)
        taken = keep_v1.copy()
        for kind, name, reg, center, c in regions[part]:
            reg = reg & ~taken & ~orig
            if not reg.any():
                continue
            if kind == "joint":
                ctx = c
                rel = _rel_transforms(ctx, center, m01)
                prgba, pinfo = _paint(m01, cfg, part, reg, final, center, ctx.W, ctx.jc["occluders"], rel, ctx.jc["outline_mode"],
                                      cls_map, ctx.jc.get("continue_internal_boundary", False))
                b = opt[name]["best"]
                pinfo.update({"method": "joint_cap_v2", "occluders": ctx.jc["occluders"], "new_pixels": int(reg.sum()),
                              "pivot_v2": b["pivot"], "cap": {"kr": b["kr"], "kd": b["kd"], "cs": b["cs"]},
                              "limb_width_px": round(ctx.W, 1), "overlap_length_px": round(float(b["kd"] * ctx.W / 2 + b["cs"] * ctx.W), 1),
                              "hidden_width_px_range": None})
            else:
                import cv2
                H = float(np.ptp(np.nonzero((m01.alpha > 0) & ~m01.stray)[0]))
                rel = [np.float32([[1, 0, dx * H], [0, 1, dy * H]]) for _, dx, dy in c.get("relative_moves", [])]
                prgba, pinfo = _paint(m01, cfg, part, reg, final, center, m01.px(c["limb_width_px"]), c["occluders"], rel, "exposed")
                pinfo.update({"method": "cel_recolor_v2", "occluders": c["occluders"], "new_pixels": int(reg.sum()),
                              "overlap_length_px": None, "hidden_width_px_range": None})
            rgba[reg] = prgba[reg]
            taken |= reg
            tinfo[f"v2:{name}"] = pinfo
            LOG.info("  v2 %-22s %-16s +%6d px | outline %5d px | exposed boundary %4d px", name, pinfo["method"],
                     pinfo["new_pixels"], pinfo["outline_px"], pinfo["exposed_boundary_px"])
        rgba[~(orig | taken)] = 0
        new_mask = taken & ~orig
        assert np.array_equal(rgba[orig], m01.source[orig]), f"{part}: original pixels changed"
        out[part] = PartResult(part, orig, new_mask, rgba, tinfo)
        info[part] = {"v1_new": int(res.new_mask.sum()), "v2_new": int(new_mask.sum()),
                      "kept_from_v1": int(keep_v1.sum())}
    return out, info
