"""Module 06 - seam coordination samples: vertices of mesh A that lie inside a rest triangle of mesh B within the
shared joint zone of an anatomically connected pair (pelvis/leg, torso/pelvis, torso/neck, torso/arm). Their
deformed positions in both meshes are compared (seam mismatch) and penalised by the optimizer."""
from __future__ import annotations

import numpy as np


def bary(P, a, b, c):
    v0, v1, v2 = b - a, c - a, P - a
    d00, d01, d11 = (v0 * v0).sum(-1), (v0 * v1).sum(-1), (v1 * v1).sum(-1)
    d20, d21 = (v2 * v0).sum(-1), (v2 * v1).sum(-1)
    den = d00 * d11 - d01 * d01
    v = (d11 * d20 - d01 * d21) / den
    w = (d00 * d21 - d01 * d20) / den
    return np.stack([1 - v - w, v, w], -1)


def build_pairs(geoms: dict, joints: dict, cfg: dict) -> list:
    pairs = []
    for pc in cfg["pairs"]:
        a, b, jid = pc["a"], pc["b"], pc["joint"]
        J = joints[jid]
        r = pc["radius_k"] * (J.width if J.width else 100.0)
        for A, B in ((a, b), (b, a)):
            ga, gb = geoms[A], geoms[B]
            sel = np.linalg.norm(ga.V - J.J, axis=1) <= r
            if pc.get("parent_side_only"):
                sel &= ((ga.V - J.J) @ J.n - J.off) <= J.h
            near = np.nonzero(sel)[0]
            ia, tri, bc = [], [], []
            ta, tb_, tc = gb.V[gb.T[:, 0]], gb.V[gb.T[:, 1]], gb.V[gb.T[:, 2]]
            for i in near:
                l = bary(ga.V[i][None], ta, tb_, tc)
                ok = np.nonzero((l >= -1e-6).all(1))[0]
                if len(ok):
                    ia.append(i)
                    tri.append(gb.T[ok[0]])
                    bc.append(l[ok[0]])
            if ia:
                pairs.append({"name": f"{A}->{B}@{jid}", "a": A, "b": B, "joint": jid, "ia": np.array(ia), "tri": np.array(tri), "bary": np.array(bc)})
    return pairs


def build_rigid_pairs(geoms: dict, joints: dict, cfg: dict, cdef: dict, base, bones: dict) -> list:
    """mesh vertices under a rigid sprite (alpha > 0 at rest, within radius of the joint) -> must follow that bone"""
    from PIL import Image
    from scipy import ndimage
    parts = {p["id"]: p for p in cdef["parts"]}
    origin = np.array(cdef["character_origin"]["source"], float)
    out = []
    for pc in cfg["pairs"]:
        g = geoms[pc["mesh"]]
        if pc["bone"] not in bones[pc["mesh"]]:
            continue
        part = parts[pc["part"]]
        a = np.asarray(Image.open(base / part["texture_path"].split("assets/characters/base/", 1)[1]).convert("RGBA"))[..., 3]
        off = np.array(part["source_offset"], float)
        J = joints[pc["joint"]]
        r = pc["radius_k"] * (J.width or 100.0)
        T = g.V + origin - off                                   # character -> sprite texture px
        xi, yi = np.floor(T[:, 0]).astype(int), np.floor(T[:, 1]).astype(int)
        ok = (xi >= 0) & (yi >= 0) & (xi < a.shape[1]) & (yi < a.shape[0])
        cov = np.zeros(g.n, bool)
        cov[ok] = a[yi[ok], xi[ok]] > 0
        near = cov & (np.linalg.norm(g.V - J.J, axis=1) <= r)
        # Module 06.2: optional texture-space masks of the MESH's own texture (e.g. the reconstructed neck region)
        for key in ("exclude_mask", "include_mask"):
            if pc.get(key):
                mp = parts[pc["mesh"]]
                mk = np.asarray(Image.open(base / pc[key].split("assets/characters/base/", 1)[1]).convert("L")) > 0
                mk = ndimage.binary_dilation(mk, iterations=int(pc.get("mask_dilate_px", 1)))
                Tm = g.V + origin - np.array(mp["source_offset"], float)
                mx, my = np.floor(Tm[:, 0]).astype(int), np.floor(Tm[:, 1]).astype(int)
                okm = (mx >= 0) & (my >= 0) & (mx < mk.shape[1]) & (my < mk.shape[0])
                inm = np.zeros(g.n, bool)
                inm[okm] = mk[my[okm], mx[okm]]
                near = near & (~inm if key == "exclude_mask" else inm)
        sel = np.nonzero(near)[0]
        if len(sel):
            out.append({"name": f"{pc['mesh']}~{pc['part']}({pc['bone']})", "mesh": pc["mesh"], "ia": sel, "k": bones[pc["mesh"]].index(pc["bone"]), "bone": pc["bone"],
                        "w": float(pc.get("w", 1.0))})
    return out


def rigid_mismatch(rpairs: list, X: dict, Q: dict | None = None, mats=None, geoms=None) -> dict:
    out = {}
    for rp in rpairs:
        V = geoms[rp["mesh"]].V[rp["ia"]]
        M = mats[rp["bone"]]
        tgt = V @ M[:2, :2].T + M[:2, 2]
        d = np.linalg.norm(X[rp["mesh"]][rp["ia"]] - tgt, axis=1)
        out[rp["name"]] = {"samples": int(len(d)), "max_px": round(float(d.max()), 3), "mean_px": round(float(d.mean()), 3)}
    return out
