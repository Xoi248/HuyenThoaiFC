"""Step 6.7 — Preview Generation (debug images only; labels allowed here)."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage as ndi

from common import LOG, Profile
from image_analyzer import SourceImage
from mask_generator import Ownership
from reconstruction import Reconstruction
from region_detector import RegionResult

FOUR = ndi.generate_binary_structure(2, 1)


def _font(size: int):
    try:
        return ImageFont.load_default(size=size)
    except TypeError:  # Pillow < 10.1
        return ImageFont.load_default()


def _checker(w: int, h: int, s: int = 16) -> Image.Image:
    yy, xx = np.mgrid[0:h, 0:w]
    c = (((xx // s) + (yy // s)) % 2).astype(np.uint8)
    arr = np.where(c[..., None] == 1, np.array([205, 205, 205, 255], np.uint8), np.array([235, 235, 235, 255], np.uint8))
    return Image.fromarray(arr.astype(np.uint8))


def _on_checker(rgba: np.ndarray) -> Image.Image:
    bg = _checker(rgba.shape[1], rgba.shape[0])
    bg.alpha_composite(Image.fromarray(rgba))
    return bg


def _color_map(profile: Profile, owner: np.ndarray) -> np.ndarray:
    out = np.zeros(owner.shape + (4,), np.uint8)
    for p in profile.parts:
        out[owner == p["id"]] = (*p["preview_color"], 255)
    return out


def _label(draw: ImageDraw.ImageDraw, xy, text, font, fill=(255, 255, 255), bg=(0, 0, 0)):
    x, y = xy
    b = draw.textbbox((x, y), text, font=font)
    draw.rectangle([b[0] - 3, b[1] - 2, b[2] + 3, b[3] + 2], fill=bg)
    draw.text((x, y), text, font=font, fill=fill)


def generate(src: SourceImage, profile: Profile, own: Ownership, regions: RegionResult,
             recon: Reconstruction, joints: dict[str, Any], out_root: Path) -> dict[str, str]:
    d = out_root / "debug"
    d.mkdir(parents=True, exist_ok=True)
    w, h = src.width, src.height
    font = _font(max(12, w // 60))
    small = _font(max(10, w // 90))
    paths: dict[str, Path] = {}

    # 1. source
    paths["source_preview"] = d / "source_preview.png"
    _on_checker(src.rgba).save(paths["source_preview"])

    # 2. ownership map (colour) + machine-readable id map
    cmap = _color_map(profile, own.owner)
    paths["ownership_map"] = d / "ownership_map.png"
    Image.fromarray(cmap).save(paths["ownership_map"])
    paths["ownership_map_ids"] = d / "ownership_map_ids.png"
    Image.fromarray(own.owner.astype(np.uint8)).save(paths["ownership_map_ids"])

    # 3. segmentation preview: colours blended over the source + names
    base = _on_checker(src.rgba).convert("RGB")
    col = Image.fromarray(cmap[..., :3])
    mask = Image.fromarray(((own.owner > 0) * 140).astype(np.uint8))
    seg = Image.composite(Image.blend(base, col, 1.0), base, mask)
    dr = ImageDraw.Draw(seg)
    for p in profile.parts:
        ys, xs = np.nonzero(own.owner == p["id"])
        cx, cy = int(np.median(xs)), int(np.median(ys))
        _label(dr, (cx - 30, cy - 8), p["name"], small)
    paths["segmentation_preview"] = d / "segmentation_preview.png"
    seg.save(paths["segmentation_preview"])

    # 4. boundary overlay: part borders in red, seam cuts in cyan, joint names
    border = np.zeros((h, w), bool)
    o = own.owner
    border[:, 1:] |= (o[:, 1:] != o[:, :-1]) & (o[:, 1:] > 0) & (o[:, :-1] > 0)
    border[1:, :] |= (o[1:, :] != o[:-1, :]) & (o[1:, :] > 0) & (o[:-1, :] > 0)
    border = ndi.binary_dilation(border, iterations=1)
    ov = Image.new("RGBA", (w, h), (255, 255, 255, 255))
    ov.alpha_composite(Image.fromarray(src.rgba))
    arr = np.array(ov)
    arr[border] = (255, 0, 0, 255)
    ov = Image.fromarray(arr)
    dr = ImageDraw.Draw(ov)
    for name, pts in regions.snapped_cuts.items():
        dr.line([tuple(p) for p in pts], fill=(0, 200, 255, 255), width=1)
    for j in joints["joints"]:
        if j.get("adjacent"):
            cx, cy = j["boundary_centroid"]
            right = cx > w * 0.5
            _label(dr, (cx + (40 if right else -40 - 9 * len(j["name"])), cy - 6), j["name"], small,
                   fill=(255, 255, 255), bg=(160, 0, 0))
    paths["boundary_overlay"] = d / "boundary_overlay.png"
    ov.save(paths["boundary_overlay"])

    # 5. exploded view: parts laid out in a grid, never overlapping
    crops = []
    for p in profile.parts:
        m = own.masks[p["name"]]
        ys, xs = np.nonzero(m)
        x0, y0, x1, y1 = xs.min(), ys.min(), xs.max() + 1, ys.max() + 1
        c = np.zeros((y1 - y0, x1 - x0, 4), np.uint8)
        mm = m[y0:y1, x0:x1]
        c[mm] = src.rgba[y0:y1, x0:x1][mm]
        crops.append((p["name"], c))
    cols, pad, title = 5, 30, 36
    cw = max(c.shape[1] for _, c in crops) + pad
    rows = [crops[i:i + cols] for i in range(0, len(crops), cols)]
    rh = [max(c.shape[0] for _, c in r) + pad + title for r in rows]
    sheet = _checker(cw * cols, sum(rh))
    dr = ImageDraw.Draw(sheet)
    yoff = 0
    for r, hh in zip(rows, rh):
        for i, (name, c) in enumerate(r):
            x = i * cw + (cw - c.shape[1]) // 2
            sheet.alpha_composite(Image.fromarray(c), (x, yoff + title))
            _label(dr, (i * cw + 8, yoff + 6), f"{name} {c.shape[1]}x{c.shape[0]}", small)
        yoff += hh
    paths["exploded_view"] = d / "exploded_view.png"
    sheet.save(paths["exploded_view"])

    # 6. reconstructed (true RGBA, transparent background)
    paths["reconstructed"] = d / "reconstructed.png"
    Image.fromarray(recon.restored).save(paths["reconstructed"])
    paths["reconstructed_composited"] = d / "reconstructed_composited.png"
    Image.fromarray(recon.composited).save(paths["reconstructed_composited"])

    # 7. comparison: source | reconstructed | segmentation
    cmp_img = Image.new("RGB", (w * 3, h + 50), (40, 40, 40))
    cmp_img.paste(_on_checker(src.rgba).convert("RGB"), (0, 50))
    cmp_img.paste(_on_checker(recon.restored).convert("RGB"), (w, 50))
    cmp_img.paste(seg, (2 * w, 50))
    dr = ImageDraw.Draw(cmp_img)
    for i, t in enumerate(["SOURCE", "RECONSTRUCTED FROM PARTS", "SEGMENTATION"]):
        dr.text((i * w + 20, 12), t, font=font, fill=(255, 255, 255))
    paths["comparison"] = d / "comparison.png"
    cmp_img.save(paths["comparison"])

    # 8. difference map
    vis = src.character_mask
    diff = np.abs(recon.restored.astype(int) - src.rgba.astype(int)).max(axis=2)
    diff[~(src.alpha > 0)] = 0
    dm = np.zeros((h, w, 3), np.uint8)
    dm[vis] = (35, 35, 35)                                  # character silhouette, identical pixels
    dm[(diff > 0) & vis] = (255, 40, 40)                    # RGBA changed
    dm[vis & (recon.coverage == 0)] = (255, 0, 255)         # missing
    dm[recon.coverage > 1] = (255, 255, 0)                  # duplicated
    dm[src.stray_mask] = (0, 160, 255)                      # excluded alpha=1 noise
    dmi = Image.fromarray(dm)
    dr = ImageDraw.Draw(dmi)
    lines = [
        f"changed RGBA (visible char px): {int(((diff > 0) & vis).sum())}",
        f"missing: {int((vis & (recon.coverage == 0)).sum())}",
        f"duplicated: {int((recon.coverage > 1).sum())}",
        f"stray noise excluded (blue): {int(src.stray_mask.sum())}",
        "grey = identical pixel",
    ]
    for i, t in enumerate(lines):
        dr.text((16, 16 + i * (font.size + 6) if hasattr(font, 'size') else 16 + i * 20), t, font=font, fill=(255, 255, 255))
    paths["difference_map"] = d / "difference_map.png"
    dmi.save(paths["difference_map"])

    # stray-noise layer for inspection
    sn = np.zeros((h, w, 4), np.uint8)
    sn[src.stray_mask] = src.rgba[src.stray_mask]
    paths["stray_noise"] = d / "stray_noise_excluded.png"
    Image.fromarray(sn).save(paths["stray_noise"])

    LOG.info("Previews written to %s", d)
    return {k: str(v.relative_to(out_root)).replace("\\", "/") for k, v in paths.items()}
