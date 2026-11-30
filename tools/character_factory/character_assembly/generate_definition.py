#!/usr/bin/env python3
"""Module 03 — build the single official CharacterDefinition (character_definition.json) from Module 02.1 V2 output.

Sources (read-only): metadata/body_parts_completed_v2.json, parts_completed_v2/*.png, reconstruction_masks_v2/,
tools/.../optimized_params_v2.json (test pivots), metadata/reconstruction_report_v2.json, source image.

Coordinate systems
  Source Image Space : origin top-left of base_idle_34.png, +X right, +Y down, source pixels.
  Character Local    : origin = Character Origin (between the feet on the ground line), +X right, +Y down
                       -> the body lives at negative Y. character = source - origin.
  Texture Space      : origin top-left of a part PNG; source = texture + source_offset.

    python tools/character_factory/character_assembly/generate_definition.py --base assets/characters/base
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parents[2]
JR = HERE.parent / "joint_reconstruction"
SCHEMA = "1.0.0"

PART_IDS = ["head", "neck", "torso", "arm_near", "arm_far", "pelvis", "leg_near", "leg_far", "boot_near", "boot_far"]
# transform groups (NOT render order — render order comes from layer_order below)
GROUPS = [
    {"id": "FarLegGroup", "parent": "VisualRoot"},
    {"id": "NearLegGroup", "parent": "VisualRoot"},
    {"id": "PelvisGroup", "parent": "VisualRoot"},
    {"id": "UpperBodyGroup", "parent": "VisualRoot"},
    {"id": "FarArmGroup", "parent": "UpperBodyGroup"},
    {"id": "NearArmGroup", "parent": "UpperBodyGroup"},
    {"id": "HeadGroup", "parent": "UpperBodyGroup"},
]
PART_GROUP = {"leg_far": "FarLegGroup", "boot_far": "FarLegGroup", "leg_near": "NearLegGroup", "boot_near": "NearLegGroup",
              "pelvis": "PelvisGroup", "arm_far": "FarArmGroup", "neck": "UpperBodyGroup", "torso": "UpperBodyGroup",
              "arm_near": "NearArmGroup", "head": "HeadGroup"}
NODE_NAME = {"head": "Head", "neck": "Neck", "torso": "Torso", "arm_near": "ArmNear", "arm_far": "ArmFar", "pelvis": "Pelvis",
             "leg_near": "LegNear", "leg_far": "LegFar", "boot_near": "BootNear", "boot_far": "BootFar"}


def res_path(p: Path) -> str:
    return "res://" + str(p.resolve().relative_to(PROJECT.resolve())).replace("\\", "/")


def ground_and_origin(src: np.ndarray, boot_masks: dict[str, np.ndarray], stray: np.ndarray, contact_band: float):
    """Ground line = lowest opaque row of the boot soles (cleat tips). Character Origin = midpoint (x) of the two
    feet's contact zones on that line. Uses only the boots, so head/hair/accessories/crop boxes never move it."""
    a = src[..., 3]
    feet = {}
    for name, m in boot_masks.items():
        solid = m & (a >= 128) & ~stray
        ys, xs = np.nonzero(solid)
        low = ys.max()
        band = solid & (np.arange(src.shape[0])[:, None] >= low - contact_band)
        bys, bxs = np.nonzero(band)
        feet[name] = {"lowest_row": int(low), "contact_x_mean": float(bxs.mean()),
                      "contact_x_range": [int(bxs.min()), int(bxs.max())], "contact_pixels": int(band.sum())}
    # ground line: bottom edge of the lowest opaque sole row (row index + 1.0 -> pixel boundary)
    ground_y = float(max(f["lowest_row"] for f in feet.values()) + 1.0)
    origin_x = float(np.mean([f["contact_x_mean"] for f in feet.values()]) + 0.5)    # pixel centre -> continuous coords
    return ground_y, origin_x, feet


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", type=Path, required=True)
    ap.add_argument("--out", type=Path, default=None, help="default: <base>/metadata/character_definition.json")
    ap.add_argument("--character-id", default="base_body_v2")
    args = ap.parse_args(argv)
    base = args.base.resolve()
    meta = json.loads((base / "metadata" / "body_parts_completed_v2.json").read_text())
    rep = json.loads((base / "metadata" / "reconstruction_report_v2.json").read_text())
    opt = json.loads((JR / "optimized_params_v2.json").read_text())["joints"]
    src_path = base / meta["source_image_path"]
    src = np.array(Image.open(src_path).convert("RGBA"))
    H, W = src.shape[:2]
    stray_p = base / "debug" / "stray_noise_excluded.png"
    stray = np.array(Image.open(stray_p))[..., 3] > 0 if stray_p.is_file() else np.zeros((H, W), bool)
    owner = np.array(Image.open(base / "debug" / "ownership_map_ids.png"))
    m01 = json.loads((base / "metadata" / "body_parts.json").read_text())
    ids = {p["name"]: p["id"] for p in m01["parts"]}
    boot_masks = {b: owner == ids[b] for b in ("boot_near", "boot_far")}
    ground_y, origin_x, feet = ground_and_origin(src, boot_masks, stray, contact_band=4)
    origin = [origin_x, ground_y]

    char = (src[..., 3] > 0) & ~stray
    ys, xs = np.nonzero(char)
    sb = [float(xs.min()), float(ys.min()), float(xs.max() + 1), float(ys.max() + 1)]

    errors = []
    parts = []
    by = {p["name"]: p for p in meta["parts"]}
    for pid in PART_IDS:
        p = by.get(pid)
        if p is None:
            errors.append(f"missing part {pid}")
            continue
        tex = base / p["completed_texture_path"]
        with Image.open(tex) as im:
            size = list(im.size)
            mode = im.mode
        if size != p["completed_size"]:
            errors.append(f"{pid}: PNG size {size} != metadata {p['completed_size']}")
        ox, oy = p["completed_source_offset"]
        rest_pos = [ox - origin[0], oy - origin[1]]
        parts.append({
            "id": pid,
            "node_name": NODE_NAME[pid],
            "texture_path": res_path(tex),
            "texture_sha256": hashlib.sha256(tex.read_bytes()).hexdigest(),
            "texture_mode": mode,
            "raw_texture_path": res_path(base / p["raw_texture_path"]),
            "source_offset": [float(ox), float(oy)],
            "texture_size": size,
            "source_bounds": [float(ox), float(oy), float(ox + size[0]), float(oy + size[1])],
            "character_bounds": [rest_pos[0], rest_pos[1], rest_pos[0] + size[0], rest_pos[1] + size[1]],
            "z_index": int(p["suggested_z_index"]),
            "visible": True,
            "parent_group": PART_GROUP[pid],
            "transform": {"position": rest_pos, "rotation_deg": 0.0, "scale": [1.0, 1.0],
                          "space": "character_local", "convention": "Sprite2D.centered=false, offset=(0,0): position = texture top-left"},
            "reconstruction_mask_path": res_path(base / p["reconstruction_mask_path"]),
            "original_visible_mask_path": res_path(base / p["original_visible_mask_path"]),
            "reconstructed_pixel_count": p["reconstructed_pixel_count"],
            "confidence": p.get("confidence"),
        })

    # test pivots (Module 02.1 optimisation result) — debug hints only, NOT anatomical joints
    joint_parts = {"head_neck": ("neck", "head"), "shoulder_near_torso": ("torso", "arm_near"),
                   "shoulder_far_torso": ("torso", "arm_far"), "pelvis_leg_near": ("pelvis", "leg_near"),
                   "pelvis_leg_far": ("pelvis", "leg_far"), "leg_near_boot_near": ("leg_near", "boot_near"),
                   "leg_far_boot_far": ("leg_far", "boot_far")}
    joint_hints = []
    for part in parts:
        part["test_pivot_hint"] = None   # neck/torso/pelvis are not the child side of any Module 02.1 test joint
    for jn, (parent, child) in joint_parts.items():
        b = opt[jn]["best"]["pivot"]
        joint_hints.append({
            "id": jn, "parent_part": parent, "child_part": child,
            "test_pivot_source": [float(b[0]), float(b[1])],
            "test_pivot_character": [float(b[0]) - origin[0], float(b[1]) - origin[1]],
            "test_pivot_prior_source": opt[jn]["geometry"]["prior_pivot"],
            "kind": "test_pivot",
            "anatomical_joint": None,
            "note": "Optimised for overlap coverage in Module 02.1 motion probes. NOT a Skeleton2D joint; Module 04 decides anatomical joints.",
        })
        for part in parts:
            if part["id"] == child:
                part["test_pivot_hint"] = {"joint": jn, "source": [float(b[0]), float(b[1])],
                                           "character": [float(b[0]) - origin[0], float(b[1]) - origin[1]], "kind": "test_pivot"}

    layer_order = [p["id"] for p in sorted(parts, key=lambda q: q["z_index"])]
    debt = json.loads((HERE / "technical_debt.json").read_text()) if (HERE / "technical_debt.json").is_file() else []

    definition = {
        "schema_version": SCHEMA,
        "character_id": args.character_id,
        "body_base_id": "base_idle_34",
        "facing_direction": "right",
        "view_angle": "three_quarter",
        "source_image_size": [W, H],
        "source_image_path": res_path(src_path),
        "source_image_sha256": hashlib.sha256(src_path.read_bytes()).hexdigest(),
        "generated_from": {"metadata": res_path(base / "metadata" / "body_parts_completed_v2.json"),
                           "version": meta.get("version"), "report_status": rep["overall_status"]},
        "coordinate_systems": {
            "source": "origin top-left of source image, +X right, +Y down, unit = source pixel",
            "character_local": "origin = character_origin, +X right, +Y down (body at negative Y); character = source - origin",
            "texture": "origin top-left of part PNG; source = texture + source_offset",
            "pixel_convention": "continuous coordinates: pixel (i,j) covers [i,i+1)x[j,j+1); centre = (i+0.5, j+0.5)",
        },
        "character_origin": {"source": origin, "method": "ground line = bottom edge of the lowest opaque boot-sole row; x = mean of the two feet's contact-zone centres (4 px band above each boot's lowest row)",
                             "feet": feet},
        "ground_line": {"y_source": ground_y, "y_character": 0.0},
        "character_bounds": {"source": sb, "character": [sb[0] - origin[0], sb[1] - origin[1], sb[2] - origin[0], sb[3] - origin[1]],
                             "silhouette_height_px": sb[3] - sb[1], "height_above_ground_px": ground_y - sb[1],
                             "excludes": "detached alpha-noise pixels (stray mask from Module 01)"},
        "default_scale": 1.0,
        "visual_height_reference": "height_above_ground_px: set_visual_height(h) scales uniformly so the silhouette from the ground line to the top of the head is h px",
        "sprite_convention": {"centered": False, "offset": [0, 0], "position": "texture top-left in character_local space",
                              "group_rest_transform": "identity for every group (no source_offset is ever added twice)"},
        "render": {"z_as_relative": True, "groups_z_index": 0,
                   "rule": "each Sprite2D z_index = its layer index; every intermediate Node2D keeps z_index 0, so effective z = character root z + layer index regardless of grouping",
                   "texture_filter": "linear_with_mipmaps", "import": {"compress/mode": "lossless", "mipmaps/generate": True,
                                                                         "process/fix_alpha_border": True, "process/premult_alpha": False}},
        "layer_order": layer_order,
        "layer_order_source": "Module 02.1 idle_assembly_composite_v2.png: assembly_preview.load_completed() sorts parts by suggested_z_index ascending and alpha-composites in that order",
        "groups": GROUPS,
        "parts": parts,
        "joint_hints": joint_hints,
        "technical_debt": debt,
        "validation_errors": errors,
    }
    out = args.out or (base / "metadata" / "character_definition.json")
    (base / "metadata" / "technical_debt.json").write_text(json.dumps(debt, indent=2, ensure_ascii=False))
    out.write_text(json.dumps(definition, indent=2, ensure_ascii=False))
    (base / "metadata" / "layer_order.json").write_text(json.dumps({"layer_order": layer_order,
                                                                    "source": definition["layer_order_source"]}, indent=2))
    print(f"origin (source px) = ({origin[0]:.2f}, {origin[1]:.2f}) | layer order = {layer_order}")
    if errors:
        print("ERRORS:", errors)
        return 2
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
