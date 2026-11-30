"""Module 06 - CPU forward kinematics + linear blend skinning that mirror the Godot runtime exactly:
Bone2D local = Transform2D(rest_rotation + delta, rest_origin) (BonePoseController), global = parent * local
(character / Skeleton2D space), Polygon2D skinning v' = sum_b w_b (G_b(pose) G_b(rest)^-1) v
(the same formula as MeshDebugRenderer.deformed_character_vertices, checked against Godot in W21)."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np


def _mat(rot: float, origin) -> np.ndarray:
    c, s = np.cos(rot), np.sin(rot)
    return np.array([[c, -s, origin[0]], [s, c, origin[1]], [0.0, 0.0, 1.0]])


class Skeleton:
    def __init__(self, sdef_path: Path):
        sd = json.loads(Path(sdef_path).read_text())
        self.sdef = sd
        self.bones = [b["id"] for b in sd["bones"]]
        self.index = {b: i for i, b in enumerate(self.bones)}
        self.parent = {b["id"]: b["parent_id"] for b in sd["bones"]}
        self.rest_rot = {b["id"]: float(b["local_rotation_rad"]) for b in sd["bones"]}
        self.rest_pos = {b["id"]: np.array(b["local_position"], float) for b in sd["bones"]}
        lim = sd["joint_limits"]["bones"]
        self.limits = lim
        self.sign = {b: int(lim[b].get("anatomical_motion_sign", 1)) for b in self.bones if b in lim}
        self.rest_global = self.globals({})
        self.rest_inv = {b: np.linalg.inv(m) for b, m in self.rest_global.items()}
        # self-check vs the stored global rest transforms
        for b in sd["bones"]:
            g = b["global_rest_transform"]
            ref = np.array([[g["x"][0], g["y"][0], g["origin"][0]], [g["x"][1], g["y"][1], g["origin"][1]], [0, 0, 1]])
            assert np.allclose(ref, self.rest_global[b["id"]], atol=1e-4), b["id"]

    def globals(self, pose: dict) -> dict:
        """pose: bone -> rotation delta (radians, raw Bone2D delta, NOT anatomical)"""
        out = {}
        for b in self.bones:                      # skeleton_definition lists parents before children
            loc = _mat(self.rest_rot[b] + float(pose.get(b, 0.0)), self.rest_pos[b])
            p = self.parent[b]
            out[b] = loc if p is None else out[p] @ loc
        return out

    def skin_mats(self, pose: dict) -> dict:
        g = self.globals(pose)
        return {b: g[b] @ self.rest_inv[b] for b in self.bones}

    def anat(self, pose_deg: dict) -> dict:
        """anatomical degrees (positive = flexion/lift/forward per joint_limits) -> raw radians delta"""
        return {b: np.radians(float(v)) * self.sign.get(b, 1) for b, v in pose_deg.items()}

    def soft(self, b):
        return self.limits[b].get("soft_deg")

    def stress(self, b):
        return self.limits[b].get("stress_deg")


def skin(V: np.ndarray, bone_ids: list, W: np.ndarray, mats: dict) -> np.ndarray:
    """V (n,2) character space, W (n,k) weights for bone_ids -> deformed (n,2)"""
    out = np.zeros_like(V)
    Vh = np.c_[V, np.ones(len(V))]
    for j, b in enumerate(bone_ids):
        out += W[:, j:j + 1] * (Vh @ mats[b][:2].T)
    return out


def bone_points(V: np.ndarray, bone_ids: list, mats: dict) -> np.ndarray:
    """q (n,k,2): every vertex moved rigidly by every candidate bone"""
    Vh = np.c_[V, np.ones(len(V))]
    return np.stack([Vh @ mats[b][:2].T for b in bone_ids], axis=1)
