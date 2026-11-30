"""Step 6.6 — Reconstruction Test.

Rebuilds the character only from what was written to disk (cropped PNGs +
body_parts.json), so it also proves the metadata is sufficient.

Two reconstructions:
* ownership restore: copy each part's visible pixels to (x, y) — exact, no blending;
* alpha composite in suggested_z_index order — what an engine would draw.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image


@dataclass
class Reconstruction:
    restored: np.ndarray          # H x W x 4
    composited: np.ndarray        # H x W x 4
    coverage: np.ndarray          # H x W uint8, number of parts with alpha>0 at the pixel
    owner_from_files: np.ndarray  # H x W int16, id of the (last) part covering the pixel
    full_canvas_mismatch: dict[str, int]
    file_info: dict[str, dict[str, Any]]


def rebuild(out_root: Path) -> Reconstruction:
    meta = json.loads((out_root / "metadata" / "body_parts.json").read_text(encoding="utf-8"))
    w, h = meta["source_width"], meta["source_height"]
    restored = np.zeros((h, w, 4), dtype=np.uint8)
    coverage = np.zeros((h, w), dtype=np.uint8)
    owner = np.zeros((h, w), dtype=np.int16)
    composite = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    mismatch, info = {}, {}

    for p in sorted(meta["parts"], key=lambda q: q["suggested_z_index"]):
        crop_img = Image.open(out_root / p["texture_path"])
        full_img = Image.open(out_root / p["full_canvas_texture_path"])
        info[p["name"]] = {"crop_mode": crop_img.mode, "crop_size": list(crop_img.size),
                           "full_mode": full_img.mode, "full_size": list(full_img.size)}
        crop = np.array(crop_img.convert("RGBA"))
        full = np.array(full_img.convert("RGBA"))
        x, y, cw, ch = p["x"], p["y"], p["width"], p["height"]
        assert crop.shape[:2] == (ch, cw), f"{p['name']}: crop size differs from metadata"

        vis = crop[..., 3] > 0
        region = restored[y:y + ch, x:x + cw]
        region[vis] = crop[vis]
        coverage[y:y + ch, x:x + cw] += vis.astype(np.uint8)
        owner[y:y + ch, x:x + cw][vis] = p["id"]

        placed = np.zeros((h, w, 4), dtype=np.uint8)
        placed[y:y + ch, x:x + cw] = crop
        mismatch[p["name"]] = int(np.any(placed != full, axis=2).sum())

        layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        layer.paste(crop_img.convert("RGBA"), (x, y))
        composite = Image.alpha_composite(composite, layer)

    return Reconstruction(restored=restored, composited=np.array(composite), coverage=coverage,
                          owner_from_files=owner, full_canvas_mismatch=mismatch, file_info=info)
