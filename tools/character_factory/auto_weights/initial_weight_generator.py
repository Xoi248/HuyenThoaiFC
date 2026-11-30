"""Module 06 - initial weights: tree composition of anatomical joint fields (smoothstep across each joint's cut line,
width from the measured joint width). For a bone with share s and child fields t_c: child gets s*t_c, the bone keeps
s*(1 - sum t_c) (t's scaled if they sum > 1). The same field functions are used by every mesh that shares a joint,
so overlapping meshes start with compatible deformation. Also produces the allowed-bone mask (field widened by
allowed_widen, max_influences) and the anchors (vertices with a single allowed bone = hard 100 %)."""
from __future__ import annotations

import numpy as np

from bone_candidate_resolver import part_tree


def compose(P: np.ndarray, root: str, children: dict, joints: dict, bones: list, widen: float = 1.0, gates: dict | None = None) -> np.ndarray:
    W = np.zeros((len(P), len(bones)))
    idx = {b: i for i, b in enumerate(bones)}

    def rec(b, share):
        cj = children.get(b, [])
        ts = []
        for jid in cj:
            t = joints[jid].t(P, widen)
            if gates and jid in gates:
                t = t * gates[jid]
            ts.append(t)
        tot = np.sum(ts, axis=0) if ts else np.zeros(len(P))
        scale = np.where(tot > 1.0, 1.0 / np.maximum(tot, 1e-12), 1.0)
        W[:, idx[b]] += share * (1.0 - tot * scale)
        for jid, t in zip(cj, ts):
            rec(joints[jid].child, share * t * scale)
    rec(root, np.ones(len(P)))
    return W


def apply_limits(W: np.ndarray, bones: list, limits: dict, joints: dict, children: dict) -> np.ndarray:
    """cap the share of a bone inside this part (e.g. upper_arm inside the torso); excess goes back to its parent bone"""
    W = W.copy()
    parent_of = {joints[j].child: joints[j].parent for js in children.values() for j in js}
    for b, cap in limits.items():
        if b not in bones or b not in parent_of or cap >= 1.0:
            continue
        i = bones.index(b)
        ex = np.clip(W[:, i] - cap, 0, None)
        W[:, i] -= ex
        W[:, bones.index(parent_of[b])] += ex
    return W


def local_masks(geom, pcfg: dict, bones: list, lms: dict, widths: dict) -> tuple[np.ndarray, np.ndarray]:
    """bones that may act on this mesh only near one joint (radius) and only up to a cap"""
    inside = np.ones((geom.n, len(bones)), bool)
    cap = np.ones((geom.n, len(bones)))
    for b, lb in pcfg.get("local_bones", {}).items():
        if b not in bones:
            continue
        j = bones.index(b)
        c = np.array(lms[lb["landmark"]]["character"], float)
        r = lb["radius_k"] * float(widths[tuple(lb["width_from"])])
        inside[:, j] = np.linalg.norm(geom.V - c, axis=1) <= r
        cap[:, j] = lb["cap"]
    return inside, cap


def generate(geom, pcfg: dict, joints: dict, bones: list, cfg: dict, gates: dict | None = None, lms: dict | None = None, widths: dict | None = None,
             forbid: np.ndarray | None = None) -> dict:
    root, children = part_tree(pcfg, joints)
    inside, cap = local_masks(geom, pcfg, bones, lms, widths) if pcfg.get("local_bones") else (np.ones((geom.n, len(bones)), bool), np.ones((geom.n, len(bones))))
    if forbid is not None:
        inside = inside & ~forbid
    W0 = compose(geom.V, root, children, joints, bones, 1.0, gates)
    W0 = apply_limits(W0, bones, {b: lb["cap"] for b, lb in pcfg.get("local_bones", {}).items()}, joints, children)
    parent_of = {joints[j].child: joints[j].parent for js in children.values() for j in js}
    for j, b in enumerate(bones):                       # outside the local radius: the share returns to the parent bone
        if b in parent_of and (~inside[:, j]).any():
            ex = np.where(inside[:, j], 0.0, W0[:, j])
            W0[:, j] -= ex
            W0[:, bones.index(parent_of[b])] += ex
    Ww = compose(geom.V, root, children, joints, bones, cfg["allowed_widen"], gates)
    score = (Ww + W0) * inside
    allowed = score > 1e-3
    k = cfg["max_influences"]
    for i in np.nonzero(allowed.sum(1) > k)[0]:
        keep = np.argsort(-score[i])[:k]
        allowed[i] = False
        allowed[i, keep] = True
    W0 = np.where(allowed, W0, 0.0)
    W0 = W0 / W0.sum(1, keepdims=True)
    anchors = allowed.sum(1) == 1
    return {"W0": W0, "allowed": allowed, "anchors": anchors, "root": root, "children": children, "cap": cap, "inside": inside}
