"""Texture alpha analysis (Module 05). Reads the official V2 PNG (never modified) and the Module 02.1 masks."""
from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage


def _res_to_file(base: Path, res: str) -> Path:
    # res://assets/characters/base/... -> <base>/...
    rel = res.split("assets/characters/base/", 1)[1]
    return base / rel


def pad_map(shape, pad) -> np.ndarray | float:
    """Module 06.1 adaptive padding. pad = int (uniform, Module 05 behaviour) or
    {"base": 4, "zones": [{"centre": [x, y] texture px, "axis": [ux, uy], "inner": [nx, ny] or null (ring), "pad": p,
                           "half_length": L, "ramp": R, "lateral_soft": t}]}  -> per-pixel padding (texture space)"""
    if not isinstance(pad, dict):
        return float(pad)
    h, w = shape
    yy, xx = np.mgrid[0:h, 0:w] + 0.5
    pm = np.full((h, w), float(pad["base"]))
    for z in pad.get("zones", []):
        c = np.array(z["centre"], float)
        ax = np.array(z["axis"], float)
        along = np.abs((xx - c[0]) * ax[0] + (yy - c[1]) * ax[1])
        wa = 1.0 - np.clip((along - z["half_length"]) / max(z["ramp"], 1e-6), 0.0, 1.0)
        wa = wa * wa * (3 - 2 * wa)
        if z.get("inner") is not None:
            n = np.array(z["inner"], float)
            lat = (xx - c[0]) * n[0] + (yy - c[1]) * n[1]
            t = np.clip((lat + z["lateral_soft"]) / (2 * z["lateral_soft"]), 0.0, 1.0)
            wl = t * t * (3 - 2 * t)
        else:
            wl = 1.0
        wz = wa * wl
        pm = np.minimum(pm, pad["base"] - wz * (pad["base"] - z["pad"]))
    return pm


def analyse_part(base: Path, part: dict, pad) -> dict:
    pid = part["id"]
    tex_path = _res_to_file(base, part["texture_path"])
    rgba = np.asarray(Image.open(tex_path).convert("RGBA"))
    a = rgba[..., 3]
    h, w = a.shape
    assert [w, h] == part["texture_size"], f"{pid}: texture size changed"
    vis = a > 0
    lab, n = ndimage.label(vis)
    sizes = ndimage.sum(vis, lab, range(1, n + 1)) if n else np.array([0])
    main = int(np.argmax(sizes)) + 1 if n else 0
    holes = ndimage.binary_fill_holes(vis) & ~vis
    mdir = _res_to_file(base, part["reconstruction_mask_path"]).parent

    def mask(name: str) -> np.ndarray:
        p = mdir / name
        if p.is_file():
            m = np.asarray(Image.open(p).convert("L")) > 127
            if m.shape == a.shape:
                return m
        return np.zeros_like(vis)
    orig = mask("original_visible_mask.png")
    recon = mask("reconstruction_mask.png")
    # geometric domain: alpha>0 dilated by pad (merges alpha specks, covers AA rim) and hole-filled
    if isinstance(pad, dict):
        # adaptive: taxicab distance to the nearest alpha>0 pixel <= local padding (== binary_dilation(iterations=k) for a uniform k)
        dt = ndimage.distance_transform_cdt(~vis, metric="taxicab")
        domain = ndimage.binary_fill_holes(dt <= pad_map(a.shape, pad) + 1e-6)
    else:
        domain = ndimage.binary_fill_holes(ndimage.binary_dilation(vis, iterations=pad))
    dl, dn = ndimage.label(domain)
    stats = {
        "texture_path": str(tex_path), "width": w, "height": h, "mode": "RGBA",
        "alpha_nonzero_px": int(vis.sum()), "opaque_px": int((a == 255).sum()),
        "semi_transparent_px": int(((a > 0) & (a < 255)).sum()),
        "alpha_240_254_px": int(((a >= 240) & (a < 255)).sum()),
        "components": int(n), "main_component_px": int(sizes.max()) if n else 0,
        "detached_noise_px": int((vis & (lab != main)).sum()), "detached_noise_max_alpha": int(a[vis & (lab != main)].max()) if (vis & (lab != main)).any() else 0,
        "interior_holes": int(ndimage.label(holes)[1]), "interior_hole_px": int(holes.sum()),
        "original_visible_px": int(orig.sum()), "reconstruction_px": int(recon.sum()),
        "touches_texture_border": {"left": bool(vis[:, 0].any()), "right": bool(vis[:, -1].any()), "top": bool(vis[0].any()), "bottom": bool(vis[-1].any())},
        "domain_components_after_pad": int(dn), "pad_px": pad if not isinstance(pad, dict) else {"adaptive": True, "base": pad["base"], "zones": len(pad.get("zones", []))},
    }
    return {"rgba": rgba, "alpha": a, "visible": vis, "original": orig, "reconstruction": recon, "domain": domain, "stats": stats}
