"""Module 02.1 — Adaptive joint geometry, cel fill and exposure-based lineart.

Shape  : v1 contour continuation (tube / far-arm cross-section) trimmed at the cap centre and closed by an
         ELLIPTICAL CAP centred near the test pivot (semi-axes from the limb width, per-joint ratios),
         clipped to the occluder area, morphologically smoothed. Rounded ends instead of diagonal cuts or
         trapezoids; the cap keeps coverage while the part rotates around the pivot.
Colour : cel fill. Original fill pixels near the joint are clustered by luminance into flat tones
         (shadow / base / highlight); thin fold lines are removed with a mode filter so they are NOT
         smeared into the new area; new pixels take the tone of the nearest original band, the label map is
         smoothed again, and a short blend at the seam removes the colour step against the raw pixels.
Lineart: exposure analysis. For every test transform of the joint, the occluder is moved relative to the
         part; boundary pixels of the new area that become uncovered in any test pose are EXPOSED. Only
         those get an outline, drawn with the part's own measured outline profile (colour, thickness, AA,
         indexed by depth from the silhouette). Edges that always stay under another part get no line.
"""
from __future__ import annotations

from typing import Any

import cv2
import numpy as np
from scipy import ndimage as ndi

from common import EIGHT, FOUR, luminance


# ------------------------------------------------------------------ shape
def cap_region(base: np.ndarray, orig: np.ndarray, allowed: np.ndarray, pivot, a_in, W: float,
               kr: float, kd: float, cs: float, smooth_px: int = 2, blend_ratio: float = 0.12, trim: bool = True) -> np.ndarray:
    h, w = orig.shape
    a_in = np.asarray(a_in, float)
    n = np.array([-a_in[1], a_in[0]])
    ce = np.asarray(pivot, float) + cs * W * a_in
    x0, y0 = int(max(0, ce[0] - 1.5 * W)), int(max(0, ce[1] - 1.5 * W))
    x1, y1 = int(min(w, ce[0] + 1.5 * W)), int(min(h, ce[1] + 1.5 * W))
    yy, xx = np.mgrid[y0:y1, x0:x1]
    dx, dy = xx - ce[0], yy - ce[1]
    u, v = dx * n[0] + dy * n[1], dx * a_in[0] + dy * a_in[1]
    r1, r2 = max(1.0, kr * W / 2), max(1.0, kd * W / 2)
    ell = np.zeros((h, w), bool)
    ell[y0:y1, x0:x1] = (u / r1) ** 2 + (v / r2) ** 2 <= 1.0
    # trim the v1 continuation beyond the cap centre (along the axis into the occluder)
    gy, gx = np.mgrid[0:h, 0:w]
    t = (gx - ce[0]) * a_in[0] + (gy - ce[1]) * a_in[1]
    region = ((base & (t <= 0) if trim else base) | ell) & allowed
    # smooth union: blend the cap into the continued contour (no step where the ellipse is narrower)
    blend = int(round(max(2, blend_ratio * W)))
    kb = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * blend + 1, 2 * blend + 1))
    region = cv2.morphologyEx((region | orig).astype(np.uint8), cv2.MORPH_CLOSE, kb).astype(bool) & allowed & ~orig
    if smooth_px > 0:
        k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * smooth_px + 1, 2 * smooth_px + 1))
        full = (region | orig).astype(np.uint8)
        full = cv2.morphologyEx(full, cv2.MORPH_CLOSE, k).astype(bool)
        full = ndi.binary_fill_holes(full)
        region = full & allowed & ~orig
        opened = cv2.morphologyEx(region.astype(np.uint8), cv2.MORPH_OPEN, k).astype(bool)
        region = opened | (region & ndi.binary_dilation(orig, EIGHT, iterations=2))
    # keep only pieces connected to the original part
    lab, nlab = ndi.label(region | orig, structure=EIGHT)
    keep = np.unique(lab[orig])
    region &= np.isin(lab, keep[keep > 0])
    return region


