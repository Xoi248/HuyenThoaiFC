"""Internal vertices (Module 05): joint-centred cross-section rows + density-adaptive hex fill.

Rows run ACROSS the bone axis at several offsets around each joint (e.g. elbow: -0.9, -0.45, 0, +0.45, +0.9 of the
half-width), so a bend is spread over several vertex rows instead of collapsing onto one point. The rest of the
domain is filled with a hex lattice whose spacing is spacing_joint inside joint radii and spacing_body elsewhere.
Every point keeps >= ~0.45 x local spacing from the boundary polygon and from other points (no slivers)."""
from __future__ import annotations

import cv2
import numpy as np

from joint_region_analyzer import cross_width


def _dist_to_poly(cnt: np.ndarray, p) -> float:
    return cv2.pointPolygonTest(cnt, (float(p[0]), float(p[1])), True)


def generate(boundary: np.ndarray, domain: np.ndarray, regions: list[dict], cfg: dict, seam: np.ndarray | None):
    cnt = boundary.astype(np.float32).reshape(-1, 1, 2)
    sj, sb = float(cfg["spacing_joint"]), float(cfg["spacing_body"])
    pts: list[np.ndarray] = []
    kinds: list[str] = []
    tags: list[str] = []

    def local_spacing(p) -> float:
        for r in regions:
            if np.linalg.norm(p - np.array(r["centre_texture_local"])) <= max(r["deformation_radius_px"], sj) * 1.15:
                return sj
        return sb

    def ok(p, s, min_boundary: float) -> bool:
        if _dist_to_poly(cnt, p) < min_boundary:
            return False
        if pts:
            d = np.min(np.hypot(*(np.array(pts) - p).T))
            if d < 0.72 * s:
                return False
        if seam is not None and len(seam) > 1:
            for a, b in zip(seam[:-1], seam[1:]):
                ab = b - a
                t = np.clip(np.dot(p - a, ab) / max(np.dot(ab, ab), 1e-9), 0, 1)
                if np.linalg.norm(a + t * ab - p) < 0.5 * s:
                    return False
        return True

    # 1. joint rows (perpendicular to the bone axis)
    for r in regions:
        c = np.array(r["centre_texture_local"])
        d = np.array(r["bone_direction"])
        n = np.array(r["cross_section_direction"])
        for k, o in enumerate(r["row_offsets_px"]):
            rc = c + o * d
            h, w = domain.shape
            if not (0 <= rc[0] < w and 0 <= rc[1] < h and domain[int(rc[1]), int(rc[0])]):
                continue
            cw = cross_width(domain, rc, n)
            if cw is None:
                continue
            lo, hi = cw[0] + 0.55 * sj, cw[1] - 0.55 * sj
            if hi < lo:
                cand = [rc + n * (cw[0] + cw[1]) / 2.0]
            else:
                m = max(1, int(round((hi - lo) / sj)) + 1)
                cand = [rc + n * (lo + (hi - lo) * i / max(m - 1, 1)) for i in range(m)] if m > 1 else [rc + n * (lo + hi) / 2.0]
            for p in cand:
                if ok(p, sj * 0.85, 0.45 * sj):
                    pts.append(p)
                    kinds.append("joint_row")
                    tags.append(f"{r['joint_id']}:row{k}")
    # 2. adaptive hex fill (joint-zone lattice first, then body lattice)
    h, w = domain.shape
    for s, zone in ((sj, "joint"), (sb, "body")):
        dy = s * np.sqrt(3) / 2.0
        y = s * 0.5
        row = 0
        while y < h:
            x = s * 0.5 + (s / 2.0 if row % 2 else 0.0)
            while x < w:
                p = np.array([x, y])
                if domain[int(y), int(x)]:
                    ls = local_spacing(p)
                    if (zone == "joint" and ls == sj) or (zone == "body" and ls == sb):
                        if ok(p, ls, 0.45 * ls):
                            pts.append(p)
                            kinds.append(f"fill_{zone}")
                            tags.append("")
                x += s
            y += dy
            row += 1
    return np.array(pts, float).reshape(-1, 2), kinds, tags
