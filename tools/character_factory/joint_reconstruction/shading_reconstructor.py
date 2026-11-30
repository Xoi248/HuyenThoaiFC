"""8.3 Shading reconstruction helpers.

Cel bands are continued by the slice-profile sampling in contour_reconstructor (no blur, no
gradient synthesis). This module only cleans and measures:
* `despeckle_new_pixels`: removes tiny detached islands of NEW pixels (never touches originals);
* `continuity`: colour step between original edge pixels and the new pixels touching them,
  used in the report to flag shading discontinuities.
"""
from __future__ import annotations

import numpy as np
from scipy import ndimage as ndi

from common import EIGHT, FOUR


def despeckle_new_pixels(rgba: np.ndarray, orig: np.ndarray, new: np.ndarray, min_size: int = 12) -> int:
    lab, n = ndi.label(new, structure=EIGHT)
    if n == 0:
        return 0
    sizes = ndi.sum(new, lab, range(1, n + 1))
    touch = ndi.binary_dilation(orig, structure=EIGHT)
    touching = ndi.maximum(touch, lab, range(1, n + 1)).astype(bool)
    removed = 0
    for i, (sz, tc) in enumerate(zip(sizes, touching), start=1):
        if sz < min_size and not tc:
            m = lab == i
            rgba[m] = 0
            new[m] = False
            removed += int(sz)
    return removed


def continuity(rgba: np.ndarray, orig: np.ndarray, new: np.ndarray) -> dict:
    """Mean / p95 RGB difference across the original->new seam (opaque pixels only)."""
    op = rgba[..., 3] >= 200
    diffs = []
    for dy, dx in ((0, 1), (1, 0), (0, -1), (-1, 0)):
        a = np.roll(np.roll(new & op, dy, 0), dx, 1)        # new pixel shifted onto its neighbour
        pair = a & orig & op
        if not pair.any():
            continue
        src = np.roll(np.roll(rgba, dy, 0), dx, 1)
        diffs.append(np.abs(src[pair][:, :3].astype(int) - rgba[pair][:, :3].astype(int)).max(1))
    if not diffs:
        return {"seam_pixels": 0}
    d = np.concatenate(diffs)
    return {"seam_pixels": int(len(d)), "mean_rgb_step": round(float(d.mean()), 2),
            "p95_rgb_step": round(float(np.percentile(d, 95)), 1)}


def close_seam_gaps(rgba: np.ndarray, orig: np.ndarray, new: np.ndarray, allowed: np.ndarray, radius: int = 2) -> int:
    """Fill thin slivers / pinholes left between original and reconstructed pixels (e.g. where the
    original contour bulges just above the cut and the fitted extension starts slightly inside).
    Only pixels inside `allowed` (under the occluders) are filled, with the colour of the nearest
    pixel of the same part — originals are never modified."""
    import cv2
    final = orig | new
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * radius + 1, 2 * radius + 1))
    closed = cv2.morphologyEx(final.astype(np.uint8), cv2.MORPH_CLOSE, k).astype(bool)
    holes = ndi.binary_fill_holes(final) & ~final
    lab, n = ndi.label(holes)
    if n:
        sizes = ndi.sum(holes, lab, range(1, n + 1))
        holes = np.isin(lab, np.nonzero(sizes <= 200)[0] + 1)
    gaps = (closed | holes) & ~final & allowed
    if not gaps.any():
        return 0
    _, (iy, ix) = ndi.distance_transform_edt(~final, return_indices=True)
    rgba[gaps] = rgba[iy[gaps], ix[gaps]]
    new |= gaps
    return int(gaps.sum())
