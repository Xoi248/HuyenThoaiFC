#!/usr/bin/env python3
"""Module 03 — data-level validation of character_definition.json (independent of Godot).

Runs tests 01-06 and 11 against the definition and a reference assembler that follows EXACTLY the Godot
convention (Sprite2D centered=false at transform.position in character space, groups at identity, draw in
ascending z_index). The reference render must equal Module 02.1 idle_assembly_composite_v2.png.

    python tools/character_factory/character_assembly/validate_definition.py --definition assets/characters/base/metadata/character_definition.json
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parents[2]
REQUIRED_TOP = ["schema_version", "character_id", "body_base_id", "facing_direction", "view_angle", "source_image_size",
                "source_image_path", "character_origin", "ground_line", "character_bounds", "default_scale", "parts",
                "joint_hints", "technical_debt", "layer_order", "groups"]
REQUIRED_PART = ["id", "texture_path", "source_offset", "texture_size", "source_bounds", "z_index", "visible",
                 "parent_group", "transform"]
PART_IDS = {"head", "neck", "torso", "arm_near", "arm_far", "pelvis", "leg_near", "leg_far", "boot_near", "boot_far"}


def fs(res: str) -> Path:
    assert res.startswith("res://"), res
    return PROJECT / res[len("res://"):]


# ---- coordinate conversions (mirror of scripts/characters/coordinate_converter.gd) ----
def source_to_character(p, origin):
    return (p[0] - origin[0], p[1] - origin[1])


def character_to_source(p, origin):
    return (p[0] + origin[0], p[1] + origin[1])


def texture_to_source(p, offset):
    return (p[0] + offset[0], p[1] + offset[1])


def source_to_texture(p, offset):
    return (p[0] - offset[0], p[1] - offset[1])


def texture_to_character(p, offset, origin):
    return source_to_character(texture_to_source(p, offset), origin)


def reference_assembly(d: dict, scale: float = 1.0) -> tuple[np.ndarray, tuple[float, float]]:
    """Composite exactly as BaseCharacter would draw it, back into source space (scale 1) for comparison."""
    W, H = d["source_image_size"]
    ox, oy = d["character_origin"]["source"]
    canvas = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    for p in sorted(d["parts"], key=lambda q: q["z_index"]):
        if not p["visible"]:
            continue
        cx, cy = p["transform"]["position"]
        sx, sy = character_to_source((cx, cy), (ox, oy))
        assert abs(sx - round(sx)) < 1e-6 and abs(sy - round(sy)) < 1e-6, "texture top-left must land on the source pixel grid"
        layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        layer.paste(Image.open(fs(p["texture_path"])).convert("RGBA"), (int(round(sx)), int(round(sy))))
        canvas = Image.alpha_composite(canvas, layer)
    return np.array(canvas), (ox, oy)


def run(defn: Path, composite_ref: Path | None) -> dict:
    d = json.loads(defn.read_text())
    results = []

    def rec(tid, name, ok, details=None):
        results.append({"id": tid, "test": name, "status": "PASS" if ok else "FAIL", "details": details})
        print(f"[{'PASS' if ok else 'FAIL'}] {tid} {name}" + ("" if ok else f"  {details}"))

    # 01 definition
    miss = [k for k in REQUIRED_TOP if k not in d]
    pmiss = {p.get("id", "?"): [k for k in REQUIRED_PART if k not in p] for p in d.get("parts", [])}
    pmiss = {k: v for k, v in pmiss.items() if v}
    ids = [p["id"] for p in d.get("parts", [])]
    dup = sorted({i for i in ids if ids.count(i) > 1})
    abs_paths = [p["texture_path"] for p in d["parts"] if not p["texture_path"].startswith("res://")]
    rec("T01", "Definition validation", not miss and not pmiss and not dup and set(ids) == PART_IDS and not abs_paths,
        {"missing": miss, "part_missing": pmiss, "duplicates": dup, "ids": ids, "non_res_paths": abs_paths})
    # 02 textures exist
    missing_tex = [p["texture_path"] for p in d["parts"] if not fs(p["texture_path"]).is_file()]
    rec("T02", "Texture existence (10 PNG)", not missing_tex and len(d["parts"]) == 10, missing_tex or None)
    # 03 dimensions + real alpha
    dims = {}
    for p in d["parts"]:
        with Image.open(fs(p["texture_path"])) as im:
            if list(im.size) != p["texture_size"] or im.mode != "RGBA":
                dims[p["id"]] = {"png": list(im.size), "mode": im.mode, "meta": p["texture_size"]}
    rec("T03", "Texture dimensions match metadata (RGBA)", not dims, dims or None)
    # 04 coordinate conversions round trip
    rng = np.random.default_rng(7)
    origin = tuple(d["character_origin"]["source"])
    worst = 0.0
    for p in d["parts"]:
        off = tuple(p["source_offset"])
        for _ in range(200):
            t = tuple(rng.uniform(-50, 1300, 2))
            s = texture_to_source(t, off)
            c = source_to_character(s, origin)
            back = source_to_texture(character_to_source(c, origin), off)
            worst = max(worst, abs(back[0] - t[0]), abs(back[1] - t[1]))
            c2 = texture_to_character(t, off, origin)
            worst = max(worst, abs(c2[0] - c[0]), abs(c2[1] - c[1]))
        # rest position in character space = texture origin converted
        tp = texture_to_character((0.0, 0.0), off, origin)
        worst = max(worst, abs(tp[0] - p["transform"]["position"][0]), abs(tp[1] - p["transform"]["position"][1]))
    rec("T04", "Coordinate conversion round trip (no early rounding)", worst < 1e-9, {"max_abs_error": worst})
    # 05 assembly position: reference assembly == Module 02.1 Actual Layer Composite V2
    ref, _ = reference_assembly(d)
    det = {}
    if composite_ref and composite_ref.is_file():
        comp = np.array(Image.open(composite_ref).convert("RGBA"))
        diff = np.any(ref != comp, axis=2)
        det = {"pixels_different": int(diff.sum()), "max_abs": int(np.abs(ref.astype(int) - comp.astype(int)).max())}
        ok5 = det["pixels_different"] == 0
    else:
        ok5 = False
        det = {"error": "idle_assembly_composite_v2.png not found"}
    rec("T05", "Assembly position (reference assembly from definition == composite V2)", ok5, det)
    # 06 layer order
    want = d["layer_order"]
    by_z = [p["id"] for p in sorted(d["parts"], key=lambda q: q["z_index"])]
    zs = [p["z_index"] for p in d["parts"]]
    rec("T06", "Layer order (unique z, matches composite order)", by_z == want and len(set(zs)) == len(zs),
        {"layer_order": want, "by_z": by_z})
    # 11 gameplay scaling: uniform scale, height above ground = target, origin fixed
    hb = d["character_bounds"]["height_above_ground_px"]
    errs = []
    for target in (64, 96, 128, 192, 256):
        s = target / hb
        top = d["character_bounds"]["character"][1] * s
        errs.append(abs(-top - target))
        b = d["parts"][0]
        w0, h0 = b["texture_size"]
        if abs((w0 * s) / (h0 * s) - w0 / h0) > 1e-12:
            errs.append(1.0)
    rec("T11", "Gameplay scaling (uniform, silhouette height above ground = target)", max(errs) < 1e-6, {"max_error_px": max(errs)})
    # origin sanity
    feet = d["character_origin"]["feet"]
    gx = d["character_origin"]["source"][0]
    ok_o = min(f["contact_x_mean"] for f in feet.values()) < gx < max(f["contact_x_mean"] for f in feet.values()) \
        and d["ground_line"]["y_source"] == max(f["lowest_row"] for f in feet.values()) + 1
    rec("T-origin", "Character origin between the feet on the ground line", ok_o, d["character_origin"]["source"])
    return {"definition": str(defn), "results": results, "passed": all(r["status"] == "PASS" for r in results)}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--definition", type=Path, required=True)
    ap.add_argument("--composite", type=Path, default=None)
    ap.add_argument("--out", type=Path, default=None)
    a = ap.parse_args(argv)
    comp = a.composite or a.definition.parent.parent / "debug" / "reconstruction_v2" / "idle_assembly_composite_v2.png"
    rep = run(a.definition, comp)
    if a.out:
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_text(json.dumps(rep, indent=2))
    return 0 if rep["passed"] else 2


if __name__ == "__main__":
    sys.exit(main())
