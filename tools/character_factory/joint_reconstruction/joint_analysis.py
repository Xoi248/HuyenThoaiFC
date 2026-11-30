"""Module 02.1 — joint-aware analysis: limb axis, limb width at the joint, anatomical pivot prior.

Pivots here are TEST pivots for probing/optimisation only — not Skeleton2D pivots.
"""
from __future__ import annotations

from typing import Any

import numpy as np

from common import Module01, joint, unit


def part_axis(m01: Module01, part: str, near_xy=None, radius: float | None = None) -> np.ndarray:
    """Principal axis of a part (optionally only pixels within `radius` of `near_xy`), pointing down (+y)."""
    m = m01.masks[part] & (m01.alpha >= 200)
    ys, xs = np.nonzero(m)
    if near_xy is not None and radius is not None:
        sel = (xs - near_xy[0]) ** 2 + (ys - near_xy[1]) ** 2 <= radius ** 2
        xs, ys = xs[sel], ys[sel]
    pts = np.stack([xs, ys], 1).astype(np.float64)
    _, _, vt = np.linalg.svd(pts - pts.mean(0), full_matrices=False)
    a = vt[0]
    return unit(a if a[1] >= 0 else -a)


def analyse(m01: Module01, jcfg: dict[str, Any]) -> dict[str, Any]:
    """jcfg: one entry of config['joints_v2']. Returns geometry incl. prior pivot (source px)."""
    j = joint(m01, jcfg["joint"])
    c = np.array(j["boundary_centroid"], float)
    if "seam_cut" in jcfg:
        pts = np.array(m01.seam_cuts[jcfg["seam_cut"]], float)
        c = pts.mean(0)
    W = m01.px(jcfg["limb_width_px"])
    limb = jcfg["limb_part"]
    axis = part_axis(m01, limb, c, 2.0 * W)                              # down along the limb
    into = np.array(jcfg.get("into_occluder_sign", [0, -1]), float)     # rough direction child->parent
    a_in = axis if axis @ into > 0 else -axis                           # axis pointing into the occluder
    n = np.array([-a_in[1], a_in[0]])
    prior = c + jcfg["prior_along"] * W * a_in + jcfg.get("prior_lateral", 0.0) * W * n
    if "prior_override_norm" in jcfg:
        prior = m01.npx(jcfg["prior_override_norm"])
    return {"joint": jcfg["joint"], "boundary_centroid": c.round(1).tolist(), "limb_width_px": round(W, 1),
            "axis_into_occluder": a_in.round(4).tolist(), "lateral": n.round(4).tolist(),
            "prior_pivot": prior.round(1).tolist()}
