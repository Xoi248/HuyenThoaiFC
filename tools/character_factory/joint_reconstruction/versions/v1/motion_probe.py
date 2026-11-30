"""Section 12 — Motion probe: rigid rotations / translations around rough joint pivots.

Not animation. Each probe transforms the listed parts (children move with their parent, e.g. the
boot with the leg), composites ALL parts in z order and looks for gaps near the joint:
  gap = (closing(A, r) | fill_holes(A)) & ~A inside the joint zone, minus what is already a
  concavity in the Idle composite (A = composite alpha >= 128).
The same probe is run on the Module 01 raw parts as a baseline, so the effect of the
reconstruction is measured, not assumed.
"""
from __future__ import annotations

from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as ndi

from assembly_preview import LoadedPart, _font, checker, mode_b_composite, place
from common import Module01, joint


def _transform(rgba: np.ndarray, M: np.ndarray) -> np.ndarray:
    a = rgba[..., 3:4].astype(np.float32) / 255
    pm = np.concatenate([rgba[..., :3].astype(np.float32) * a, a * 255], axis=2)
    h, w = rgba.shape[:2]
    out = cv2.warpAffine(pm, M, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0)
    al = out[..., 3:4] / 255
    rgb = np.where(al > 1e-4, out[..., :3] / np.maximum(al, 1e-4), 0)
    return np.clip(np.concatenate([rgb, out[..., 3:4]], axis=2), 0, 255).round().astype(np.uint8)


def pivots(m01: Module01, cfg: dict[str, Any]) -> dict[str, dict[str, Any]]:
    out = {}
    for pr in cfg["motion_probe"]["probes"]:
        if "translate_ratio_of_height" in pr:
            continue
        if "pivot_override_norm" in pr:
            c = m01.npx(pr["pivot_override_norm"])
            width = joint(m01, pr["joint"])["boundary_length_px"]
        elif "seam_cut" in pr:
            pts = np.array(m01.seam_cuts[pr["seam_cut"]], float)
            c = pts.mean(0)
            width = float(np.linalg.norm(pts[-1] - pts[0]))
        else:
            j = joint(m01, pr["joint"])
            c = np.array(j["boundary_centroid"], float)
            width = j["boundary_length_px"]
        shift = np.array(pr.get("pivot_shift", [0, 0]), float) * width
        piv = c + shift
        key = pr.get("joint") or pr.get("seam_cut")
        out[pr["name"]] = {"pivot": [round(float(piv[0]), 1), round(float(piv[1]), 1)], "joint_width_px": round(float(width), 1),
                           "joint": key}
    return out


def _gap(A: np.ndarray, zone: np.ndarray, r: int, max_hole: int = 150) -> np.ndarray:
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
    closed = cv2.morphologyEx(A.astype(np.uint8), cv2.MORPH_CLOSE, k).astype(bool)
    # small enclosed holes only: large enclosed background (e.g. between two legs that touch when
    # rotated) is not a joint gap
    holes = ndi.binary_fill_holes(A) & ~A
    lab, n = ndi.label(holes)
    if n:
        sizes = ndi.sum(holes, lab, range(1, n + 1))
        holes = np.isin(lab, np.nonzero(sizes <= max_hole)[0] + 1)
    return (closed | holes) & ~A & zone


