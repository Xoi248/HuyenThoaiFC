"""Module 06 - anatomical geometry used by the weight fields: joint cut lines from the real landmarks and bone
segments, joint widths measured by Module 05/05.1 (joint rows), mesh graph (edges / triangles / rest frames)."""
from __future__ import annotations

import numpy as np


def smoothstep(e0, e1, x):
    e0, e1 = np.asarray(e0, float), np.asarray(e1, float)
    den = e1 - e0
    den = np.where(np.abs(den) < 1e-9, np.where(den < 0, -1e-9, 1e-9), den)
    t = np.clip((np.asarray(x, float) - e0) / den, 0.0, 1.0)
    return t * t * (3 - 2 * t)


class JointField:
    """t(p) in [0,1] = share that passes from the parent bone to the child bone at this joint."""

    def __init__(self, jid: str, cfg: dict, sk, lms: dict, widths: dict):
        self.id, self.cfg = jid, cfg
        self.parent, self.child = cfg["parent"], cfg["child"]
        b = {x["id"]: x for x in sk.sdef["bones"]}
        cs, ce = np.array(b[self.child]["character_start"]), np.array(b[self.child]["character_end"])
        ps, pe = np.array(b[self.parent]["character_start"]), np.array(b[self.parent]["character_end"])
        self.dc = (ce - cs) / np.linalg.norm(ce - cs)
        self.dp = (pe - ps) / np.linalg.norm(pe - ps)
        self.child_start, self.child_len = cs, float(np.linalg.norm(ce - cs))
        self.J = np.array(lms[cfg["landmark"]]["character"], float)
        self.cut = cfg["cut"]
        if self.cut == "bisector":
            n = self.dp + self.dc
            self.n = n / np.linalg.norm(n)
        else:
            self.n = self.dc
        wf = cfg.get("width_from")
        self.width = float(widths[tuple(wf)]) if wf else None
        self.h = cfg.get("half_width_k", 0.0) * (self.width or 0.0)
        self.off = cfg.get("offset_k", 0.0) * (self.width or 0.0)
        self.inner = None
        if "inner_half_width_k" in cfg:                       # Module 06.1: asymmetric inner / outer falloff
            sign = int(sk.limits[self.child]["anatomical_motion_sign"])
            self.inner = sign * np.array([-self.dc[1], self.dc[0]])        # side the child swings to in flexion
            self.h_in = cfg["inner_half_width_k"] * (self.width or 0.0)
            self.h_out = cfg.get("outer_half_width_k", cfg["half_width_k"]) * (self.width or 0.0)
            self.lat_soft = cfg.get("lateral_soft_k", 0.15) * (self.width or 0.0)
        self.crotch = None
        if "crotch_falloff" in cfg:
            cr = np.array(lms["crotch"]["character"], float)
            nrm = np.array([-self.dc[1], self.dc[0]])
            self.cf = cfg["crotch_falloff"]
            self.crotch = (nrm, -np.sign((cr - self.J) @ nrm), abs((cr - self.J) @ nrm))

    def t(self, P: np.ndarray, widen: float = 1.0) -> np.ndarray:
        if self.cut == "axis_fraction":
            s = (P - self.child_start) @ self.dc / self.child_len
            a, b = self.cfg["axis_from"], self.cfg["axis_to"]
            m = 0.5 * (a + b)
            return smoothstep(m - (m - a) * widen, m + (b - m) * widen, s)
        s = (P - self.J) @ self.n - self.off
        h = self.h * widen
        if self.inner is not None:
            lat = (P - self.J) @ self.inner
            u = smoothstep(-self.lat_soft, self.lat_soft, lat)
            h = (self.h_out + (self.h_in - self.h_out) * u) * widen
        t = smoothstep(-h, h, s)
        if self.crotch is not None:
            nrm, side, lc = self.crotch
            lat = -side * ((P - self.J) @ nrm)
            g = smoothstep(self.cf["gate_from_k"] * self.h, self.cf["gate_to_k"] * self.h, s)
            f = 1 - smoothstep(0.0, self.cf["lateral_k"] * lc * widen, lat)
            t = t * (g + (1 - g) * f)
        return t

    def describe(self) -> dict:
        return {"parent": self.parent, "child": self.child, "landmark": self.cfg["landmark"], "cut": self.cut,
                "centre_character": self.J.round(3).tolist(), "normal": self.n.round(5).tolist(),
                "joint_width_px": self.width, "half_width_px": round(self.h, 3), "offset_px": round(self.off, 3),
                "crotch_falloff": self.cfg.get("crotch_falloff"),
                "asymmetric": None if self.inner is None else {"inner_normal": self.inner.round(5).tolist(), "inner_half_width_px": round(self.h_in, 3),
                                                                "outer_half_width_px": round(self.h_out, 3), "lateral_soft_px": round(self.lat_soft, 3)}}


def joint_widths(mdef: dict) -> dict:
    out = {}
    for pid, m in mdef["meshes"].items():
        for r in m["joint_regions"]:
            out[(pid, r["joint_id"])] = r["joint_width_px"]
    return out


class MeshGeom:
    def __init__(self, pid: str, m: dict):
        self.pid = pid
        self.V = np.array(m["vertices_character_local"], float)
        self.T = np.array(m["triangle_indices"], int).reshape(-1, 3)
        self.n = len(self.V)
        e = np.concatenate([self.T[:, [0, 1]], self.T[:, [1, 2]], self.T[:, [2, 0]]])
        e.sort(axis=1)
        self.E = np.unique(e, axis=0)
        a, b, c = self.V[self.T[:, 0]], self.V[self.T[:, 1]], self.V[self.T[:, 2]]
        D0 = np.stack([b - a, c - a], axis=2)            # (T,2,2) columns = edges
        self.A0 = 0.5 * np.linalg.det(D0)
        assert (self.A0 > 0).all(), pid + " rest triangles must be positive (y-down CCW convention)"
        self.Dinv0 = np.linalg.inv(D0)
        self.L0 = np.linalg.norm(self.V[self.E[:, 0]] - self.V[self.E[:, 1]], axis=1)
        self.tags = [t if isinstance(t, str) else "|".join(t) for t in m["vertex_tags"]]
        self.regions = m["region_labels"]
        self.kinds = m["vertex_kinds"]
        self.nbr = [[] for _ in range(self.n)]
        for i, j in self.E:
            self.nbr[i].append(j)
            self.nbr[j].append(i)

    def rows(self) -> dict:
        """joint row id -> vertex ids (Module 05 joint cross-section rows)"""
        out: dict = {}
        for i, t in enumerate(self.tags):
            for tg in t.split("|"):
                if ":row" in tg:
                    out.setdefault(tg, []).append(i)
        return out
