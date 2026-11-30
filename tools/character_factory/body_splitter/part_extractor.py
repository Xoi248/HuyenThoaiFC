"""Step 6.4 — Part Extraction.

Copies owned pixels verbatim (RGBA untouched) from the source into
* parts_full_canvas/<name>.png — same size and coordinate system as the source;
* parts_raw/<name>.png        — cropped to the part's tight bounding box.
Non-owned pixels are (0,0,0,0). No resize, no blur, no stroke.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

from common import LOG, Profile
from image_analyzer import SourceImage
from mask_generator import Ownership


def _save_png(arr: np.ndarray, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    assert arr.dtype == np.uint8 and arr.ndim == 3 and arr.shape[2] == 4
    Image.fromarray(arr).save(path, format="PNG", optimize=False, compress_level=6)


def extract(src: SourceImage, profile: Profile, own: Ownership, out_root: Path) -> list[dict[str, Any]]:
    raw_dir = out_root / "parts_raw"
    full_dir = out_root / "parts_full_canvas"
    results = []
    for part in profile.parts:
        name = part["name"]
        mask = own.masks[name]
        full = np.zeros_like(src.rgba)
        full[mask] = src.rgba[mask]
        ys, xs = np.nonzero(mask)
        x0, y0, x1, y1 = int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1
        crop = full[y0:y1, x0:x1].copy()

        full_path = full_dir / f"{name}.png"
        crop_path = raw_dir / f"{name}.png"
        _save_png(full, full_path)
        _save_png(crop, crop_path)
        LOG.info("Exported %-10s crop %4dx%-4d at (%d,%d)", name, x1 - x0, y1 - y0, x0, y0)
        results.append({
            "part": part,
            "crop_path": crop_path,
            "full_path": full_path,
            "bbox": [x0, y0, x1, y1],
            "pixel_count": int(mask.sum()),
        })
    return results
