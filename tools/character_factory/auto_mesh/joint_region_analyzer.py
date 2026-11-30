"""Joint-aware regions in texture-local space, from the Module 04 ANATOMICAL landmarks (never the test pivots)."""
from __future__ import annotations

import numpy as np


def cross_width(domain: np.ndarray, c: np.ndarray, normal: np.ndarray, max_half: float = 260.0):
    """extent of the domain along the cross-section through c (direction normal) -> (lo, hi) offsets or None."""
    steps = np.arange(-max_half, max_half + 0.5, 0.5)
    pts = c[None, :] + steps[:, None] * normal[None, :]
    xi, yi = np.floor(pts[:, 0]).astype(int), np.floor(pts[:, 1]).astype(int)
    ok = (xi >= 0) & (yi >= 0) & (xi < domain.shape[1]) & (yi < domain.shape[0])
    inside = np.zeros(len(steps), bool)
    inside[ok] = domain[yi[ok], xi[ok]]
    if not inside.any():
        return None
    idx = np.nonzero(inside)[0]
    splits = np.nonzero(np.diff(idx) > 1)[0]
    starts = np.concatenate([[idx[0]], idx[splits + 1]])
    ends = np.concatenate([idx[splits], [idx[-1]]])
    # run containing (or nearest to) offset 0
    best = min(zip(starts, ends), key=lambda se: 0 if steps[se[0]] <= 0 <= steps[se[1]] else min(abs(steps[se[0]]), abs(steps[se[1]])))
    return float(steps[best[0]]), float(steps[best[1]])


def joint_regions(part_id: str, cfg: dict, lms: dict, offset: np.ndarray, domain: np.ndarray) -> list[dict]:
    out = []
    full_domain = domain
    seam = cfg.get("seam")
    for j in cfg["joints"]:
        c = np.array(lms[j["landmark"]]["source"], float) - offset
        a = np.array(lms[j["axis_from"]]["source"], float) - offset
        b = np.array(lms[j["axis_to"]]["source"], float) - offset
        d = (b - a) / max(np.linalg.norm(b - a), 1e-9)
        nrm = np.array([-d[1], d[0]])
        domain = full_domain
        if seam and j["id"] in ("hip_near", "hip_far"):
            # measure the hip width inside ITS shorts tube only: cut the domain at the inseam line
            s0 = np.array(lms[seam["from_landmark"]]["source"], float) - offset
            s1 = np.array(lms[seam["to_landmark"]]["source"], float) - offset
            yy, xx = np.mgrid[0:full_domain.shape[0], 0:full_domain.shape[1]]
            side = (s1[0] - s0[0]) * (yy + 0.5 - s0[1]) - (s1[1] - s0[1]) * (xx + 0.5 - s0[0])
            csign = np.sign((s1[0] - s0[0]) * (c[1] - s0[1]) - (s1[1] - s0[1]) * (c[0] - s0[0]))
            domain = full_domain & (np.sign(side) == csign)
        h, w = domain.shape
        inside_tex = 0 <= c[0] < w and 0 <= c[1] < h
        inside_dom = bool(inside_tex and domain[int(c[1]), int(c[0])])
        # width measured at the joint, or at the nearest in-texture point along the axis if the joint is outside
        probe = c.copy()
        if not inside_dom:
            for t in np.arange(0, 400, 1.0):
                for s in (1, -1):
                    q = c + s * t * d
                    if 0 <= q[0] < w and 0 <= q[1] < h and domain[int(q[1]), int(q[0])]:
                        probe = q
                        break
                else:
                    continue
                break
        cw = cross_width(domain, probe, nrm)
        width = (cw[1] - cw[0]) if cw else 0.0
        half = width / 2.0
        radius = j["radius_k"] * width
        out.append({
            "joint_id": j["id"], "part_id": part_id, "landmark_id": j["landmark"],
            "anatomical_source": (c + offset).tolist(), "centre_texture_local": c.tolist(),
            "related_bone_ids": j["bones"], "bone_direction": d.tolist(), "cross_section_direction": nrm.tolist(),
            "joint_width_px": round(width, 2), "deformation_radius_px": round(radius, 2),
            "row_offsets_px": [round(r * half, 2) for r in j["rows"]],      # rows in units of the joint half-width
            "inside_texture": bool(inside_tex), "inside_mesh_domain": inside_dom,
            "distance_to_texture_px": 0.0 if inside_dom else round(float(np.linalg.norm(probe - c)), 2),
            "width_probe_texture_local": probe.tolist(),
            "recommended_spacing_px": cfg["spacing_joint"],
            "width_measured_in": "own shorts tube (cut at inseam)" if (seam and j["id"] in ("hip_near", "hip_far")) else "part domain",
        })
    return out
