"""2D affine helpers matching Godot's Transform2D (columns x, y, origin; +Y down; positive angle = clockwise on screen).

Bone convention: a bone's local +X axis points from its start joint to its end joint, scale (1,1), no skew.
global_rest = T(start) * R(atan2(dir.y, dir.x));  local_rest = parent_global_rest^-1 * global_rest.
"""
from __future__ import annotations

import math

import numpy as np


def make(angle: float, origin) -> np.ndarray:
    c, s = math.cos(angle), math.sin(angle)
    return np.array([[c, -s, float(origin[0])], [s, c, float(origin[1])], [0.0, 0.0, 1.0]])


def inverse(m: np.ndarray) -> np.ndarray:
    return np.linalg.inv(m)


def angle_of(m: np.ndarray) -> float:
    return math.atan2(m[1, 0], m[0, 0])


def origin_of(m: np.ndarray) -> list[float]:
    return [float(m[0, 2]), float(m[1, 2])]


def apply(m: np.ndarray, p) -> np.ndarray:
    return (m @ np.array([p[0], p[1], 1.0]))[:2]


def to_godot(m: np.ndarray) -> dict:
    """Transform2D as {x:[..], y:[..], origin:[..]} (column vectors, like Godot's constructor)."""
    return {"x": [float(m[0, 0]), float(m[1, 0])], "y": [float(m[0, 1]), float(m[1, 1])], "origin": origin_of(m)}


def scale_of(m: np.ndarray) -> list[float]:
    return [float(np.hypot(m[0, 0], m[1, 0])), float(np.hypot(m[0, 1], m[1, 1]))]
