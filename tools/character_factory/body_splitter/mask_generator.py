"""Step 6.3 — Pixel Ownership.

Every character pixel gets exactly one owner:
* fill pixels keep the label from region_detector;
* lineart, seam-cut and anti-aliased edge pixels go to the nearest part fill.
  When a line separates two parts, the whole stroke goes to the part that is in
  front (higher suggested_z_index), because that outline is drawn by the
  occluding part (chin line -> head, collar -> torso, shirt hem -> torso,
  shorts hem -> pelvis, boot collar -> boot, sleeve edge -> near arm ...).

The result is a single int16 ownership map, so double ownership is impossible
by construction; validator.py re-checks this independently from the exported PNGs.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np
from scipy import ndimage as ndi

from common import LOG, Profile, SplitterError
from image_analyzer import SourceImage
from region_detector import RegionResult


EIGHT = np.ones((3, 3), dtype=bool)


def _remove_orphan_islands(owner: np.ndarray, fill: np.ndarray, char: np.ndarray, ids, small_fill_px: int = 0) -> int:
    """Each part keeps only the 8-connected piece that holds its fill. Edge pixels in any other
    piece (specks created by per-pixel decisions) go to the nearest pixel owned by a kept piece.
    Fill pixels are never reassigned."""
    total = 0
    for _ in range(6):
        orphan = np.zeros(owner.shape, bool)
        for i in ids:
            m = owner == i
            lab, n = ndi.label(m, structure=EIGHT)
            if n <= 1:
                continue
            fill_counts = np.bincount(lab[(fill == i) & m], minlength=n + 1)
            keep = int(np.argmax(fill_counts))
            comp_sizes = np.bincount(lab.ravel(), minlength=n + 1)
            for c in range(1, n + 1):
                if c != keep and (fill_counts[c] == 0 or comp_sizes[c] <= small_fill_px):
                    orphan |= lab == c
                elif c != keep:
                    LOG.warning("Part id %d has a detached fill component (%d px); kept", i, fill_counts[c])
        if not orphan.any():
            break
        total += int(orphan.sum())
        donor = char & ~orphan
        _, (iy, ix) = ndi.distance_transform_edt(~donor, return_indices=True)
        owner[orphan] = owner[iy[orphan], ix[orphan]]
    if total:
        LOG.info("Orphan edge specks reattached: %d px", total)
    return total


def _transfer_aa_fringe(owner: np.ndarray, rgba: np.ndarray, ids, z, profile: Profile) -> int:
    """Anti-aliased fringe of a FRONT part's outline that fell on the back part's side of a cut.

    Those pixels are a blend of the front outline colour and the back fill; left on the back part
    they show up as a thin dark line across the joint as soon as the joint rotates. A back pixel is
    moved to the front part when it touches a darker pixel of that front part AND its colour is a
    convex blend of the local outline colour and the back part's local clean fill (least squares,
    small residual), so fabric fold lines and shading are not taken.
    """
    fcfg = profile.raw["lineart"].get("aa_fringe_to_front", {})
    if not fcfg.get("enabled", True):
        return 0
    rgb = rgba[..., :3].astype(np.float32)
    lum = 0.299 * rgb[..., 0] + 0.587 * rgb[..., 1] + 0.114 * rgb[..., 2]
    line_thr = profile.raw["lineart"]["luminance_threshold"]
    core = lum < 60
    win = int(round(profile.px(fcfg.get("window_px_at_1254", 11)))) | 1
    near_line = ndi.binary_dilation(lum < line_thr, iterations=3)
    z_of = {int(i): float(zz) for i, zz in zip(ids, z)}
    total = 0
    for pass_i in range(int(fcfg.get("passes", 3))):
        # first pass also takes the darker AA ramp of the line itself (lum 40..threshold); later passes
        # only lighter pixels, so a back part's own outline is never eaten more than 1 px at a corner
        min_lum = fcfg.get("first_pass_min_luminance", 40) if pass_i == 0 else line_thr
        moved = np.zeros(owner.shape, bool)
        new_owner = owner.copy()
        for b in ids:
            bm = owner == b
            clean = bm & (lum >= line_thr) & ~near_line & (rgba[..., 3] >= 250)
            cnt = ndi.uniform_filter(clean.astype(np.float32), win * 3)
            fill_rgb = np.stack([ndi.uniform_filter(rgb[..., c] * clean, win * 3) for c in range(3)], -1) / np.maximum(cnt, 1e-6)[..., None]
            for f in ids:
                if z_of[int(f)] <= z_of[int(b)]:
                    continue
                fm = owner == f
                fcore = fm & core
                if not fcore.any():
                    continue
                cnt_l = ndi.uniform_filter(fcore.astype(np.float32), win)
                line_rgb = np.stack([ndi.uniform_filter(rgb[..., c] * fcore, win) for c in range(3)], -1) / np.maximum(cnt_l, 1e-6)[..., None]
                darker_nb = np.zeros(owner.shape, bool)
                for dy in (-1, 0, 1):
                    for dx in (-1, 0, 1):
                        if dy == 0 and dx == 0:
                            continue
                        nb_f = np.roll(np.roll(fm, dy, 0), dx, 1)
                        nb_l = np.roll(np.roll(lum, dy, 0), dx, 1)
                        darker_nb |= nb_f & (nb_l < lum - 4)
                cand = bm & darker_nb & (lum >= min_lum) & (cnt > 0.02) & (cnt_l > 0.0)
                if not cand.any():
                    continue
                L, F, P = line_rgb[cand], fill_rgb[cand], rgb[cand]
                dvec = F - L
                alpha = ((P - L) * dvec).sum(1) / np.maximum((dvec * dvec).sum(1), 1e-3)
                resid = np.linalg.norm(P - (L + alpha[:, None] * dvec), axis=1)
                drop = (F.mean(1) - P.mean(1))
                tol = fcfg.get("max_blend_residual", 12)
                darker_blend = (alpha >= 0) & (alpha < 0.97) & (drop >= fcfg.get("min_luminance_drop", 6))
                # ringing: 1 px brighter than the fill on the same line->fill axis (sharpening halo)
                overshoot = (alpha > 1.03) & (alpha <= fcfg.get("max_overshoot", 1.4)) & (-drop >= 4)
                ok = (resid <= tol) & (darker_blend | overshoot)
                cy, cx = np.nonzero(cand)
                sel = (cy[ok], cx[ok])
                new_owner[sel] = f
                moved[sel] = True
        if not moved.any():
            break
        owner[:] = new_owner
        total += int(moved.sum())
    if total:
        LOG.info("AA fringe of front outlines moved to the front part: %d px", total)
    return total


@dataclass
class Ownership:
    owner: np.ndarray                       # int16 map, 0 = not part of any body part
    masks: dict[str, np.ndarray]
    report: dict[str, Any] = field(default_factory=dict)


def build(src: SourceImage, profile: Profile, regions: RegionResult) -> Ownership:
    char = src.character_mask
    fill = regions.fill_labels
    ids = np.array([p["id"] for p in profile.parts])
    z = np.array([p["suggested_z_index"] for p in profile.parts], dtype=np.float32)

    present = [i for i in ids if (fill == i).any()]
    if len(present) != len(ids):
        missing = [p["name"] for p in profile.parts if p["id"] not in present]
        raise SplitterError(f"No fill region detected for parts: {missing}")

    # distance (and nearest-pixel position) from every pixel to each part's fill
    dists, near_y, near_x = [], [], []
    for i in ids:
        d, (iy, ix) = ndi.distance_transform_edt(fill != i, return_indices=True)
        dists.append(d.astype(np.float32))
        near_y.append(iy.astype(np.int16))
        near_x.append(ix.astype(np.int16))
    dist = np.stack(dists)
    near_y, near_x = np.stack(near_y), np.stack(near_x)
    # An outline pixel can only belong to a part whose fill is within one stroke width; this keeps
    # the tip of a merged outline wedge with the limb it outlines. Pixels beyond that range for
    # every part (thick junction blobs, faint halo) fall back to plain nearest-fill.
    max_stroke = profile.px(profile.raw["lineart"].get("max_stroke_reach_px_at_1254", 13))
    order = np.argsort(dist + (dist > max_stroke) * np.float32(1e4), axis=0)
    a_idx, b_idx = order[0], order[1]

    def pick(arr, idx):
        return np.take_along_axis(arr, idx[None], 0)[0]

    d_a, d_b = pick(dist, a_idx), pick(dist, b_idx)
    yy, xx = np.mgrid[0:char.shape[0], 0:char.shape[1]]
    va = np.stack([pick(near_x, a_idx) - xx, pick(near_y, a_idx) - yy]).astype(np.float32)
    vb = np.stack([pick(near_x, b_idx) - xx, pick(near_y, b_idx) - yy]).astype(np.float32)
    na, nb = np.linalg.norm(va, axis=0), np.linalg.norm(vb, axis=0)
    cos_ab = (va * vb).sum(0) / np.maximum(na * nb, 1e-6)
    # A stroke is "shared" only when the pixel lies BETWEEN the two fills (vectors point in opposite
    # directions). Silhouette outline of the back part that merely ends near the joint keeps its owner,
    # otherwise stubs of the back part's outline would stick out of the front part when animated.
    between = cos_ab <= profile.raw["lineart"].get("shared_stroke_max_cos", -0.35)

    bias = profile.px(profile.raw["lineart"]["front_owner_bias_px_at_1254"])
    # ...and the gap between the two fills through the pixel must be one stroke wide (d_a + d_b).
    # Tips of wedges where two outlines merge at an acute angle have a larger gap and stay with
    # the part they outline, so no outline stub sticks out of the front part when animated.
    max_gap = profile.px(profile.raw["lineart"].get("shared_stroke_max_gap_px_at_1254", 13))
    take_front = (z[b_idx] > z[a_idx]) & ((d_b - d_a) <= bias) & between & ((d_a + d_b) <= max_gap)
    chosen = np.where(take_front, b_idx, a_idx)

    owner = np.zeros(char.shape, dtype=np.int16)
    edge = char & (fill == 0)
    owner[edge] = ids[chosen[edge]]
    owner[fill > 0] = fill[fill > 0]
    owner[~char] = 0

    if (char & (owner == 0)).any():
        raise SplitterError("Internal error: some character pixels have no owner")

    orphan_total = _remove_orphan_islands(owner, fill, char, ids)
    fringe_total = _transfer_aa_fringe(owner, src.rgba, ids, z, profile)
    orphan_total += _remove_orphan_islands(owner, fill, char, ids, small_fill_px=30)

    if (char & (owner == 0)).any():
        raise SplitterError("Internal error: some character pixels have no owner after cleanup")

    masks = {p["name"]: owner == p["id"] for p in profile.parts}
    counts = {k: int(v.sum()) for k, v in masks.items()}
    front_reassigned = int((edge & take_front).sum())
    LOG.info("Ownership: %d character px | edge px %d (front-owner rule moved %d)",
             int(char.sum()), int(edge.sum()), front_reassigned)
    for k, v in counts.items():
        LOG.info("  %-10s %7d px", k, v)

    return Ownership(owner=owner, masks=masks, report={
        "character_pixels": int(char.sum()),
        "fill_pixels": int((fill > 0).sum()),
        "edge_pixels_assigned_by_distance": int(edge.sum()),
        "edge_pixels_moved_to_front_part": front_reassigned,
        "front_owner_bias_px": round(float(bias), 2),
        "orphan_edge_pixels_reattached": orphan_total,
        "aa_fringe_pixels_moved_to_front_part": fringe_total,
        "pixels_per_part": counts,
    })
