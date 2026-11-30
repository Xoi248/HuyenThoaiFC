#!/usr/bin/env python3
"""S23 — compare the rigged rest render (Godot) with Module 03.1's godot_idle_render.png (Godot).
Both images come from Godot transparent viewports, so both store premultiplied RGB: same convention, compared directly.
Also reports the rigged render vs the Python composite (premultiplied-aware) for reference."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "character_assembly"))
import validate_render as vr  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rig", type=Path, default=Path("tests/auto_skeleton/results/skeleton_idle_render.png"))
    ap.add_argument("--module03", type=Path, default=Path("tests/character_assembly/results/godot_idle_render.png"))
    ap.add_argument("--composite", type=Path, default=Path("assets/characters/base/debug/reconstruction_v2/idle_assembly_composite_v2.png"))
    ap.add_argument("--out-dir", type=Path, default=Path("tests/auto_skeleton/results"))
    a = ap.parse_args()
    rep = a.out_dir / "skeleton_render_validation.json"
    missing = [str(p) for p in (a.rig, a.module03) if not p.is_file()]
    if missing:
        res = {"status": "NOT_TESTED", "reason": f"missing {missing}"}
        rep.write_text(json.dumps(res, indent=2))
        print(json.dumps(res))
        return 2
    rig, m03 = vr.load_rgba(a.rig), vr.load_rgba(a.module03)
    res = vr.compare(rig, m03)          # same (premultiplied) storage on both sides
    d = np.abs(rig - m03)
    res["pixel_identical"] = bool((d == 0).all())
    res["changed_pixels_any_channel"] = int((d.max(axis=2) > 0).sum())
    res["changed_pixels_gt1"] = int((d.max(axis=2) > 1).sum())
    res["changed_opaque_pixels_gt2"] = int(((d[..., :3].max(axis=2) > 2) & (m03[..., 3] == 255)).sum())
    res["alpha_convention"] = "both Godot transparent-viewport renders (premultiplied RGB) -> compared directly"
    ref = vr.load_rgba(a.composite)
    vs_py = vr.compare(rig, ref)
    res["vs_python_composite"] = {k: vs_py[k] for k in ("status", "position", "silhouette", "opaque", "aa_edge", "bounding_box", "ground_contact")}
    keys_ok = res["position"]["best_shift_px"] == [0, 0] and res["silhouette"]["iou"] == 1.0 and res["ground_contact"]["lowest_row_diff"] == 0 \
        and res["changed_opaque_pixels_gt2"] == 0
    res["status"] = "PASS" if keys_ok and res["status"] == "PASS" else "FAIL"
    # images: side by side (module 03 | rigged) on checker; difference x8 (red = silhouette change)
    h, w = m03.shape[:2]
    bg = vr.checker(h, w)
    l, r = vr.over(m03, bg, premult=True), vr.over(rig, bg, premult=True)
    gap = np.full((h, 12, 3), 255.0)
    Image.fromarray(np.concatenate([l, gap, r], axis=1).astype(np.uint8)).save(a.out_dir / "skeleton_vs_module03_comparison.png")
    diff = np.clip(np.abs(r - l).max(axis=2) * 8, 0, 255)
    img = np.dstack([diff, diff, diff])
    img[(rig[..., 3] >= 128) ^ (m03[..., 3] >= 128)] = [255, 0, 0]
    Image.fromarray(img.astype(np.uint8)).save(a.out_dir / "skeleton_idle_difference.png")
    res["images"] = ["skeleton_vs_module03_comparison.png", "skeleton_idle_difference.png"]
    rep.write_text(json.dumps(res, indent=2, ensure_ascii=False))
    print(json.dumps({k: res[k] for k in ("status", "pixel_identical", "changed_pixels_any_channel", "changed_pixels_gt1", "changed_opaque_pixels_gt2")}))
    print("position", res["position"], "iou", res["silhouette"]["iou"], "ground", res["ground_contact"]["lowest_row_diff"], "bbox", res["bounding_box"]["diff"])
    return 0 if res["status"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
