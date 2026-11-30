"""Image measurements for the Auto Skeleton (Module 04). Everything here is MEASURED from the source image and
the Module 01 ownership map (visible pixels only, source space, float coordinates). No joint is placed here;
anatomical_analyzer.py turns these measurements into landmarks."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

PART_IDS = {1: "head", 2: "neck", 3: "torso", 4: "arm_near", 5: "arm_far", 6: "pelvis",
            7: "leg_near", 8: "leg_far", 9: "boot_near", 10: "boot_far"}


@dataclass
class Scene:
    rgba: np.ndarray                    # H x W x 4 uint8 (source)
    ids: np.ndarray                     # H x W ownership ids (visible pixels)
    cfg: dict
    masks: dict = field(default_factory=dict)

    def part(self, name: str) -> np.ndarray:
        if name not in self.masks:
            pid = [k for k, v in PART_IDS.items() if v == name][0]
            self.masks[name] = (self.ids == pid) & (self.rgba[..., 3] >= self.cfg["colour_classes"]["alpha_min"])
        return self.masks[name]


def load_scene(base: Path, cfg: dict) -> Scene:
    rgba = np.asarray(Image.open(base / "source/base_idle_34.png").convert("RGBA"))
    ids = np.asarray(Image.open(base / "debug/ownership_map_ids.png"))
    return Scene(rgba=rgba, ids=ids, cfg=cfg)


def colour_masks(sc: Scene) -> dict[str, np.ndarray]:
    c = sc.cfg["colour_classes"]
    r, g, b, a = [sc.rgba[..., i].astype(np.int32) for i in range(4)]
    lum = (299 * r + 587 * g + 114 * b) // 1000
    vis = a >= c["alpha_min"]
    skin = vis & (r >= c["skin"]["r_min"]) & ((r - b) >= c["skin"]["r_minus_b_min"]) & (lum >= c["skin"]["lum_min"])
    cloth = vis & (lum >= c["cloth"]["lum_min"]) & (np.abs(r - b) <= c["cloth"]["abs_r_minus_b_max"])
    line = vis & (lum <= c["line"]["lum_max"])
    return {"skin": skin, "cloth": cloth, "line": line, "visible": vis}


def largest_component(m: np.ndarray) -> np.ndarray:
    lab, n = ndimage.label(m)
    if n == 0:
        return m
    sizes = ndimage.sum(m, lab, range(1, n + 1))
    return lab == (int(np.argmax(sizes)) + 1)


def row_run(m: np.ndarray, y: int, x_hint: float) -> tuple[float, float] | None:
    """Contiguous run of True in row y that contains (or is nearest to) x_hint -> (x_start, x_end_exclusive)."""
    if y < 0 or y >= m.shape[0]:
        return None
    xs = np.nonzero(m[y])[0]
    if xs.size == 0:
        return None
    splits = np.nonzero(np.diff(xs) > 1)[0]
    starts = np.concatenate([[xs[0]], xs[splits + 1]])
    ends = np.concatenate([xs[splits], [xs[-1]]]) + 1
    best = None
    for s, e in zip(starts, ends):
        d = 0 if s <= x_hint < e else min(abs(x_hint - s), abs(x_hint - e))
        if best is None or d < best[0]:
            best = (d, float(s), float(e))
    return best[1], best[2]


def cross_sections(m: np.ndarray, p0: np.ndarray, p1: np.ndarray, n: int = 120, max_half: float = 200.0):
    """Sample n cross-sections perpendicular to p0->p1. Returns t, centre points, widths (NaN where empty).
    Each section follows the run around the previous centre (so a limb is tracked even when it bends)."""
    d = (p1 - p0) / np.linalg.norm(p1 - p0)
    nrm = np.array([-d[1], d[0]])
    ts = np.linspace(0.0, 1.0, n)
    centres, widths = np.full((n, 2), np.nan), np.full(n, np.nan)
    prev_off = 0.0
    steps = np.arange(-max_half, max_half + 0.5, 0.5)
    for i, t in enumerate(ts):
        base = p0 + t * (p1 - p0)
        pts = base[None, :] + steps[:, None] * nrm[None, :]
        xi, yi = np.round(pts[:, 0]).astype(int), np.round(pts[:, 1]).astype(int)
        ok = (xi >= 0) & (yi >= 0) & (xi < m.shape[1]) & (yi < m.shape[0])
        inside = np.zeros(len(steps), bool)
        inside[ok] = m[yi[ok], xi[ok]]
        if not inside.any():
            continue
        idx = np.nonzero(inside)[0]
        splits = np.nonzero(np.diff(idx) > 1)[0]
        starts = np.concatenate([[idx[0]], idx[splits + 1]])
        ends = np.concatenate([idx[splits], [idx[-1]]])
        best = min(zip(starts, ends), key=lambda se: 0 if steps[se[0]] <= prev_off <= steps[se[1]] else min(abs(steps[se[0]] - prev_off), abs(steps[se[1]] - prev_off)))
        lo, hi = steps[best[0]], steps[best[1]]
        mid = (lo + hi) / 2.0
        prev_off = mid
        centres[i] = base + mid * nrm
        widths[i] = hi - lo + 0.5
    return ts, centres, widths


def polyline_length(pts: np.ndarray) -> np.ndarray:
    seg = np.linalg.norm(np.diff(pts, axis=0), axis=1)
    return np.concatenate([[0.0], np.cumsum(seg)])


def turning_angle_deg(pts: np.ndarray, i: int, w: int) -> float:
    a, b, c = pts[max(0, i - w)], pts[i], pts[min(len(pts) - 1, i + w)]
    v1, v2 = b - a, c - b
    if np.linalg.norm(v1) < 1e-6 or np.linalg.norm(v2) < 1e-6:
        return 0.0
    ang = np.degrees(np.arctan2(v1[0] * v2[1] - v1[1] * v2[0], v1 @ v2))
    return float(abs(ang))


def boundary_points(a: np.ndarray, b: np.ndarray, r: int = 2) -> np.ndarray:
    """Pixels of mask a that touch mask b (within r px) -> N x 2 (x, y) float pixel centres."""
    touch = a & ndimage.binary_dilation(b, iterations=r)
    ys, xs = np.nonzero(touch)
    return np.stack([xs + 0.5, ys + 0.5], axis=1).astype(float)


def load_test_pivots(base: Path) -> dict:
    d = json.loads((base / "metadata/character_definition.json").read_text())
    return {j["id"]: j["test_pivot_source"] for j in d["joint_hints"]}