# ------------------------------------------------------------------ colour
def _mode_filter(labels: np.ndarray, valid: np.ndarray, k: int, n_lab: int) -> np.ndarray:
    acc = np.stack([ndi.uniform_filter(((labels == i) & valid).astype(np.float32), k) for i in range(1, n_lab + 1)])
    out = np.argmax(acc, 0) + 1
    out[~valid] = 0
    return out


def cel_fill(src: np.ndarray, orig: np.ndarray, new: np.ndarray, center, W: float, p: dict[str, Any],
             line_thr: float = 100, split: dict[str, Any] | None = None) -> tuple[np.ndarray, dict[str, Any]]:
    h, w = orig.shape
    lum = luminance(src[..., :3])
    gy, gx = np.mgrid[0:h, 0:w]
    near = (gx - center[0]) ** 2 + (gy - center[1]) ** 2 <= (p.get("palette_radius_ratio", 2.5) * W) ** 2
    F = orig & (src[..., 3] >= 250) & (lum >= line_thr + 30) & near
    if F.sum() < 20:
        F = orig & (src[..., 3] >= 250) & (lum >= line_thr + 30)
    X = src[F][:, :3].astype(np.float32)
    k = int(p.get("cel_tones", 4))
    # k-means in RGB (hue matters: grey-lavender fabric shading and light skin have similar luminance)
    Lx = luminance(X)
    seeds = [X[np.argmin(np.abs(Lx - q))] for q in np.quantile(Lx, np.linspace(0.1, 0.95, k))]
    cents = np.array(seeds, np.float32)
    for _ in range(25):
        lab = np.argmin(((X[:, None, :] - cents[None]) ** 2).sum(-1), 1)
        cents = np.array([X[lab == i].mean(0) if (lab == i).any() else cents[i] for i in range(k)], np.float32)
    labels = np.zeros((h, w), np.int32)
    labels[F] = np.argmin(((X[:, None, :] - cents[None]) ** 2).sum(-1), 1) + 1
    # remove thin features (fold lines, stitches) so they are not smeared into the new area
    labels = _mode_filter(labels, F, int(p.get("fold_filter_px", 7)) | 1, k)
    colors = {}
    for i in range(1, k + 1):
        sel = F & (labels == i)
        colors[i] = np.median(src[sel][:, :3], 0) if sel.any() else src[F][:, :3].mean(0)
    # new pixels: tone of the nearest original band (on the same side of a continued clothing boundary,
    # e.g. sleeve above the hem line, skin below), then smoothed again
    nl = np.zeros((h, w), np.int32)
    if split is not None:
        p0, dv = np.asarray(split["p0"], float), np.asarray(split["dir"], float)
        side = np.sign((gx - p0[0]) * dv[1] - (gy - p0[1]) * dv[0])
        for sgn in (-1, 1):
            src_l = labels * (side == sgn)
            if not (src_l > 0).any():
                src_l = labels
            _, (iy, ix) = ndi.distance_transform_edt(src_l == 0, return_indices=True)
            tgt = new & (side == sgn)
            nl[tgt] = src_l[iy[tgt], ix[tgt]]
    else:
        _, (iy, ix) = ndi.distance_transform_edt(labels == 0, return_indices=True)
        nl[new] = labels[iy[new], ix[new]]
    both = labels.copy(); both[new] = nl[new]
    sm = _mode_filter(both, (both > 0), int(p.get("band_smooth_px", 11)) | 1, k)
    nl[new] = np.where(sm[new] > 0, sm[new], nl[new])
    out = np.zeros_like(src)
    rgb = np.zeros((int(new.sum()), 3), np.float32)
    nlv = nl[new]
    for i, c in colors.items():
        rgb[nlv == i] = c
    # soft seam: blend from the nearest raw fill colour into the cel tone over a few pixels
    s_soft = p.get("seam_soften_px", 4)
    d_orig, (oy, ox) = ndi.distance_transform_edt(~F, return_indices=True)
    dn = d_orig[new]
    wgt = np.clip((dn - 1) / max(s_soft, 1), 0, 1)[:, None]
    raw = src[oy[new], ox[new]][:, :3].astype(np.float32)
    rgb = raw * (1 - wgt) + rgb * wgt
    if split is not None:                    # draw the continued line (measured thickness, AA by distance)
        p0, dv = np.asarray(split["p0"], float), np.asarray(split["dir"], float)
        yy_, xx_ = np.nonzero(new)
        dist = np.abs((xx_ - p0[0]) * dv[1] - (yy_ - p0[1]) * dv[0])
        cov = np.clip(split["thickness"] / 2 + 0.5 - dist, 0, 1)[:, None]
        rgb = rgb * (1 - cov) + np.asarray(split["color"], np.float32)[None] * cov
    out[new, :3] = np.clip(np.round(rgb), 0, 255).astype(np.uint8)
    out[new, 3] = 255
    info = {"tones": {int(i): [int(v) for v in c] for i, c in colors.items()}, "palette_pixels": int(F.sum())}
    return out, info


