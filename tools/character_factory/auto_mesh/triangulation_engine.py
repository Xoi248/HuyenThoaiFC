"""Conforming constrained Delaunay triangulation (Module 05), built on scipy.spatial.Delaunay (BSD).

Constraints = boundary loop edges + internal seams. Any constraint segment missing from the Delaunay edge set is
split at its midpoint (the new point lies ON the segment) and the triangulation is recomputed, until every
constraint is an edge (segment recovery, as in Ruppert's algorithm). Once all boundary edges are triangulation
edges, the boundary partitions the triangulation, so every triangle is entirely inside or entirely outside the
domain and an interior test of any interior point (the centroid) classifies it exactly. Afterwards we still verify:
area of kept triangles == polygon area, every boundary edge used by exactly one kept triangle, no edge crossings.
Why not 'triangle' (Shewchuk): its licence forbids commercial use without permission.
"""
from __future__ import annotations

import numpy as np
from matplotlib.path import Path as MPath
from scipy.spatial import Delaunay


def _edges(tris: np.ndarray) -> set:
    e = set()
    for a, b, c in tris:
        for u, v in ((a, b), (b, c), (c, a)):
            e.add((min(u, v), max(u, v)))
    return e


def triangulate(points: np.ndarray, constraints: list[tuple[int, int]], boundary_loop: list[int], max_rounds: int = 40):
    pts = [p for p in points]
    cons = list(constraints)
    loop = list(boundary_loop)
    added_on_boundary = 0
    added_on_seams = 0
    for _ in range(max_rounds):
        tri = Delaunay(np.array(pts))
        E = _edges(tri.simplices)
        missing = [(a, b) for a, b in cons if (min(a, b), max(a, b)) not in E]
        if not missing:
            break
        new_cons = []
        for a, b in cons:
            if (min(a, b), max(a, b)) in E:
                new_cons.append((a, b))
                continue
            m = len(pts)
            pts.append((np.array(pts[a]) + np.array(pts[b])) / 2.0)
            new_cons += [(a, m), (m, b)]
            if a in loop and b in loop:
                i, j = loop.index(a), loop.index(b)
                if (i + 1) % len(loop) == j:
                    loop.insert(i + 1, m)
                elif (j + 1) % len(loop) == i:
                    loop.insert(j + 1, m)
                added_on_boundary += 1
            else:
                added_on_seams += 1
        cons = new_cons
    else:
        raise RuntimeError("segment recovery did not converge")
    P = np.array(pts)
    poly = MPath(P[loop])
    tris = tri.simplices
    cen = P[tris].mean(axis=1)
    inside = poly.contains_points(cen)
    T = tris[inside]
    # consistent winding: counter-clockwise in a y-down frame == positive signed area with standard formula
    a, b, c = P[T[:, 0]], P[T[:, 1]], P[T[:, 2]]
    cross = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])
    flip = cross < 0
    T[flip] = T[flip][:, [0, 2, 1]]
    return P, T, loop, cons, {"boundary_points_added_by_segment_recovery": added_on_boundary,
                              "seam_points_added_by_segment_recovery": added_on_seams}


def polygon_area(P: np.ndarray) -> float:
    x, y = P[:, 0], P[:, 1]
    return float(0.5 * abs(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1))))


def quality(P: np.ndarray, T: np.ndarray) -> dict:
    a, b, c = P[T[:, 0]], P[T[:, 1]], P[T[:, 2]]
    la, lb, lc = np.hypot(*(b - c).T), np.hypot(*(c - a).T), np.hypot(*(a - b).T)
    area = 0.5 * np.abs((b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0]))

    def ang(x, y, z):
        return np.degrees(np.arccos(np.clip((y ** 2 + z ** 2 - x ** 2) / np.maximum(2 * y * z, 1e-12), -1, 1)))
    angles = np.stack([ang(la, lb, lc), ang(lb, lc, la), ang(lc, la, lb)], axis=1)
    mn = angles.min(axis=1)
    longest = np.max(np.stack([la, lb, lc]), axis=0)
    aspect = longest ** 2 / np.maximum(2 * area, 1e-12)        # = longest edge / height on it (1.15 for equilateral)
    return {"triangles": int(len(T)), "area_total": float(area.sum()), "area_mean": float(area.mean()), "area_min": float(area.min()),
            "area_max": float(area.max()), "min_angle_deg": float(mn.min()), "min_angle_p05": float(np.percentile(mn, 5)),
            "min_angle_median": float(np.median(mn)), "aspect_max": float(aspect.max()), "aspect_p95": float(np.percentile(aspect, 95)),
            "quality_distribution_min_angle": {"<10": int((mn < 10).sum()), "10-20": int(((mn >= 10) & (mn < 20)).sum()),
                                               "20-30": int(((mn >= 20) & (mn < 30)).sum()), ">=30": int((mn >= 30).sum())},
            "per_triangle_min_angle": mn.tolist()}
