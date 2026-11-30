#!/usr/bin/env python3
"""Test 12 — compare Godot's real render (godot_idle_render.png) with the Python composite V2.

Differences are split into categories so a failure says *why*:
  position    best integer shift of the alpha mask (search +-4 px) != (0,0)
  silhouette  alpha>=128 mask mismatch at the best shift
  opaque      RGB difference where both are fully opaque (2 px away from any edge)
  aa_edge     alpha difference on the anti-aliased rim (0 < alpha < 255 in either image)
  blending    on semi-transparent pixels: is Godot's RGB closer to straight or to premultiplied colour?
              (transparent viewports in Godot store RGB*alpha for blended pixels)
  import      opaque colour drift with a global bias (e.g. sRGB/linear or lossy import) -> mean signed diff

If the Godot render does not exist the result is NOT_TESTED (exit code 2) — nothing is fabricated.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

THRESH = {"silhouette_mismatch_px": 50, "opaque_max_abs": 3, "opaque_mean_abs": 0.25, "aa_alpha_p99": 24}


def load_rgba(p: Path) -> np.ndarray:
    return np.asarray(Image.open(p).convert("RGBA")).astype(np.float64)


def shift(a: np.ndarray, dx: int, dy: int) -> np.ndarray:
    out = np.zeros_like(a)
    h, w = a.shape[:2]
    ys, yd = (slice(0, h - dy), slice(dy, h)) if dy >= 0 else (slice(-dy, h), slice(0, h + dy))
    xs, xd = (slice(0, w - dx), slice(dx, w)) if dx >= 0 else (slice(-dx, w), slice(0, w + dx))
    out[yd, xd] = a[ys, xs]
    return out


def checker(h: int, w: int, s: int = 16) -> np.ndarray:
    yy, xx = np.mgrid[0:h, 0:w]
    v = np.where(((yy // s) + (xx // s)) % 2 == 0, 205.0, 140.0)
    return np.dstack([v, v, v])


def over(img: np.ndarray, bg: np.ndarray, premult: bool = False) -> np.ndarray:
    a = img[..., 3:4] / 255.0
    rgb = img[..., :3] if premult else img[..., :3] * a
    return np.clip(rgb + bg * (1 - a), 0, 255)


def compare(godot: np.ndarray, ref: np.ndarray) -> dict:
    res: dict = {"size_godot": list(godot.shape[1::-1]), "size_reference": list(ref.shape[1::-1])}
    if godot.shape != ref.shape:
        res["status"] = "FAIL"
        res["reason"] = "size mismatch"
        return res
    mg, mr = godot[..., 3] >= 128, ref[..., 3] >= 128
    best = (0, 0, int((mg ^ mr).sum()))
    for dy in range(-4, 5):
        for dx in range(-4, 5):
            n = int((shift(mg.astype(np.uint8), dx, dy).astype(bool) ^ mr).sum())
            if n < best[2]:
                best = (dx, dy, n)
    res["position"] = {"best_shift_px": [best[0], best[1]], "mismatch_at_zero": int((mg ^ mr).sum()),
                       "mismatch_at_best": best[2], "ok": best[0] == 0 and best[1] == 0}
    sil = mg ^ mr
    res["silhouette"] = {"mismatch_px": int(sil.sum()), "godot_only": int((mg & ~mr).sum()),
                         "reference_only": int((mr & ~mg).sum()),
                         "ok": int(sil.sum()) <= THRESH["silhouette_mismatch_px"]}
    full = (godot[..., 3] == 255) & (ref[..., 3] == 255)
    core = ndimage.binary_erosion(full, iterations=2)
    d = godot[..., :3][core] - ref[..., :3][core]
    res["opaque"] = {"pixels": int(core.sum()), "max_abs": float(np.abs(d).max()) if d.size else 0.0,
                     "mean_abs": float(np.abs(d).mean()) if d.size else 0.0,
                     "mean_signed_rgb": [float(v) for v in d.mean(axis=0)] if d.size else [0, 0, 0]}
    res["opaque"]["ok"] = res["opaque"]["max_abs"] <= THRESH["opaque_max_abs"] and res["opaque"]["mean_abs"] <= THRESH["opaque_mean_abs"]
    res["import"] = {"global_bias_rgb": res["opaque"]["mean_signed_rgb"],
                     "ok": max(abs(v) for v in res["opaque"]["mean_signed_rgb"]) < 1.0,
                     "hint": "a global bias points to colour-space / lossy import, not placement"}
    rim = ((godot[..., 3] > 0) & (godot[..., 3] < 255)) | ((ref[..., 3] > 0) & (ref[..., 3] < 255))
    da = np.abs(godot[..., 3] - ref[..., 3])[rim]
    res["aa_edge"] = {"pixels": int(rim.sum()), "alpha_mean_abs": float(da.mean()) if da.size else 0.0,
                      "alpha_p99": float(np.percentile(da, 99)) if da.size else 0.0}
    res["aa_edge"]["ok"] = res["aa_edge"]["alpha_p99"] <= THRESH["aa_alpha_p99"]
    semi = (ref[..., 3] > 16) & (ref[..., 3] < 240) & (godot[..., 3] > 16)
    if semi.sum():
        g = godot[..., :3][semi]
        straight = np.abs(g - ref[..., :3][semi]).mean()
        prem = np.abs(g - ref[..., :3][semi] * (ref[..., 3][semi, None] / 255.0)).mean()
        res["blending"] = {"pixels": int(semi.sum()), "mae_vs_straight": float(straight), "mae_vs_premultiplied": float(prem),
                           "godot_output_looks": "premultiplied" if prem < straight else "straight"}
    else:
        res["blending"] = {"pixels": 0}
    # visual equality on a background: the thing a player actually sees
    bg = checker(*ref.shape[:2])
    prem_out = res["blending"].get("godot_output_looks") == "premultiplied"
    vis = np.abs(over(godot, bg, premult=prem_out) - over(ref, bg))
    res["visual_on_checker"] = {"max_abs": float(vis.max()), "mean_abs": float(vis.mean()),
                                "p999": float(np.percentile(vis, 99.9))}
    # global metrics requested by Module 03.1
    inter, union = int((mg & mr).sum()), int((mg | mr).sum())
    res["silhouette"]["iou"] = inter / union if union else 1.0

    def bbox(m: np.ndarray) -> list[int]:
        ys, xs = np.nonzero(m)
        return [int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1] if xs.size else [0, 0, 0, 0]

    bg_, br_ = bbox(mg), bbox(mr)
    res["bounding_box"] = {"godot": bg_, "reference": br_, "diff": [g - r for g, r in zip(bg_, br_)]}

    def ground(m: np.ndarray) -> dict:
        ys, xs = np.nonzero(m)
        if not ys.size:
            return {"lowest_row": None}
        low = int(ys.max())
        band = m[max(0, low - 3):low + 1]
        bx = np.nonzero(band.any(axis=0))[0]
        return {"lowest_row": low, "contact_x_min": int(bx.min()), "contact_x_max": int(bx.max())}

    gg, gr = ground(mg), ground(mr)
    res["ground_contact"] = {"godot": gg, "reference": gr,
                             "lowest_row_diff": (gg["lowest_row"] - gr["lowest_row"]) if gg["lowest_row"] is not None else None}
    diff_all = np.abs(godot - ref)
    res["global"] = {"alpha_mae": float(diff_all[..., 3].mean()), "alpha_max": float(diff_all[..., 3].max()),
                     "rgb_mae_where_either_visible": float(diff_all[..., :3][(godot[..., 3] > 0) | (ref[..., 3] > 0)].mean()),
                     "max_channel_diff": float(diff_all.max()),
                     "note": "RGB over semi-transparent pixels is dominated by straight-vs-premultiplied storage; see 'blending'"}
    keys = ["position", "silhouette", "opaque", "aa_edge"]
    res["status"] = "PASS" if all(res[k]["ok"] for k in keys) else "FAIL"
    return res


def write_images(godot: np.ndarray, ref: np.ndarray, res: dict, out_dir: Path) -> list[str]:
    h, w = ref.shape[:2]
    bg = checker(h, w)
    prem = res.get("blending", {}).get("godot_output_looks") == "premultiplied"
    a = over(ref, bg)
    b = over(godot, bg, premult=prem)
    gap = np.full((h, 12, 3), 255.0)
    Image.fromarray(np.concatenate([a, gap, b], axis=1).astype(np.uint8)).save(out_dir / "godot_vs_python_comparison.png")
    # difference: grey = visual diff x4, red = silhouette mismatch, blue = AA alpha diff > 24
    diff = np.clip(np.abs(b - a).max(axis=2) * 4, 0, 255)
    img = np.dstack([diff, diff, diff])
    sil = (godot[..., 3] >= 128) ^ (ref[..., 3] >= 128)
    aa = (np.abs(godot[..., 3] - ref[..., 3]) > 24) & ~sil
    img[sil] = [255, 0, 0]
    img[aa] = [40, 120, 255]
    Image.fromarray(img.astype(np.uint8)).save(out_dir / "godot_render_difference.png")
    return ["godot_vs_python_comparison.png", "godot_render_difference.png"]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--godot", type=Path, default=Path("tests/character_assembly/results/godot_idle_render.png"))
    ap.add_argument("--reference", type=Path, default=Path("assets/characters/base/debug/reconstruction_v2/idle_assembly_composite_v2.png"))
    ap.add_argument("--out-dir", type=Path, default=Path("assets/characters/base/debug/character_assembly"))
    ap.add_argument("--report", type=Path, default=None)
    args = ap.parse_args()
    args.out_dir.mkdir(parents=True, exist_ok=True)
    report = args.report or args.out_dir / "render_validation.json"
    if not args.godot.is_file():
        res = {"status": "NOT_TESTED", "reason": f"{args.godot} not found — run tests/character_assembly/render_validation.gd in Godot first"}
        report.write_text(json.dumps(res, indent=2, ensure_ascii=False))
        print(json.dumps(res, ensure_ascii=False))
        return 2
    godot, ref = load_rgba(args.godot), load_rgba(args.reference)
    res = compare(godot, ref)
    res["godot_render"] = str(args.godot)
    res["reference"] = str(args.reference)
    if res.get("reason") != "size mismatch":
        res["images"] = write_images(godot, ref, res, args.out_dir)
    report.write_text(json.dumps(res, indent=2, ensure_ascii=False))
    print(json.dumps({k: (v if not isinstance(v, dict) else {kk: vv for kk, vv in v.items() if kk in ("ok", "status", "best_shift_px", "mismatch_px", "max_abs", "alpha_p99", "godot_output_looks")}) for k, v in res.items()}, ensure_ascii=False, indent=1))
    return 0 if res["status"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
