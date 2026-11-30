"""Section 6 — boundary classification for every part's ORIGINAL edge pixels.

Classes
  1 external_contour            edge against transparent background (keep as is)
  2 internal_clothing_boundary  outline inside a part separating skin and clothing (sleeve hem, sock top)
  3 artificial_cut              Module 01 seam cut where the artwork has no outline (shoulder seams)
  4 occluded_boundary           edge where a FRONT part covers this part -> extrapolate under it
  5 covering_edge               this part is the front one at a joint (its outline covers the other)
  6 incidental_contact          pose contact between unrelated parts (no reconstruction, no bridge)
"""
from __future__ import annotations

from typing import Any

import cv2
import numpy as np
from scipy import ndimage as ndi

from common import FOUR, Module01, luminance

CLASSES = {1: "external_contour", 2: "internal_clothing_boundary", 3: "artificial_cut",
           4: "occluded_boundary", 5: "covering_edge", 6: "incidental_contact"}
COLORS = {1: (60, 60, 60), 2: (255, 160, 0), 3: (0, 200, 255), 4: (255, 0, 80), 5: (40, 200, 40), 6: (170, 0, 255)}


def classify(m01: Module01, cfg: dict[str, Any]) -> tuple[np.ndarray, dict[str, Any]]:
    owner = m01.owner
    src = m01.source
    lum = luminance(src[..., :3])
    rgb = src[..., :3].astype(int)
    skin = (rgb[..., 0] - rgb[..., 2] > 45) & (lum >= 110) & (m01.alpha >= 200)
    white = (rgb[..., 0] - rgb[..., 2] <= 20) & (lum >= 170) & (m01.alpha >= 200)
    incidental = {tuple(sorted(c["parts"])) for c in cfg["boundary_classification"]["incidental_contacts"]}
    joints = {tuple(sorted(j["parts"])) for j in m01.joints["joints"]}
    id2name = {p["id"]: n for n, p in m01.parts.items()}

    seam = np.zeros(owner.shape, np.uint8)
    for pts in m01.seam_cuts.values():
        cv2.polylines(seam, [np.array(pts, np.int32).reshape(-1, 1, 2)], False, 1, thickness=3)
    seam_zone = ndi.binary_dilation(seam.astype(bool), iterations=4)

    cls = np.zeros(owner.shape, np.uint8)
    report: dict[str, Any] = {}
    dmax = m01.px(cfg["boundary_classification"]["internal_clothing_max_dist_px"])
    for name, p in m01.parts.items():
        m = m01.masks[name]
        edge = m & ~ndi.binary_erosion(m, FOUR)
        counts = {v: 0 for v in CLASSES.values()}
        contacts: dict[str, dict[str, Any]] = {}
        # neighbours (4-connected)
        for dy, dx in ((0, 1), (1, 0), (0, -1), (-1, 0)):
            nb = np.roll(np.roll(owner, dy, 0), dx, 1)
            e2 = edge & (nb != p["id"])
            bgm = e2 & (nb == 0)
            cls[bgm & (cls == 0)] = 1
            for oid in np.unique(nb[e2]):
                if oid == 0 or oid == p["id"]:
                    continue
                other = id2name[int(oid)]
                pair = tuple(sorted((name, other)))
                sel = e2 & (nb == oid)
                c = 6 if pair in incidental else (4 if m01.z(other) > m01.z(name) else 5)
                cut = sel & seam_zone
                cls[cut & (cls == 0)] = 3
                cls[sel & ~cut & (cls == 0)] = c
                rec = contacts.setdefault(other, {"pixels": 0})
                rec["pixels"] += int(sel.sum())
                rec["type"] = ("incidental_contact" if pair in incidental else
                               "joint" if pair in joints else "pose_contact")
                rec["front_part"] = other if m01.z(other) > m01.z(name) else name
        # internal clothing boundary: own outline pixels with own skin AND own clothing on both sides
        if (skin & m).any() and (white & m).any():
            ds = ndi.distance_transform_edt(~(skin & m))
            dw = ndi.distance_transform_edt(~(white & m))
            inner = m & m01.lineart & (ds <= dmax) & (dw <= dmax) & (cls == 0)
            cls[inner] = 2
        for k, v in CLASSES.items():
            counts[v] = int(((cls == k) & m).sum())
        report[name] = {"edge_pixel_counts": counts, "contacts": contacts}
    return cls, report


def preview(m01: Module01, cls: np.ndarray) -> np.ndarray:
    img = np.full(m01.source.shape[:2] + (3,), 255, np.uint8)
    a = m01.alpha[..., None].astype(np.float32) / 255
    img = (img * (1 - a * 0.35) + m01.source[..., :3] * a * 0.35).astype(np.uint8)
    thick = ndi.grey_dilation(cls, size=(3, 3))
    for k, col in COLORS.items():
        img[thick == k] = col
    return img
