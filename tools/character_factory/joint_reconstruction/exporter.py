"""Writes parts_completed/, reconstruction_masks/ and metadata/body_parts_completed.json.
Module 01 folders are never touched."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

from boundary_classifier import CLASSES
from common import LOG, Module01, bbox_of, sha256, write_json
from part_reconstructor import PartResult

SCHEMA = "1.0.0"


def _save(arr: np.ndarray, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(arr).save(path, format="PNG")


def _mask_png(m: np.ndarray) -> np.ndarray:
    return (m.astype(np.uint8) * 255)


def pelvis_regions(m01: Module01, res: PartResult, cfg: dict[str, Any]) -> dict[str, np.ndarray]:
    """Waist / near shorts leg / far shorts leg / crotch masks for the Mesh module."""
    final = res.rgba[..., 3] > 0
    orig = res.original_mask
    x0, y0, x1, y1 = bbox_of(final)
    cols = np.arange(x0, x1)
    bottom = np.array([np.nonzero(orig[:, x])[0].max() if orig[:, x].any() else -1 for x in cols])
    mid0, mid1 = int(len(cols) * 0.3), int(len(cols) * 0.7)
    xc = int(cols[mid0 + int(np.argmin(np.where(bottom[mid0:mid1] < 0, 10 ** 6, bottom[mid0:mid1])))])
    yo = bbox_of(orig)[1]
    waist_h = m01.px(cfg["pelvis_regions"]["waist_band_px"])
    half = m01.px(cfg["pelvis_regions"]["crotch_half_width_px"])
    yy, xx = np.mgrid[0:final.shape[0], 0:final.shape[1]]
    waist = final & (yy < yo + waist_h)
    rest = final & ~waist
    crotch = rest & (np.abs(xx - xc) <= half)
    near = rest & ~crotch & (xx < xc)
    far = rest & ~crotch & (xx > xc)
    return {"waist": waist, "near_shorts_leg": near, "far_shorts_leg": far, "crotch": crotch,
            "_split_x": xc}


def export(m01: Module01, cfg: dict[str, Any], results: dict[str, PartResult], cls_map: np.ndarray,
           cls_report: dict[str, Any], probe_pivots: dict[str, Any], out_root: Path, suffix: str = "",
           extra_meta: dict[str, Any] | None = None) -> dict[str, Any]:
    comp_name, mask_name = f"parts_completed{suffix}", f"reconstruction_masks{suffix}"
    comp_dir = out_root / comp_name
    mask_root = out_root / mask_name
    w, h = m01.w, m01.h
    parts_meta = []
    for name, res in results.items():
        p01 = m01.parts[name]
        pcfg = cfg["parts"][name]
        final = res.rgba[..., 3] > 0
        x0, y0, x1, y1 = bbox_of(final)
        crop = res.rgba[y0:y1, x0:x1]
        _save(crop, comp_dir / f"{name}.png")
        md = mask_root / name
        om = res.original_mask[y0:y1, x0:x1]
        nm = res.new_mask[y0:y1, x0:x1]
        _save(_mask_png(om), md / "original_visible_mask.png")
        _save(_mask_png(nm), md / "reconstruction_mask.png")
        _save(_mask_png(crop[..., 3] > 0), md / "final_alpha_mask.png")
        ov = crop.copy(); ov[~om] = 0
        rv = crop.copy(); rv[~nm] = 0
        _save(ov, md / "original_visible_texture.png")
        _save(rv, md / "reconstructed_texture.png")
        _save(np.where(res.original_mask, cls_map, 0)[y0:y1, x0:x1].astype(np.uint8), md / "boundary_classes.png")
        extra = {}
        if name == "pelvis":
            regs = pelvis_regions(m01, res, cfg)
            for k, v in regs.items():
                if not k.startswith("_"):
                    _save(_mask_png(v[y0:y1, x0:x1]), md / "deform_regions" / f"{k}.png")
            extra["mesh_deformation_regions"] = {
                k: {"mask_path": f"{mask_name}/pelvis/deform_regions/{k}.png", "pixels": int(v.sum())}
                for k, v in regs.items() if not k.startswith("_")}
            extra["mesh_deformation_regions"]["split_x_on_source"] = regs["_split_x"]
            extra["mesh_note"] = ("Shorts are one texture. Near/far shorts legs and crotch must be weighted to the "
                                  "matching thigh bones in the Mesh module; a single rigid pelvis will not look "
                                  "right in running/shooting poses.")

        joints = []
        for j in m01.joints["joints"]:
            if name in j["parts"]:
                joints.append({"joint": j["name"], "with": [q for q in j["parts"] if q != name][0],
                               "role": "front" if j["front_part"] == name else "back",
                               "boundary_bbox": j["boundary_bbox"], "boundary_centroid": j["boundary_centroid"],
                               "probe_pivot_rough": probe_pivots.get(j["name"])})
        overlaps = {t: {"overlap_length_px": info.get("overlap_length_px"),
                        "hidden_width_px_range": info.get("hidden_width_px_range"),
                        "occluders": info.get("occluders")} for t, info in res.targets.items()}
        parts_meta.append({
            "id": p01["id"], "name": name,
            "raw_texture_path": p01["texture_path"],
            "completed_texture_path": f"{comp_name}/{name}.png",
            "original_bounding_box": p01["bounding_box"],
            "completed_bounding_box": {"x0": x0, "y0": y0, "x1": x1, "y1": y1},
            "original_source_offset": p01["source_offset"],
            "completed_source_offset": [x0, y0],
            "completed_size": [x1 - x0, y1 - y0],
            "raw_offset_inside_completed": [p01["x"] - x0, p01["y"] - y0],
            "original_visible_mask_path": f"{mask_name}/{name}/original_visible_mask.png",
            "reconstruction_mask_path": f"{mask_name}/{name}/reconstruction_mask.png",
            "final_alpha_mask_path": f"{mask_name}/{name}/final_alpha_mask.png",
            "original_visible_texture_path": f"{mask_name}/{name}/original_visible_texture.png",
            "reconstructed_texture_path": f"{mask_name}/{name}/reconstructed_texture.png",
            "boundary_classes_path": f"{mask_name}/{name}/boundary_classes.png",
            "original_pixel_count": int(res.original_mask.sum()),
            "reconstructed_pixel_count": int(res.new_mask.sum()),
            "reconstruction_method": pcfg["method"],
            "reconstruction_targets": overlaps,
            "occluding_parts": pcfg.get("occluders", []),
            "boundary_classification": cls_report[name],
            "suggested_joint_regions": joints,
            "suggested_z_index": p01["suggested_z_index"],
            "confidence": pcfg["confidence"],
            "reason_if_unchanged": pcfg.get("reason"),
            "known_limitations": pcfg.get("known_limitations", []),
            **extra,
        })
        LOG.info("Exported %-10s completed %4dx%-4d at (%d,%d)  +%d px", name, x1 - x0, y1 - y0, x0, y0, int(res.new_mask.sum()))
    meta = {
        "schema_version": SCHEMA,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "generator": "tools/character_factory/joint_reconstruction",
        "profile": cfg["profile_name"],
        "source_image_path": m01.body_parts["source_image_path"],
        "source_sha256": sha256(m01.source_path),
        "module01_body_parts": "metadata/body_parts.json",
        "source_width": w, "source_height": h,
        "coordinate_system": {"origin": "top_left", "x_axis": "right", "y_axis": "down", "units": "source_pixels",
                              "bbox_convention": "x1/y1 exclusive",
                              "placement": "draw completed_texture_path with its top-left at completed_source_offset, "
                                           "in ascending suggested_z_index"},
        "pivots": None,
        "pivots_note": "No official pivots/Skeleton2D in Module 02. probe_pivot_rough values are only test pivots.",
        "boundary_class_legend": {str(k): v for k, v in CLASSES.items()},
        "part_count": len(parts_meta),
        "parts": parts_meta,
    }
    if extra_meta:
        meta.update(extra_meta)
    write_json(out_root / "metadata" / f"body_parts_completed{suffix}.json", meta)
    return meta
