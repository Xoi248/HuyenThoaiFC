"""Module 02.1 — joint gap detection v2.

A pixel is a JOINT GAP only if all of these hold in the transformed, fully composited pose:
  1. it is transparent in the actual layer composite (alpha < gap_alpha);
  2. it lies inside the joint CORE (disc of core_ratio x LIMB width around the test pivot) — the armpit or
     crotch opening further away is legitimate space, not a joint gap;
  3. it is close to an OPEN cut edge of the joint (boundary classes 3 artificial_cut / 4 occluded_boundary
     of either joint part, moved with its part) — i.e. where a texture was cut, not a real contour;
  4. it lies BETWEEN the two joint parts: the nearest pixels of part A and part B are on opposite sides
     (cos <= between_cos) and the opening is not wider than max_gap_ratio x joint width.
This excludes the legitimate space between arm and torso, between the legs, silhouette changes caused by
the rotation itself, and comparisons against the Idle silhouette. Semi-transparent pixels that satisfy
2-4 are reported separately as anti-aliasing (aa_pixels), and components smaller than min_component are
dropped as AA noise.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import cv2
import numpy as np
from scipy import ndimage as ndi

from common import FOUR, Module01, joint


def open_edges(m01: Module01, cls_map: np.ndarray, a: str, b: str) -> dict[str, np.ndarray]:
    """Open cut-edge pixels of a and b at their mutual joint (boundary classes 3/4)."""
    out = {}
    for me, other in ((a, b), (b, a)):
        m = m01.masks[me]
        near_other = ndi.binary_dilation(m01.masks[other], FOUR, iterations=2)
        out[me] = m & near_other & np.isin(cls_map, (3, 4))
    return out


def warp_mask(mask_f: np.ndarray, M: np.ndarray | None) -> np.ndarray:
    if M is None:
        return mask_f
    h, w = mask_f.shape
    return cv2.warpAffine(mask_f, M, (w, h), flags=cv2.INTER_LINEAR, borderValue=0)


def warp_points(xs: np.ndarray, ys: np.ndarray, M: np.ndarray | None):
    if M is None:
        return xs.astype(np.float64), ys.astype(np.float64)
    return M[0, 0] * xs + M[0, 1] * ys + M[0, 2], M[1, 0] * xs + M[1, 1] * ys + M[1, 2]


@dataclass
class JointGapEvaluator:
    m01: Module01
    a: str
    b: str
    center: tuple[float, float]
    width: float            # LIMB width at the joint (not the contact length)
    edges: dict[str, np.ndarray]
    p: dict[str, Any]

    @classmethod
    def build(cls, m01: Module01, cls_map: np.ndarray, joint_name: str, center, limb_width: float, p: dict[str, Any]):
        j = joint(m01, joint_name)
        a, b = j["parts"]
        return cls(m01, a, b, (float(center[0]), float(center[1])), float(m01.px(limb_width)),
                   open_edges(m01, cls_map, a, b), p)

    def window(self) -> tuple[int, int, int, int]:
        R = self.roi_radius()
        cx, cy = self.center
        h, w = self.m01.h, self.m01.w
        return (max(0, int(cx - R - 4)), max(0, int(cy - R - 4)), min(w, int(cx + R + 5)), min(h, int(cy + R + 5)))

    def roi_radius(self) -> float:
        """Joint core: only the region around the pivot where the two parts must stay connected."""
        return max(self.m01.px(self.p.get("roi_min_px", 40)), self.p.get("core_ratio", 0.75) * self.width)

    def evaluate(self, alpha_layers: dict[str, np.ndarray], transforms: dict[str, np.ndarray | None]) -> dict[str, Any]:
        """alpha_layers: name -> float32 HxW alpha (0..1) in source coordinates (untransformed)."""
        x0, y0, x1, y1 = self.window()
        comp_t = np.ones((y1 - y0, x1 - x0), np.float32)            # product of (1 - alpha)
        solid = {}
        for n, al in alpha_layers.items():
            wa = warp_mask(al, transforms.get(n))[y0:y1, x0:x1]
            comp_t *= (1.0 - wa)
            if n in (self.a, self.b):
                solid[n] = wa >= 0.5
        comp = 1.0 - comp_t
        H, W = comp.shape
        yy, xx = np.mgrid[y0:y1, x0:x1]
        R = self.roi_radius()
        roi = (xx - self.center[0]) ** 2 + (yy - self.center[1]) ** 2 <= R * R

        # moved open edges
        edge_img = np.zeros((H, W), bool)
        for n in (self.a, self.b):
            ys, xs = np.nonzero(self.edges[n])
            ex, ey = warp_points(xs, ys, transforms.get(n))
            ex, ey = np.round(ex).astype(int) - x0, np.round(ey).astype(int) - y0
            ok = (ex >= 0) & (ex < W) & (ey >= 0) & (ey < H)
            edge_img[ey[ok], ex[ok]] = True
        d_open = ndi.distance_transform_edt(~edge_img) if edge_img.any() else np.full((H, W), np.inf)
        D = float(np.clip(self.p.get("open_edge_ratio", 0.25) * self.width, self.m01.px(8), self.m01.px(30)))

        da, (ay, ax) = ndi.distance_transform_edt(~solid[self.a], return_indices=True)
        db, (by, bx) = ndi.distance_transform_edt(~solid[self.b], return_indices=True)
        gy, gx = np.mgrid[0:H, 0:W]
        va = np.stack([ax - gx, ay - gy]).astype(np.float32)
        vb = np.stack([bx - gx, by - gy]).astype(np.float32)
        cos = (va * vb).sum(0) / np.maximum(np.linalg.norm(va, axis=0) * np.linalg.norm(vb, axis=0), 1e-6)
        geom = (roi & (d_open <= D) & (cos <= self.p.get("between_cos", -0.3))
                & ((da + db) <= self.p.get("max_gap_ratio", 0.5) * self.width))
        gap = geom & (comp < self.p.get("gap_alpha", 0.25))
        aa = geom & (comp >= self.p.get("gap_alpha", 0.25)) & (comp < 0.75)
        lab, n = ndi.label(gap, structure=np.ones((3, 3)))
        if n:
            sizes = ndi.sum(gap, lab, range(1, n + 1))
            keep = np.nonzero(sizes >= self.p.get("min_component", 3))[0] + 1
            gap = np.isin(lab, keep)
            n = len(keep)
        return {"gap_pixels": int(gap.sum()), "aa_pixels": int(aa.sum()), "components": int(n),
                "gap_mask": gap, "window": (x0, y0, x1, y1), "open_edge_dist_px": round(D, 1)}
