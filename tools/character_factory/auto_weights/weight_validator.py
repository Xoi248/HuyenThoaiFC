"""Module 06 - weight validity (W04-W10) and CPU deformation metrics (inversion, degeneracy, area / edge
distortion, joint width change, seam mismatch, leakage). Geometry only; visible seam gaps are measured on Godot
renders (tests/auto_weights)."""
from __future__ import annotations

import numpy as np

from kinematics import skin


def validity(pid: str, W: np.ndarray, bones: list, allowed_bones_all: list, anchors: np.ndarray, W_anchor_ref: np.ndarray, kmax: int) -> dict:
    s = W.sum(1)
    nz = (W > 0).sum(1)
    side = "_near" if pid.endswith("_near") else ("_far" if pid.endswith("_far") else None)
    other = None if side is None else ("_far" if side == "_near" else "_near")
    cross = [b for j, b in enumerate(bones) if other and b.endswith(other) and W[:, j].max() > 0]
    anchor_dev = float(np.abs(W[anchors] - W_anchor_ref[anchors]).max()) if anchors.any() else 0.0
    return {"vertex_count": int(len(W)), "finite": bool(np.isfinite(W).all()), "non_negative": bool((W >= 0).all()), "le_one": bool((W <= 1 + 1e-6).all()),
            "sum_max_abs_err": float(np.abs(s - 1).max()), "normalized": bool(np.abs(s - 1).max() < 1e-5),
            "every_vertex_has_bone": bool((nz >= 1).all()), "max_influences": int(nz.max()), "mean_influences": float(nz.mean()),
            "influence_histogram": {str(k): int((nz == k).sum()) for k in range(1, kmax + 1)},
            "bones_used": [b for j, b in enumerate(bones) if W[:, j].max() > 0], "bones_not_in_candidates": [b for b in bones if b not in allowed_bones_all],
            "cross_side_bones_used": cross, "anchor_count": int(anchors.sum()), "anchor_max_deviation": anchor_dev}


def tri_metrics(geom, X: np.ndarray) -> dict:
    a, b, c = X[geom.T[:, 0]], X[geom.T[:, 1]], X[geom.T[:, 2]]
    A = 0.5 * ((b - a)[:, 0] * (c - a)[:, 1] - (b - a)[:, 1] * (c - a)[:, 0])
    r = A / geom.A0
    L = np.linalg.norm(X[geom.E[:, 0]] - X[geom.E[:, 1]], axis=1) / geom.L0
    return {"area_ratio": r, "edge_ratio": L}


def summarize(r: np.ndarray, L: np.ndarray, thr: dict) -> dict:
    return {"inverted": int((r <= 0).sum()), "degenerate": int(((r > 0) & (r < thr["degenerate_area_ratio"])).sum()),
            "min_area_ratio": round(float(r.min()), 4), "area_p01": round(float(np.percentile(r, 1)), 4), "area_p50": round(float(np.median(r)), 4),
            "area_p99": round(float(np.percentile(r, 99)), 4), "max_area_ratio": round(float(r.max()), 4),
            "area_compressed_lt_0_5": int((r < 0.5).sum()), "area_stretched_gt_1_5": int((r > 1.5).sum()),
            "edge_stretch_max": round(float(L.max()), 4), "edge_stretch_p95": round(float(np.percentile(L, 95)), 4),
            "edge_compress_min": round(float(L.min()), 4)}


def joint_width_change(geom, X: np.ndarray) -> dict:
    out = {}
    for row, ids in geom.rows().items():
        if len(ids) < 2:
            continue
        P0, P1 = geom.V[ids], X[ids]
        d0 = np.max(np.linalg.norm(P0[:, None] - P0[None], axis=2))
        d1 = np.max(np.linalg.norm(P1[:, None] - P1[None], axis=2))
        out[row] = round(float(d1 / d0), 4)
    return out


def deform_all(geoms: dict, bones: dict, Ws: dict, mats: dict) -> dict:
    return {pid: skin(g.V, bones[pid], Ws[pid], mats) for pid, g in geoms.items()}


def seam_mismatch(pairs: list, X: dict) -> dict:
    out = {}
    for pr in pairs:
        ya = X[pr["a"]][pr["ia"]]
        tb = X[pr["b"]][pr["tri"]]                          # (m,3,2)
        yb = np.einsum("mk,mkd->md", pr["bary"], tb)
        d = np.linalg.norm(ya - yb, axis=1)
        out[pr["name"]] = {"samples": int(len(d)), "max_px": round(float(d.max()), 3) if len(d) else 0.0, "mean_px": round(float(d.mean()), 3) if len(d) else 0.0}
    return out


def pose_report(geoms, bones, Ws, mats, thr, pairs, with_widths=False) -> dict:
    X = deform_all(geoms, bones, Ws, mats)
    per = {}
    for pid, g in geoms.items():
        tm = tri_metrics(g, X[pid])
        per[pid] = summarize(tm["area_ratio"], tm["edge_ratio"], thr)
        per[pid]["inverted_triangle_ids"] = np.nonzero(tm["area_ratio"] <= 0)[0].tolist()
        if with_widths:
            jw = joint_width_change(g, X[pid])
            per[pid]["joint_width_ratio_min"] = min(jw.values()) if jw else None
            per[pid]["joint_width_ratio_max"] = max(jw.values()) if jw else None
            per[pid]["joint_width_ratio"] = jw
    tot = {"inverted": sum(v["inverted"] for v in per.values()), "degenerate": sum(v["degenerate"] for v in per.values()),
           "min_area_ratio": min(v["min_area_ratio"] for v in per.values()), "edge_stretch_max": max(v["edge_stretch_max"] for v in per.values()),
           "edge_compress_min": min(v["edge_compress_min"] for v in per.values())}
    return {"total": tot, "meshes": per, "seam": seam_mismatch(pairs, X), "X": X}
