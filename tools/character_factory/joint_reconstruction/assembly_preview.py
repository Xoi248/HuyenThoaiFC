"""Section 11 — Idle assembly (modes A and B) and all reconstruction previews.

Everything is rebuilt from the files on disk + body_parts_completed.json, so the previews also
prove that the metadata is sufficient for Module 03.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from common import Module01, bbox_of


@dataclass
class LoadedPart:
    name: str
    z: int
    x: int
    y: int
    rgba: np.ndarray          # completed crop
    orig: np.ndarray          # original visible mask (crop coords)
    new: np.ndarray           # reconstruction mask (crop coords)


def load_completed(out_root: Path, meta_name: str = "body_parts_completed.json") -> tuple[dict[str, Any], list[LoadedPart]]:
    meta = json.loads((out_root / "metadata" / meta_name).read_text(encoding="utf-8"))
    parts = []
    for p in meta["parts"]:
        rgba = np.array(Image.open(out_root / p["completed_texture_path"]))
        orig = np.array(Image.open(out_root / p["original_visible_mask_path"])) > 0
        new = np.array(Image.open(out_root / p["reconstruction_mask_path"])) > 0
        x, y = p["completed_source_offset"]
        parts.append(LoadedPart(p["name"], p["suggested_z_index"], x, y, rgba, orig, new))
    parts.sort(key=lambda q: q.z)
    return meta, parts


def place(part: LoadedPart, h: int, w: int) -> np.ndarray:
    out = np.zeros((h, w, 4), np.uint8)
    ch, cw = part.rgba.shape[:2]
    out[part.y:part.y + ch, part.x:part.x + cw] = part.rgba
    return out


def place_mask(part: LoadedPart, m: np.ndarray, h: int, w: int) -> np.ndarray:
    out = np.zeros((h, w), bool)
    ch, cw = m.shape
    out[part.y:part.y + ch, part.x:part.x + cw] = m
    return out


def mode_a_protected(parts: list[LoadedPart], h: int, w: int) -> np.ndarray:
    """A: only original-visible pixels (Module 01 ownership) from the completed textures."""
    out = np.zeros((h, w, 4), np.uint8)
    for p in parts:
        full = place(p, h, w)
        m = place_mask(p, p.orig, h, w)
        out[m] = full[m]
    return out


def mode_b_composite(parts: list[LoadedPart], h: int, w: int, layers: dict[str, np.ndarray] | None = None) -> np.ndarray:
    """B: real layer composite of completed textures in z order (what the engine will draw)."""
    canvas = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    for p in parts:
        full = layers[p.name] if layers is not None else place(p, h, w)
        canvas = Image.alpha_composite(canvas, Image.fromarray(full))
    return np.array(canvas)


def analyse_composite(m01: Module01, comp: np.ndarray, parts: list[LoadedPart]) -> dict[str, Any]:
    src = m01.source
    vis = src[..., 3] > 0
    char = vis & ~m01.stray
    diff = np.abs(comp.astype(int) - src.astype(int))
    changed = np.any(diff > 0, axis=2) & char
    new_any = np.zeros(vis.shape, bool)
    for p in parts:
        new_any |= place_mask(p, p.new, *vis.shape)
    explained = changed & new_any & (src[..., 3] >= 240)
    unexplained = changed & ~explained
    sil_src = char
    sil_comp = comp[..., 3] > 0
    out = {
        "visible_pixels": int(char.sum()),
        "pixels_different": int(changed.sum()),
        "pixels_different_ratio": round(float(changed.sum() / max(1, char.sum())), 6),
        "max_channel_difference": int(diff[changed].max()) if changed.any() else 0,
        "mean_channel_difference_on_changed": round(float(diff[changed].mean()), 3) if changed.any() else 0.0,
        "rgb_max_difference": int(diff[..., :3][changed].max()) if changed.any() else 0,
        "alpha_max_difference": int(diff[..., 3][changed].max()) if changed.any() else 0,
        "explained_pixels": int(explained.sum()),
        "unexplained_pixels": int(unexplained.sum()),
        "unexplained_bbox": bbox_of(unexplained),
        "explanation": ("Every differing pixel is a reconstructed pixel lying under an original front-part pixel "
                        "whose source alpha is 240-254 (the base image is never fully opaque inside). The front "
                        "pixel lets 0.4-6% of the layer below through and the stacked alpha rises to 255; RGB moves "
                        "by at most a few levels. Not visible; disappears if the source interior alpha were 255."),
        "silhouette_added_pixels": int((sil_comp & ~sil_src & ~m01.stray).sum()),
        "silhouette_lost_pixels": int((sil_src & ~sil_comp).sum()),
    }
    return out


# ----------------------------------------------------------------- drawing helpers
def _font(size: int):
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def checker(w: int, h: int, s: int = 10) -> Image.Image:
    yy, xx = np.mgrid[0:h, 0:w]
    c = (((xx // s) + (yy // s)) % 2).astype(bool)
    return Image.fromarray(np.where(c[..., None], [205, 205, 205, 255], [238, 238, 238, 255]).astype(np.uint8))


def on_checker(rgba: np.ndarray) -> Image.Image:
    bg = checker(rgba.shape[1], rgba.shape[0])
    bg.alpha_composite(Image.fromarray(rgba))
    return bg


def mark_new(rgba: np.ndarray, new: np.ndarray, color=(0, 210, 0), amount=0.6) -> np.ndarray:
    out = rgba.copy()
    out[new, :3] = (out[new, :3] * (1 - amount) + np.array(color) * amount).astype(np.uint8)
    out[new, 3] = np.maximum(out[new, 3], 200)
    return out


def label(draw, xy, text, font):
    b = draw.textbbox(xy, text, font=font)
    draw.rectangle([b[0] - 3, b[1] - 2, b[2] + 3, b[3] + 2], fill=(0, 0, 0))
    draw.text(xy, text, font=font, fill=(255, 255, 255))


def parts_sheet(parts: list[LoadedPart], marked: bool, title: str) -> Image.Image:
    font = _font(16)
    order = ["head", "neck", "torso", "arm_near", "arm_far", "pelvis", "leg_near", "leg_far", "boot_near", "boot_far"]
    by = {p.name: p for p in parts}
    items = [by[n] for n in order]
    cols, pad, top = 5, 30, 34
    cw = max(p.rgba.shape[1] for p in items) + pad
    rows = [items[:5], items[5:]]
    rh = [max(p.rgba.shape[0] for p in r) + pad + top for r in rows]
    sheet = checker(cw * cols, sum(rh) + 40)
    d = ImageDraw.Draw(sheet)
    label(d, (10, 8), title, font)
    y = 40
    for r, hh in zip(rows, rh):
        for i, p in enumerate(r):
            img = mark_new(p.rgba, p.new) if marked else p.rgba
            sheet.alpha_composite(Image.fromarray(img), (i * cw + (cw - img.shape[1]) // 2, y + top))
            label(d, (i * cw + 8, y + 6), f"{p.name} {img.shape[1]}x{img.shape[0]} +{int(p.new.sum())}px", font)
        y += hh
    return sheet


def before_after(m01: Module01, parts: list[LoadedPart], focus: list[dict[str, Any]], tile: int = 300) -> Image.Image:
    """Focus crops: Module 01 raw | completed (new pixels marked) | completed, for each region."""
    h, w = m01.h, m01.w
    font = _font(15)
    by = {p.name: p for p in parts}
    rows = []
    for f in focus:
        p = by[f["part"]]
        full = place(p, h, w)
        newm = place_mask(p, p.new, h, w)
        raw = full.copy(); raw[newm] = 0
        x0, y0, x1, y1 = f["box"]
        sc = tile / max(x1 - x0, y1 - y0)
        size = (int((x1 - x0) * sc), int((y1 - y0) * sc))
        ims = []
        for arr in (raw, mark_new(full, newm), full):
            ims.append(on_checker(arr[y0:y1, x0:x1]).resize(size, Image.NEAREST))
        row = Image.new("RGB", (size[0] * 3 + 40, size[1] + 30), (255, 255, 255))
        for i, im in enumerate(ims):
            row.paste(im, (i * (size[0] + 20), 30))
        d = ImageDraw.Draw(row)
        d.text((4, 6), f"{f['title']}  -  Module 01 raw | reconstructed (green) | completed", font=font, fill=(0, 0, 0))
        rows.append(row)
    W = max(r.width for r in rows)
    sheet = Image.new("RGB", (W, sum(r.height + 10 for r in rows)), (255, 255, 255))
    y = 0
    for r in rows:
        sheet.paste(r, (0, y)); y += r.height + 10
    return sheet