def run(m01: Module01, cfg: dict[str, Any], completed: list[LoadedPart], raw: list[LoadedPart]):
    mp = cfg["motion_probe"]
    h, w = m01.h, m01.w
    r = max(1, int(round(m01.px(mp["gap_closing_radius_px"]))))
    mh = int(m01.px(mp.get("max_enclosed_hole_px", 150)) * m01.px(1))
    piv = pivots(m01, cfg)
    ys, xs = np.nonzero(m01.alpha > 0)
    char_h = float(ys.max() - ys.min())
    sets = {"completed": completed, "raw": raw}
    base = {k: {p.name: place(p, h, w) for p in v} for k, v in sets.items()}
    idle = {k: mode_b_composite(v, h, w, base[k]) for k, v in sets.items()}
    results, tiles = [], []
    for pr in mp["probes"]:
        if "translate_ratio_of_height" in pr:
            moves = [("dy", v * char_h) for v in pr["translate_ratio_of_height"]]
            ys2, xs2 = np.nonzero(m01.masks["torso"])
            zone = np.zeros((h, w), bool)
            zone[max(0, ys2.min() - 60):ys2.max() + 60, max(0, xs2.min() - 40):xs2.max() + 40] = True
            center = (float(xs2.mean()), float(ys2.mean()))
            R = 0.75 * max(xs2.max() - xs2.min(), ys2.max() - ys2.min())
        else:
            info = piv[pr["name"]]
            center = tuple(info["pivot"])
            R = max(m01.px(45), pr.get("zone_radius_ratio", mp["zone_radius_ratio"]) * info["joint_width_px"])
            yy, xx = np.mgrid[0:h, 0:w]
            zone = (xx - center[0]) ** 2 + (yy - center[1]) ** 2 <= R * R
            moves = [("rot", a) for a in pr["angles"]]
        idle_gap = {k: ndi.binary_dilation(_gap(idle[k][..., 3] >= 128, zone, r, mh), iterations=2) for k in sets}
        row = {"probe": pr["name"], "moving_parts": pr["move"], "center": [round(center[0], 1), round(center[1], 1)],
               "zone_radius_px": round(float(R), 1), "cases": []}
        tile_row = []
        for kind, v in moves:
            if kind == "rot":
                M = cv2.getRotationMatrix2D(center, -v, 1.0)   # positive = clockwise on screen
            else:
                M = np.float32([[1, 0, 0], [0, 1, v]])
            case = {"transform": f"rotate {v:+.0f} deg" if kind == "rot" else f"translate y {v:+.1f} px"}
            for k, parts in sets.items():
                layers = {n: (_transform(img, M) if n in pr["move"] else img) for n, img in base[k].items()}
                comp = mode_b_composite(parts, h, w, layers)
                A = comp[..., 3] >= 128
                gap = _gap(A, zone, r, mh) & ~idle_gap[k]
                case[f"{k}_gap_pixels"] = int(gap.sum())
                tile_row.append((k, case["transform"], comp, gap))
            row["cases"].append(case)
        sig = mp["max_gap_pixels_significant"]
        row["max_completed_gap_pixels"] = max(c["completed_gap_pixels"] for c in row["cases"])
        row["max_raw_gap_pixels"] = max(c["raw_gap_pixels"] for c in row["cases"])
        row["status"] = "PASS" if row["max_completed_gap_pixels"] <= sig else "NEEDS_REVIEW"
        if pr.get("informational"):
            row["status"] = "INFO"
            row["note"] = pr.get("note")
        results.append(row)
        tiles.append((pr["name"], center, R, tile_row))
    return results, _sheet(tiles), piv


def _sheet(tiles, tile: int = 210) -> Image.Image:
    font = _font(13)
    rows = []
    for name, c, R, trow in tiles:
        half = int(R * 1.25)
        x0, y0 = int(c[0] - half), int(c[1] - half)
        cells = []
        for kind, tr, comp, gap in trow:
            crop = np.zeros((2 * half, 2 * half, 4), np.uint8)
            H, W = comp.shape[:2]
            sx0, sy0, sx1, sy1 = max(0, x0), max(0, y0), min(W, x0 + 2 * half), min(H, y0 + 2 * half)
            crop[sy0 - y0:sy1 - y0, sx0 - x0:sx1 - x0] = comp[sy0:sy1, sx0:sx1]
            g = np.zeros(crop.shape[:2], bool)
            g[sy0 - y0:sy1 - y0, sx0 - x0:sx1 - x0] = gap[sy0:sy1, sx0:sx1]
            bg = checker(2 * half, 2 * half, 8)
            bg.alpha_composite(Image.fromarray(crop))
            arr = np.array(bg)
            arr[ndi.binary_dilation(g, iterations=1)] = (255, 0, 0, 255)
            im = Image.fromarray(arr).resize((tile, tile), Image.LANCZOS)
            d = ImageDraw.Draw(im)
            d.rectangle([0, 0, tile - 1, 16], fill=(0, 0, 0) if kind == "completed" else (120, 0, 0))
            d.text((3, 2), f"{'M02' if kind == 'completed' else 'M01 raw'} {tr} gap={int(g.sum())}", font=font, fill=(255, 255, 255))
            cells.append(im)
        row = Image.new("RGB", (len(cells) * (tile + 6) + 6, tile + 26), (255, 255, 255))
        ImageDraw.Draw(row).text((6, 4), name, font=_font(15), fill=(0, 0, 0))
        for i, im in enumerate(cells):
            row.paste(im, (6 + i * (tile + 6), 24))
        rows.append(row)
    W = max(r.width for r in rows)
    sheet = Image.new("RGB", (W, sum(r.height for r in rows)), (255, 255, 255))
    y = 0
    for r in rows:
        sheet.paste(r, (0, y)); y += r.height
    return sheet
