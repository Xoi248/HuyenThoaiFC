"""8.4 Lineart reconstruction.

* Stroke thickness/colour are measured from the source outline (not guessed).
* `shared_stroke_copy`: where Module 01 gave a shared outline to the FRONT part, the back part
  loses its own contour there. If that stroke is a real exterior contour of the back part (it would
  show when the parts separate), the exact source pixels of the stroke are duplicated into the back
  part. Nothing between the two fills is bridged, so incidental contacts stay independent.
* Side outlines of extrapolated tubes are produced inside contour_reconstructor by continuing (or
  mirroring) the measured edge profile, so no stroke is ever drawn across a cut.
"""
from __future__ import annotations

from typing import Any

import numpy as np
from scipy import ndimage as ndi

from common import Module01, luminance


def measure_stroke(m01: Module01, part: str) -> dict[str, Any]:
    """Median outline thickness (px) of the part's external contour + mean outline colour."""
    m = m01.masks[part]
    dark = m & m01.lineart & (m01.alpha >= 200)
    bg = m01.alpha == 0
    near_bg = ndi.binary_dilation(bg, iterations=2) & dark
    # thickness ~ 2 * max inscribed distance of the dark band, sampled on the band's medial pixels
    dist = ndi.distance_transform_edt(dark)
    band = dist[near_bg | (dark & ndi.binary_dilation(near_bg, iterations=12))]
    thick = float(2 * np.percentile(band, 90)) if band.size else 0.0
    col = m01.source[dark][:, :3].mean(0) if dark.any() else np.zeros(3)
    return {"thickness_px": round(thick, 1), "color": [int(c) for c in col]}


def shared_stroke_copy(m01: Module01, back: str, front: str, allowed: np.ndarray, p: dict[str, Any], px) -> tuple[np.ndarray, np.ndarray, dict]:
    src = m01.source
    lum = luminance(src[..., :3])
    fill_thr = p.get("fill_luminance_min", 150)
    back_fill = m01.masks[back] & (lum >= fill_thr) & (m01.alpha >= 250)
    front_fill = m01.masks[front] & (lum >= fill_thr) & (m01.alpha >= 250)
    tone = p.get("front_tone")
    if tone == "skin":
        r, b = src[..., 0].astype(int), src[..., 2].astype(int)
        front_fill &= (r - b) > 45
    elif tone == "white":
        r, b = src[..., 0].astype(int), src[..., 2].astype(int)
        front_fill &= (r - b) <= 45
    d_b, (by, bx) = ndi.distance_transform_edt(~back_fill, return_indices=True)
    d_f, (fy, fx) = ndi.distance_transform_edt(~front_fill, return_indices=True)
    yy, xx = np.mgrid[0:src.shape[0], 0:src.shape[1]]
    vb = np.stack([bx - xx, by - yy]).astype(np.float32)
    vf = np.stack([fx - xx, fy - yy]).astype(np.float32)
    cos = (vb * vf).sum(0) / np.maximum(np.linalg.norm(vb, axis=0) * np.linalg.norm(vf, axis=0), 1e-6)
    stroke = (m01.masks[front] & (lum < p.get("stroke_luminance_max", 180)) & allowed
              & (cos <= -0.35) & ((d_b + d_f) <= px(p.get("max_gap_px", 14))) & (d_b > 0))
    if "rows" in p:  # optional normalized y-range restriction (from config)
        r0, r1 = int(p["rows"][0] * m01.h), int(p["rows"][1] * m01.h)
        stroke[:r0] = False
        stroke[r1:] = False
    out = np.zeros_like(src)
    out[stroke] = src[stroke]
    return out, stroke, {"new_pixels": int(stroke.sum()), "front_tone_filter": tone}