def internal_boundary_line(src: np.ndarray, part_mask: np.ndarray, cls_map: np.ndarray, center, W: float,
                           line_thr: float = 100) -> dict[str, Any] | None:
    """Largest internal clothing boundary (class 2, e.g. sleeve hem) of the part near the joint, fitted as a
    straight line with its measured stroke thickness and colour."""
    h, w = part_mask.shape
    gy, gx = np.mgrid[0:h, 0:w]
    near = (gx - center[0]) ** 2 + (gy - center[1]) ** 2 <= (2.5 * W) ** 2
    seed = part_mask & (cls_map == 2) & near
    if seed.sum() < 10:
        return None
    dark = part_mask & (luminance(src[..., :3]) < line_thr) & near
    # only the stroke around the class-2 pixels: the hem touches the outer contour, so a connected-component
    # pick would follow the whole arm outline
    comp = dark & ndi.binary_dilation(seed, EIGHT, iterations=3)
    lab, n = ndi.label(comp, structure=EIGHT)
    if not n:
        return None
    sizes = ndi.sum(comp, lab, range(1, n + 1))
    comp = lab == (int(np.argmax(sizes)) + 1)
    ys, xs = np.nonzero(comp)
    pts = np.stack([xs, ys], 1).astype(float)
    c = pts.mean(0)
    _, _, vt = np.linalg.svd(pts - c, full_matrices=False)
    thick = float(2 * ndi.distance_transform_edt(comp).max())
    return {"p0": c.tolist(), "dir": vt[0].tolist(), "thickness": round(thick, 1),
            "color": np.median(src[comp][:, :3], 0).tolist(), "pixels": int(comp.sum())}


# ------------------------------------------------------------------ lineart
def outline_profile(src: np.ndarray, orig: np.ndarray, center, W: float, E: float, line_thr: float = 100):
    """The part's own exterior outline band near the joint, indexed by depth from the silhouette.
    Returns (depth map, band mask) so colours can be taken from the NEAREST original outline pixel of the
    same depth (local colour, e.g. sock outline for the sock, skin outline for the thigh)."""
    h, w = orig.shape
    gy, gx = np.mgrid[0:h, 0:w]
    near = (gx - center[0]) ** 2 + (gy - center[1]) ** 2 <= (2.0 * W) ** 2
    bg = (src[..., 3] == 0)
    # depth measured to the REAL transparent background only: pixels next to a cut edge (another part) are
    # fill, not outline, and must not enter the outline band
    depth = ndi.distance_transform_edt(~bg)
    band = orig & near & (depth <= E + 1)
    return depth, band


