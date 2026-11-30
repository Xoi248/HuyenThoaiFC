"""TEMPORARY smoke-test weights (Module 05). NOT production weights (Module 06 does Auto Weight Painting).

Test A: every vertex of a part -> its rigid bone, weight 1 (binding check vs the rigid Sprite2D).
Test B: two-bone blend across ONE joint along the limb axis: w_child = smoothstep(-r, +r, s), s = signed distance
along the parent->child axis from the anatomical joint, r = 0.5 x joint width. Every vertex sums to 1.
Also: an analytic (weight-free) bend - each vertex rotated about the joint by theta * smoothstep(...) - to separate
topology problems from weight/binding problems."""
from __future__ import annotations

import numpy as np

TWO_BONE = {
    "arm_near": ("elbow_near", "upper_arm_near", "forearm_near", "shoulder_near", "wrist_near"),
    "arm_far": ("elbow_far", "upper_arm_far", "forearm_far", "shoulder_far", "wrist_far"),
    "leg_near": ("knee_near", "thigh_near", "shin_near", "hip_near", "ankle_near"),
    "leg_far": ("knee_far", "thigh_far", "shin_far", "hip_far", "ankle_far"),
    "torso": ("abdomen", "spine", "chest", "spine_base", "neck_base"),
}


def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)


def two_bone(mesh: dict, lms: dict) -> dict:
    pid = mesh["part_id"]
    jl, parent, child, af, at = TWO_BONE[pid]
    Vc = np.array(mesh["vertices_character_local"], float)
    j = np.array(lms[jl]["character"], float)
    d = np.array(lms[at]["character"], float) - np.array(lms[af]["character"], float)
    d /= np.linalg.norm(d)
    reg = [r for r in mesh["joint_regions"] if r["landmark_id"] == jl]
    width = reg[0]["joint_width_px"] if reg else 60.0
    r = 0.5 * width
    s = (Vc - j) @ d
    wc = smoothstep(-r, r, s)
    return {"joint": jl, "bones": {parent: (1 - wc).tolist(), child: wc.tolist()}, "blend_half_width_px": r}


def analytic_bend(mesh: dict, lms: dict, angle_deg: float) -> dict:
    """weight-free bend; returns inverted triangle count and min angle."""
    pid = mesh["part_id"]
    jl, _, _, af, at = TWO_BONE[pid]
    Vc = np.array(mesh["vertices_character_local"], float)
    T = np.array(mesh["triangle_indices"], int).reshape(-1, 3)
    j = np.array(lms[jl]["character"], float)
    d = np.array(lms[at]["character"], float) - np.array(lms[af]["character"], float)
    d /= np.linalg.norm(d)
    reg = [r for r in mesh["joint_regions"] if r["landmark_id"] == jl]
    r = 0.5 * (reg[0]["joint_width_px"] if reg else 60.0)
    f = smoothstep(-r, r, (Vc - j) @ d)
    th = np.radians(angle_deg) * f
    c, s_ = np.cos(th), np.sin(th)
    rel = Vc - j
    out = np.stack([c * rel[:, 0] - s_ * rel[:, 1], s_ * rel[:, 0] + c * rel[:, 1]], axis=1) + j
    return _tri_stats(out, T, Vc)


def _tri_stats(P, T, P0) -> dict:
    def signed(Q):
        a, b, c = Q[T[:, 0]], Q[T[:, 1]], Q[T[:, 2]]
        return (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])
    s0, s1 = signed(P0), signed(P)
    inverted = int((np.sign(s0) != np.sign(s1)).sum())
    a, b, c = P[T[:, 0]], P[T[:, 1]], P[T[:, 2]]
    la, lb, lc = np.hypot(*(b - c).T), np.hypot(*(c - a).T), np.hypot(*(a - b).T)

    def ang(x, y, z):
        return np.degrees(np.arccos(np.clip((y ** 2 + z ** 2 - x ** 2) / np.maximum(2 * y * z, 1e-12), -1, 1)))
    mn = np.minimum(np.minimum(ang(la, lb, lc), ang(lb, lc, la)), ang(lc, la, lb))
    return {"inverted_triangles": inverted, "min_angle_deg": float(mn.min()), "area_ratio_min": float((np.abs(s1) / np.maximum(np.abs(s0), 1e-9)).min())}


def lbs(mesh: dict, weights: dict, bone_xf: dict) -> np.ndarray:
    """CPU linear blend skinning in character space: v' = sum_b w_b * (G_b_cur * G_b_rest^-1) v (Python twin of the Godot test)."""
    Vc = np.array(mesh["vertices_character_local"], float)
    out = np.zeros_like(Vc)
    for b, w in weights.items():
        M = bone_xf[b]
        h = np.hstack([Vc, np.ones((len(Vc), 1))]) @ M.T
        out += np.array(w)[:, None] * h[:, :2]
    return out
