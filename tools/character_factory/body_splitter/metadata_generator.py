"""Step 6.4/6.5 metadata — body_parts.json and joint_boundaries.json."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from common import Profile, write_json
from image_analyzer import SourceImage

SCHEMA_VERSION = "1.0.0"


def _rel(path: Path, root: Path) -> str:
    try:
        return str(path.resolve().relative_to(root.resolve())).replace("\\", "/")
    except ValueError:
        return str(path).replace("\\", "/")


def body_parts(src: SourceImage, profile: Profile, extracted: list[dict[str, Any]], out_root: Path) -> dict[str, Any]:
    w, h = src.width, src.height
    bbox = src.report["character_bbox"]
    parts = []
    for e in extracted:
        x0, y0, x1, y1 = e["bbox"]
        p = e["part"]
        parts.append({
            "id": p["id"],
            "name": p["name"],
            "texture_path": _rel(e["crop_path"], out_root),
            "full_canvas_texture_path": _rel(e["full_path"], out_root),
            "x": x0,
            "y": y0,
            "width": x1 - x0,
            "height": y1 - y0,
            "bounding_box": {"x0": x0, "y0": y0, "x1": x1, "y1": y1},
            "normalized_bounding_box": {"x0": round(x0 / w, 6), "y0": round(y0 / h, 6),
                                        "x1": round(x1 / w, 6), "y1": round(y1 / h, 6)},
            "source_offset": [x0, y0],
            "crop_center_on_source": [x0 + (x1 - x0) / 2, y0 + (y1 - y0) / 2],
            "pixel_count": e["pixel_count"],
            "suggested_z_index": p["suggested_z_index"],
        })
    data = {
        "schema_version": SCHEMA_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "generator": "tools/character_factory/body_splitter",
        "profile": profile.raw["profile_name"],
        "source_image_path": _rel(src.path, out_root),
        "source_sha256": src.sha256,
        "source_width": w,
        "source_height": h,
        "character_bounding_box": {"x0": bbox[0], "y0": bbox[1], "x1": bbox[2], "y1": bbox[3]},
        "part_count": len(parts),
        "coordinate_system": {
            "origin": "top_left",
            "x_axis": "right",
            "y_axis": "down",
            "units": "source_pixels",
            "bbox_convention": "x1/y1 exclusive",
            "placement": "draw texture_path with its top-left corner at (x, y) on the source canvas",
        },
        "paths_relative_to": "output root (e.g. assets/characters/base)",
        "pivots": None,
        "pivots_note": "Official pivots are intentionally not generated before the Auto Skeleton module.",
        "stray_pixels_excluded": src.report["stray_pixels"],
        "parts": parts,
    }
    write_json(out_root / "metadata" / "body_parts.json", data)
    return data


def joint_boundaries(src: SourceImage, joints: dict[str, Any], out_root: Path) -> dict[str, Any]:
    data = {
        "schema_version": SCHEMA_VERSION,
        "source_width": src.width,
        "source_height": src.height,
        "coordinate_system": {"origin": "top_left", "x_axis": "right", "y_axis": "down"},
        "note": "Boundary info and reconstruction zones only. No inpainting has been performed in Module 01.",
        **joints,
    }
    write_json(out_root / "metadata" / "joint_boundaries.json", data)
    return data
