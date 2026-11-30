"""Module 06 - pelvis specifics: the two shorts legs are separated by the inseam (Module 05 seam polyline). The
hip_near field may only act on the near side and hip_far only on the far side; below the top of the inseam the gate
is sharp (margin_px), above it (central pelvis / waist, one piece of cloth) it widens so both legs share the
centre smoothly instead of tearing it."""
from __future__ import annotations

import numpy as np

from anatomical_region_analyzer import smoothstep


class InseamGate:
    def __init__(self, m: dict, cfg: dict, lms: dict):
        pos = np.array(m["polygon_position_character"], float)
        seam = np.array(m["seam_polyline"], float) + pos            # texture-local -> character
        self.seam = seam
        c = seam.mean(axis=0)
        u, s, vt = np.linalg.svd(seam - c)
        d = vt[0] if vt[0][1] > 0 else -vt[0]                       # pointing down
        self.c, self.d = c, d
        self.nrm = np.array([d[1], -d[0]])                           # lateral
        hn, hf = np.array(lms["hip_near"]["character"]), np.array(lms["hip_far"]["character"])
        if (hn - c) @ self.nrm > 0:
            self.nrm = -self.nrm                                     # +lateral = toward the FAR leg
        self.top = float(seam[:, 1].min())
        self.margin = float(cfg.get("inseam_side_margin_px", 4.0))
        self.margin_above = 0.25 * abs((hf - hn) @ self.nrm) / 2.0

    def gates(self, P: np.ndarray):
        lat = (P - self.c) @ self.nrm
        above = smoothstep(self.top + 10.0, self.top - 30.0, P[:, 1])   # 0 below the seam top, 1 well above it
        m = self.margin + (self.margin_above - self.margin) * above
        near = 1.0 - smoothstep(-m, m, lat)
        return near, 1.0 - near, lat

    def describe(self) -> dict:
        return {"seam_points_character": self.seam.round(2).tolist(), "lateral_axis_toward_far": self.nrm.round(5).tolist(),
                "seam_top_y": round(self.top, 2), "margin_below_top_px": self.margin, "margin_above_top_px": round(self.margin_above, 2)}


def region_forbid(geom, bones: list, rules: dict) -> "np.ndarray":
    """(n,k) True where a bone is forbidden for a vertex by its Module 05 region label"""
    f = np.zeros((geom.n, len(bones)), bool)
    for i, labels in enumerate(geom.regions):
        for lab, bad in rules.items():
            if lab in labels:
                for b in bad:
                    if b in bones:
                        f[i, bones.index(b)] = True
    return f
