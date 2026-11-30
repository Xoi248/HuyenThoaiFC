#!/usr/bin/env python3
"""Analyse the Godot renders of tests/character_assembly/overlap_test.gd (TD-09). Python only compares.

For every case and mode the expected owner of a pixel is the front-most character whose solo silhouette covers it
(front = larger ground Y; equal Y -> higher index). Any overlap pixel whose ID-pass colour is another character
is an interleaving violation. "sorted" (CharacterDepthSorter) must have 0; "naive" is the TD-09 baseline.

Outputs (in --out-dir): character_overlap_test.png, character_depth_sort_test.gif, overlap_validation.json
Missing renders -> NOT_TESTED (exit 2).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ID_RGB = np.array([[255, 0, 0], [0, 255, 0], [0, 0, 255]])


def rgba(p: Path) -> np.ndarray:
    return np.asarray(Image.open(p).convert("RGBA"))


def owner_map(img: np.ndarray, n: int) -> np.ndarray:
    out = np.full(img.shape[:2], -1, np.int16)
    vis = img[..., 3] > 0
    for i in range(n):
        out[vis & np.all(np.abs(img[..., :3].astype(int) - ID_RGB[i]) < 40, axis=2)] = i
    return out


def analyse(src: Path, tag: str, info: dict) -> dict:
    n = len(info["positions"])
    ys = [p[1] for p in info["positions"]]
    front_to_back = sorted(range(n), key=lambda i: (ys[i], i), reverse=True)
    solos = [rgba(src / f"{tag}_solo{i}.png")[..., 3] > 0 for i in range(n)]
    expected = np.full(solos[0].shape, -1, np.int16)
    for i in reversed(front_to_back):          # paint back to front
        expected[solos[i]] = i
    actual = owner_map(rgba(src / f"{tag}_id.png"), n)
    covered = np.sum(solos, axis=0)
    overlap = covered >= 2
    viol = overlap & (actual != expected)
    return {"characters": n, "front_to_back": front_to_back, "overlap_px": int(overlap.sum()),
            "violation_px": int(viol.sum()), "violation_ratio": float(viol.sum() / max(1, overlap.sum())),
            "silhouette_px_mismatch_outside_overlap": int(((covered == 1) & (actual != expected)).sum()),
            "_viol": viol}


def label(img: Image.Image, text: str) -> Image.Image:
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, 8 + 7 * len(text), 16], fill=(0, 0, 0))
    d.text((4, 2), text, fill=(255, 255, 255))
    return img


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", type=Path, default=Path("tests/character_assembly/results/overlap"))
    ap.add_argument("--out-dir", type=Path, default=Path("tests/character_assembly/results"))
    a = ap.parse_args()
    man_p = a.src / "overlap_manifest.json"
    if not man_p.is_file():
        res = {"status": "NOT_TESTED", "reason": f"{man_p} missing — run tests/character_assembly/overlap_test.gd in Godot"}
        (a.out_dir / "overlap_validation.json").write_text(json.dumps(res, indent=2))
        print(json.dumps(res))
        return 2
    man = json.loads(man_p.read_text())
    results, viol_maps = {}, {}
    for tag, info in man["cases"].items():
        r = analyse(a.src, "case_" + tag if not tag.startswith("case_") else tag, info)
        viol_maps[tag] = r.pop("_viol")
        results[tag] = r

    def agg(prefix: str) -> dict:
        sel = {k: v for k, v in results.items() if k.startswith(prefix)}
        return {"renders": len(sel), "overlap_px": sum(v["overlap_px"] for v in sel.values()),
                "violation_px": sum(v["violation_px"] for v in sel.values()),
                "renders_with_violation": [k for k, v in sel.items() if v["violation_px"] > 0]}

    summary = {}
    for case in "ABCD":
        for mode in ("naive", "sorted"):
            pre = f"case_C_{mode}" if case == "C" else f"{case}_{mode}"
            summary[f"{case}_{mode}"] = agg(pre)
    sorted_ok = all(summary[f"{c}_sorted"]["violation_px"] == 0 and summary[f"{c}_sorted"]["overlap_px"] > 0 for c in "ABCD")
    status = "PASS" if sorted_ok else "FAIL"

    # character_overlap_test.png: rows A,B,C(middle frame),D ; cols naive colour | naive violations | sorted colour | sorted violations
    tiles = []
    for case, tag_tpl in [("A", "{m}"), ("B", "{m}"), ("C", "C_{m}_f12"), ("D", "{m}")]:
        row = []
        for m in ("naive", "sorted"):
            tag = f"{case}_{m}" if case != "C" else f"case_C_{m}_f12"
            file_tag = tag if tag.startswith("case_") else "case_" + tag
            col = Image.open(a.src / f"{file_tag}_color.png").convert("RGB")
            vis = np.asarray(col).copy()
            vm = viol_maps[tag]
            vis[vm] = [255, 0, 255]
            row += [label(col, f"{case} {m}"), label(Image.fromarray(vis), f"{case} {m}: {int(vm.sum())} px sai thu tu")]
        tiles.append(row)
    w, h = tiles[0][0].size
    sheet = Image.new("RGB", (w * 4 + 30, h * 4 + 30), (255, 255, 255))
    for r, row in enumerate(tiles):
        for c, t in enumerate(row):
            sheet.paste(t, (c * (w + 10), r * (h + 10)))
    sheet.save(a.out_dir / "character_overlap_test.png")

    # character_depth_sort_test.gif: case C, naive | sorted side by side, 24 frames
    frames = []
    nC = sum(1 for k in man["cases"] if k.startswith("case_C_sorted_f"))
    for f in range(nC):
        l = Image.open(a.src / f"case_C_naive_f{f:02d}_color.png").convert("RGB")
        r = Image.open(a.src / f"case_C_sorted_f{f:02d}_color.png").convert("RGB")
        fr = Image.new("RGB", (l.width * 2 + 10, l.height), (255, 255, 255))
        fr.paste(label(l, "naive (TD-09)"), (0, 0))
        fr.paste(label(r, "CharacterDepthSorter"), (l.width + 10, 0))
        frames.append(fr)
    if frames:
        pal = frames[len(frames) // 2].quantize(255)
        q = [fr.quantize(palette=pal, dither=Image.Dither.NONE) for fr in frames]
        q[0].save(a.out_dir / "character_depth_sort_test.gif", save_all=True, append_images=q[1:],
                  duration=120, loop=0, optimize=False, disposal=2)
        n_frames = Image.open(a.out_dir / "character_depth_sort_test.gif").n_frames
    else:
        n_frames = 0

    out = {"status": status, "criterion": "sorted mode: 0 interleaving pixels in every overlap render of A-D",
           "summary": summary, "per_render": results, "gif_frames_reopened": n_frames,
           "godot_version": man.get("godot_version"), "adapter": man.get("adapter"),
           "images": ["character_overlap_test.png", "character_depth_sort_test.gif", "overlap/case_C_sorted_fXX_color.png (PNG sequence)"]}
    (a.out_dir / "overlap_validation.json").write_text(json.dumps(out, indent=2, ensure_ascii=False))
    print(json.dumps({"status": status, "summary": summary}, indent=1))
    return 0 if status == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
