"""8.2 Color reconstruction: premultiplied bilinear sampling, robust multi-slice sampling,
and per-part palette analysis (outline / shadow / base / highlight)."""
from __future__ import annotations

from typing import Any

import numpy as np
from scipy import ndimage as ndi

from common import luminance


class Sampler:
    """Bilinear sampler on a premultiplied RGBA canvas (0..1). Sampling outside the part returns
    transparent, so anti-aliased edges are reproduced instead of smeared."""

    def __init__(self, rgba_u8: np.ndarray):
        a = rgba_u8[..., 3:4].astype(np.float32) / 255.0
        self.pm = np.concatenate([rgba_u8[..., :3].astype(np.float32) / 255.0 * a, a], axis=2)

    def sample(self, xs: np.ndarray, ys: np.ndarray) -> np.ndarray:
        coords = np.stack([ys.ravel(), xs.ravel()])
        out = np.stack([ndi.map_coordinates(self.pm[..., c], coords, order=1, mode="constant", cval=0.0)
                        for c in range(4)], axis=-1)
        return out.reshape(xs.shape + (4,))


def median_premult(samples: np.ndarray) -> np.ndarray:
    """samples: K x N x 4 premultiplied -> N x 4. Median per channel is robust to a fold line
    or speck crossing one of the reference slices."""
    return np.median(samples, axis=0)


def premult_to_u8(pm: np.ndarray) -> np.ndarray:
    a = np.clip(pm[..., 3], 0.0, 1.0)
    rgb = np.where(a[..., None] > 1e-4, pm[..., :3] / np.maximum(a[..., None], 1e-4), 0.0)
    out = np.concatenate([np.clip(rgb, 0, 1), a[..., None]], axis=-1)
    return np.round(out * 255.0).astype(np.uint8)


def palette(rgba: np.ndarray, mask: np.ndarray, line_thr: float) -> dict[str, Any]:
    """Classify a part's opaque pixels into outline / shadow / base / highlight by luminance."""
    sel = mask & (rgba[..., 3] >= 200)
    px = rgba[sel][:, :3].astype(np.float32)
    if not len(px):
        return {}
    lum = luminance(px)
    outline = px[lum < line_thr]
    fill = px[lum >= line_thr + 40]  # skip anti-aliased outline transition
    out: dict[str, Any] = {"outline": _mean(outline), "outline_pixel_ratio": round(float(len(outline) / len(px)), 4)}
    if len(fill):
        fl = luminance(fill)
        q = np.quantile(fl, [0.15, 0.5, 0.97])
        out["shadow"] = _mean(fill[fl <= q[0]])
        out["base"] = _mean(fill[(fl > q[0]) & (fl < q[2])])
        out["highlight"] = _mean(fill[fl >= q[2]])
    return out


def _mean(a: np.ndarray):
    return [int(round(v)) for v in a.mean(0)] if len(a) else None
