"""UV convention (Module 05). Verified at runtime in Godot 4.7.2 (per-part render == Sprite2D render):
Polygon2D.uv is in TEXTURE PIXEL coordinates (Godot divides by the texture size internally; texture_offset = 0,
texture_scale = 1, texture_rotation = 0). Mesh vertices are stored texture-local, so uv == vertex exactly.
Polygon2D.position = source_offset - character_origin (character space) -> source_offset is applied ONCE."""
from __future__ import annotations

import numpy as np


def make_uv(vertices_texture_local: np.ndarray, width: int, height: int) -> dict:
    uv = vertices_texture_local.copy()
    outside = int(((uv[:, 0] < 0) | (uv[:, 1] < 0) | (uv[:, 0] > width) | (uv[:, 1] > height)).sum())
    return {"uv_pixels": uv, "uv_normalized": uv / np.array([width, height], float), "outside_texture_bounds": outside}


def to_character(vertices_texture_local: np.ndarray, source_offset, origin) -> np.ndarray:
    return vertices_texture_local + np.array(source_offset, float) - np.array(origin, float)
