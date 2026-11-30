"""Contour extraction + adaptive simplification with a coverage guarantee (Module 05).

The boundary is always a SUBSET of the dense pixel contour of the padded domain (so it lies >= ~pad px outside
the alpha region). Adaptive RDP: tolerance is eps_joint inside joint regions, eps_body elsewhere. Then:
  1. coverage refinement: every alpha>0 pixel centre must be inside the polygon by >= margin px; for each
     violating pixel the nearest dense-contour point is re-inserted (repeat until none);
  2. densification: no boundary edge longer than edge_joint/edge_body (needed for conforming triangulation).
"""
from __future__ import annotations

import cv2
import numpy as np
from scipy import ndimage


def dense_contour(domain: np.ndarray) -> np.ndarray:
    cs, _ = cv2.findContours(domain.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    c = max(cs, key=cv2.contourArea)[:, 0, :].astype(float)
    h, w = domain.shape
    pts = c + 0.5
    pts[c[:, 0] == 0, 0] = 0.0
    pts[c[:, 0] == w - 1, 0] = float(w)
    pts[c[:, 1] == 0, 1] = 0.0
    pts[c[:, 1] == h - 1, 1] = float(h)
    # cv2 external contours run clockwise in image coordinates (y down) -> keep, record orientation later
    return pts


def _rdp(pts: np.ndarray, i0: int, i1: int, eps_of, keep: set) -> None:
    if i1 <= i0 + 1:
        return
    a, b = pts[i0], pts[i1]
    seg = pts[i0 + 1:i1]
    ab = b - a
    L = np.hypot(*ab)
    if L < 1e-9:
        d = np.hypot(*(seg - a).T)
    else:
        d = np.abs(ab[0] * (seg[:, 1] - a[1]) - ab[1] * (seg[:, 0] - a[0])) / L
    k = int(np.argmax(d))
    idx = i0 + 1 + k
    if d[k] > eps_of(pts[idx]):
        keep.add(idx)
        _rdp(pts, i0, idx, eps_of, keep)
        _rdp(pts, idx, i1, eps_of, keep)


def simplify(dense: np.ndarray, eps_of, forced: list[int]) -> list[int]:
    n = len(dense)
    anchors = sorted(set([0, n // 3, 2 * n // 3] + forced))
    keep = set(anchors)
    for s, e in zip(anchors, anchors[1:] + [anchors[0] + n]):
        if e <= n:
            _rdp(dense, s, e if e < n else n - 1, eps_of, keep)
        else:
            ext = np.vstack([dense, dense])
            tmp = set()
            _rdp(ext, s, e, eps_of, tmp)
            keep |= {t % n for t in tmp}
    return sorted(keep)


def coverage_violations(poly: np.ndarray, visible: np.ndarray, margin: float) -> np.ndarray:
    """alpha>0 pixel centres that are outside the polygon or closer than margin to its boundary -> N x 2."""
    near_edge = visible & ~ndimage.binary_erosion(visible, iterations=3)
    ys, xs = np.nonzero(near_edge)
    cnt = poly.astype(np.float32).reshape(-1, 1, 2)
    h, w = visible.shape
    bad = []
    for x, y in zip(xs, ys):
        cx, cy = float(x) + 0.5, float(y) + 0.5
        # pixels on the texture border cannot be further than 0.5 px from the (border-clamped) outline
        need = min(margin, min(cx, w - cx, cy, h - cy) - 1e-3)
        if cv2.pointPolygonTest(cnt, (cx, cy), True) < need:
            bad.append((cx, cy))
    return np.array(bad, float).reshape(-1, 2)


def refine_coverage(dense: np.ndarray, keep: list[int], visible: np.ndarray, margin: float, max_iter: int = 60):
    keep = sorted(set(keep))
    added = 0
    for _ in range(max_iter):
        bad = coverage_violations(dense[keep], visible, margin)
        if len(bad) == 0:
            return keep, added, 0
        new = set()
        for p in bad:
            new.add(int(np.argmin(np.hypot(*(dense - p).T))))
        before = len(keep)
        keep = sorted(set(keep) | new)
        added += len(keep) - before
        if len(keep) == before:
            # nearest points already present: add neighbours of the nearest kept edge
            for p in bad[:20]:
                j = int(np.argmin(np.hypot(*(dense - p).T)))
                keep = sorted(set(keep) | {(j - 1) % len(dense), (j + 1) % len(dense)})
    bad = coverage_violations(dense[keep], visible, margin)
    return keep, added, int(len(bad))


def densify(dense: np.ndarray, keep: list[int], edge_of) -> list[int]:
    n = len(dense)
    out = []
    for i, k in enumerate(keep):
        out.append(k)
        nxt = keep[(i + 1) % len(keep)]
        span = (nxt - k) % n
        if span <= 1:
            continue
        a, b = dense[k], dense[nxt]
        L = float(np.hypot(*(b - a)))
        lim = edge_of((a + b) / 2.0)
        m = int(np.ceil(L / lim)) - 1
        for j in range(1, m + 1):
            out.append((k + round(j * span / (m + 1))) % n)
    # keep contour order, unique
    seen, res = set(), []
    for k in out:
        if k not in seen:
            seen.add(k)
            res.append(k)
    start = res.index(min(res))
    res = res[start:] + res[:start]
    return sorted(res)


def decimate_clusters(dense: np.ndarray, keep: list[int], visible: np.ndarray, margin: float, min_len_of, protected: set) -> tuple[list[int], int]:
    """Remove boundary vertices that sit closer than min_len to a neighbour, ONLY if coverage stays valid."""
    keep = list(keep)
    removed = 0
    changed = True
    while changed:
        changed = False
        i = 0
        while i < len(keep) and len(keep) > 8:
            k = keep[i]
            prv, nxt = keep[i - 1], keep[(i + 1) % len(keep)]
            a, b, c = dense[prv], dense[k], dense[nxt]
            if k not in protected and min(np.hypot(*(b - a)), np.hypot(*(c - b))) < min_len_of(b):
                trial = keep[:i] + keep[i + 1:]
                if len(coverage_violations(dense[trial], visible, margin)) == 0:
                    keep = trial
                    removed += 1
                    changed = True
                    continue
            i += 1
    return keep, removed
