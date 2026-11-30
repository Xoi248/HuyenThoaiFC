"""Shared helpers for Module 02: config, Module 01 data loading, geometry utilities."""
from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image
from scipy import ndimage as ndi

LOG = logging.getLogger("joint_reconstruction")
REFERENCE_SIZE = 1254
EIGHT = np.ones((3, 3), bool)
FOUR = ndi.generate_binary_structure(2, 1)


class ReconError(RuntimeError):
    """Stops the pipeline with a clear message."""


def setup_logging(verbose: bool) -> None:
    logging.basicConfig(level=logging.DEBUG if verbose else logging.INFO,
                        format="%(asctime)s | %(levelname)-7s | %(message)s", datefmt="%H:%M:%S")


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False, default=_json_default), encoding="utf-8")


def _json_default(o):
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating,)):
        return float(o)
    if isinstance(o, np.ndarray):
        return o.tolist()
    raise TypeError(type(o))


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def luminance(rgb: np.ndarray) -> np.ndarray:
    rgb = rgb.astype(np.float32)
    return 0.299 * rgb[..., 0] + 0.587 * rgb[..., 1] + 0.114 * rgb[..., 2]


def unit(v) -> np.ndarray:
    v = np.asarray(v, dtype=np.float64)
    n = np.linalg.norm(v)
    if n == 0:
        raise ReconError("zero-length direction in config")
    return v / n


def bbox_of(mask: np.ndarray) -> list[int] | None:
    ys, xs = np.nonzero(mask)
    if not len(xs):
        return None
    return [int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1]


@dataclass
class Module01:
    """Everything Module 01 produced, loaded read-only and cross-checked."""
    root: Path
    source_path: Path
    source: np.ndarray                    # H x W x 4 uint8
    owner: np.ndarray                     # H x W int16 (0 = none)
    body_parts: dict[str, Any]
    joints: dict[str, Any]
    parts: dict[str, dict[str, Any]]      # name -> body_parts entry
    masks: dict[str, np.ndarray]          # name -> original visible mask (full canvas)
    lineart: np.ndarray                   # dark pixels of the source (lum < threshold)
    seam_cuts: dict[str, list[list[int]]]
    stray: np.ndarray
    checks: dict[str, Any] = field(default_factory=dict)

    @property
    def h(self) -> int:
        return self.source.shape[0]

    @property
    def w(self) -> int:
        return self.source.shape[1]

    @property
    def alpha(self) -> np.ndarray:
        return self.source[..., 3]

    def z(self, name: str) -> int:
        return int(self.parts[name]["suggested_z_index"])

    def px(self, v_at_1254: float) -> float:
        return v_at_1254 * min(self.w, self.h) / REFERENCE_SIZE

    def npx(self, p) -> np.ndarray:
        """normalized (x/w, y/h) -> pixel (x, y) float"""
        return np.array([p[0] * self.w, p[1] * self.h], dtype=np.float64)

    def part_canvas(self, name: str) -> np.ndarray:
        """Full-canvas RGBA of the original visible part (other pixels transparent)."""
        out = np.zeros_like(self.source)
        m = self.masks[name]
        out[m] = self.source[m]
        return out


def load_module01(root: Path, lineart_threshold: float) -> Module01:
    """Load and re-validate Module 01 output from disk (does not regenerate anything)."""
    meta_p = root / "metadata" / "body_parts.json"
    joints_p = root / "metadata" / "joint_boundaries.json"
    for p in (meta_p, joints_p, root / "debug" / "ownership_map_ids.png", root / "debug" / "segmentation_report.json"):
        if not p.is_file():
            raise ReconError(f"Module 01 output missing: {p}. Run body_splitter first.")
    body = json.loads(meta_p.read_text(encoding="utf-8"))
    joints = json.loads(joints_p.read_text(encoding="utf-8"))
    src_path = (root / body["source_image_path"]).resolve()
    if not src_path.is_file():
        raise ReconError(f"Source image not found: {src_path}")
    if sha256(src_path) != body["source_sha256"]:
        raise ReconError("Source image changed since Module 01 ran (sha256 mismatch). Re-run Module 01.")
    src = np.array(Image.open(src_path).convert("RGBA"))
    owner = np.array(Image.open(root / "debug" / "ownership_map_ids.png")).astype(np.int16)
    seg = json.loads((root / "debug" / "segmentation_report.json").read_text(encoding="utf-8"))
    stray_p = root / "debug" / "stray_noise_excluded.png"
    stray = np.array(Image.open(stray_p))[..., 3] > 0 if stray_p.is_file() else np.zeros(owner.shape, bool)

    parts = {p["name"]: p for p in body["parts"]}
    masks: dict[str, np.ndarray] = {}
    restored = np.zeros_like(src)
    coverage = np.zeros(owner.shape, np.int32)
    mismatch = {}
    for name, p in parts.items():
        crop = np.array(Image.open(root / p["texture_path"]).convert("RGBA"))
        x, y = p["x"], p["y"]
        vis = crop[..., 3] > 0
        m = np.zeros(owner.shape, bool)
        m[y:y + p["height"], x:x + p["width"]] = vis
        masks[name] = m
        restored[m] = crop[vis]
        coverage += m
        bad = int((m != (owner == p["id"])).sum())
        if bad:
            mismatch[name] = bad
    visible = (src[..., 3] > 0) & ~stray
    checks = {
        "parts": len(parts),
        "missing_pixels": int((visible & (coverage == 0)).sum()),
        "duplicated_pixels": int((coverage > 1).sum()),
        "changed_rgba_pixels": int((np.any(restored != src, axis=2) & visible).sum()),
        "ownership_map_vs_textures_mismatch": mismatch,
        "stray_pixels_excluded": int(stray.sum()),
        "stray_max_alpha": int(src[stray][:, 3].max()) if stray.any() else 0,
        "module01_report_passed": json.loads((root / "debug" / "validation_report.json").read_text())["overall_passed"],
    }
    ok = (checks["parts"] == 10 and not checks["missing_pixels"] and not checks["duplicated_pixels"]
          and not checks["changed_rgba_pixels"] and not mismatch and checks["stray_max_alpha"] <= 2)
    checks["passed"] = ok
    if not ok:
        raise ReconError(f"Module 01 data failed re-validation: {checks}")
    LOG.info("Module 01 re-validated from disk: 10 parts, 0 missing, 0 duplicated, 0 changed RGBA")
    lineart = (luminance(src[..., :3]) < lineart_threshold) & (src[..., 3] > 0)
    return Module01(root=root, source_path=src_path, source=src, owner=owner, body_parts=body, joints=joints,
                    parts=parts, masks=masks, lineart=lineart,
                    seam_cuts={c["name"]: c["points_px"] for c in seg["region_detection"]["seam_cuts"]},
                    stray=stray, checks=checks)


def joint(m01: Module01, name: str) -> dict[str, Any]:
    for j in m01.joints["joints"]:
        if j["name"] == name:
            return j
    raise ReconError(f"Joint '{name}' not in joint_boundaries.json")


def joint_mask(m01: Module01, name: str) -> np.ndarray:
    j = joint(m01, name)
    return np.array(Image.open(m01.root / j["boundary_mask_path"])) > 0