def exposure(new: np.ndarray, final: np.ndarray, occluder_alpha: np.ndarray, rel_transforms: list,
             silhouette_only: bool, src_alpha: np.ndarray, E: float) -> np.ndarray:
    """Boundary pixels of the new area that are uncovered by the (relatively moved) occluder in any test pose."""
    h, w = new.shape
    outside = ~final
    boundary = new & ndi.binary_dilation(outside, FOUR)
    exposed = np.zeros((h, w), bool)
    for M in rel_transforms:
        cov = cv2.warpAffine(occluder_alpha, M, (w, h), flags=cv2.INTER_LINEAR, borderValue=0) if M is not None else occluder_alpha
        exposed |= boundary & (cov < 0.5)
    if silhouette_only is True:
        near_sil = ndi.distance_transform_edt(src_alpha > 0) <= E + 2
        exposed &= near_sil
    elif isinstance(silhouette_only, np.ndarray):          # mask of a seam to keep free of lines
        exposed &= ndi.distance_transform_edt(~silhouette_only) > E + 2
    # continuity along the boundary: bridge short unexposed runs so strokes do not flicker on/off
    if exposed.any():
        exposed = boundary & ndi.binary_dilation(exposed, EIGHT, iterations=6)
        lab, n = ndi.label(exposed, structure=EIGHT)
        if n:
            sizes = ndi.sum(exposed, lab, range(1, n + 1))
            exposed = np.isin(lab, np.nonzero(sizes >= 6)[0] + 1)
    return exposed


def apply_outline(rgba: np.ndarray, new: np.ndarray, final: np.ndarray, exposed: np.ndarray,
                  depth_src: np.ndarray, band: np.ndarray, src: np.ndarray, E: float,
                  orig_dark: np.ndarray | None = None) -> int:
    """Paint outline on new pixels within E of an exposed boundary, copying for each pixel the colour of the
    nearest original silhouette-band pixel with the same depth (thickness, colour and AA continue locally)."""
    if not exposed.any() or not band.any():
        return 0
    outside_exposed = ~final & ndi.binary_dilation(exposed, FOUR)
    d = ndi.distance_transform_edt(~outside_exposed)
    sel = new & (d <= E)
    if not sel.any():
        return 0
    painted = 0
    for b in range(1, int(np.ceil(E)) + 1):
        tgt = sel & (np.abs(d - b) < 0.5) if b > 1 else sel & (d < 1.5)
        srcb = band & ((np.abs(depth_src - b) < 0.5) if b > 1 else (depth_src < 1.5))
        if not tgt.any() or not srcb.any():
            continue
        from scipy.spatial import cKDTree
        sy, sx = np.nonzero(srcb)
        ty, tx = np.nonzero(tgt)
        k = int(min(15, len(sy)))
        _, idx = cKDTree(np.stack([sx, sy], 1)).query(np.stack([tx, ty], 1), k=k)
        idx = idx.reshape(len(tx), -1)
        cols = src[sy[idx], sx[idx]].astype(np.float32)        # n x k x 4
        rgba[ty, tx] = np.clip(np.round(np.median(cols, axis=1)), 0, 255).astype(np.uint8)
        if b > 1:
            rgba[tgt, 3] = 255
        painted += int(tgt.sum())
    # merge double lines: where an original (protected) half-stroke sits at the cut a few pixels inside the
    # new outline, the thin strip between the two would read as a double line -> paint it as stroke core
    if orig_dark is not None and orig_dark.any():
        d_dark = ndi.distance_transform_edt(~orig_dark)
        sandwich = new & (d <= E + 4) & (d_dark <= 4) & ~(d < 1.5)
        if sandwich.any():
            core = src[band & (np.abs(depth_src - max(2.0, E / 2.5)) < 1.0)]
            col = np.median(core[:, :3], 0) if len(core) else np.array([30, 15, 10])
            rgba[sandwich, :3] = np.clip(np.round(col), 0, 255).astype(np.uint8)
            rgba[sandwich, 3] = 255
            painted += int(sandwich.sum())
    return painted
