"""Step 6.1 — Image Analyzer.

Loads the source PNG without modifying it, verifies that transparency is real
(not a baked checkerboard / solid background) and computes the character
silhouette, bounding box and stray-noise pixels.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image
from scipy import ndimage as ndi

from common import LOG, Profile, SplitterError

EIGHT = np.ones((3, 3), dtype=bool)


@dataclass
class SourceImage:
    path: Path
    rgba: np.ndarray                      # H x W x 4 uint8, exact source values
    sha256: str
    original_mode: str
    character_mask: np.ndarray            # alpha>0 pixels that belong to the character
    stray_mask: np.ndarray                # alpha>0 pixels detached from the character
    report: dict[str, Any] = field(default_factory=dict)

    @property
    def height(self) -> int:
        return self.rgba.shape[0]

    @property
    def width(self) -> int:
        return self.rgba.shape[1]

    @property
    def alpha(self) -> np.ndarray:
        return self.rgba[..., 3]


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _looks_like_checkerboard(rgb: np.ndarray) -> bool:
    """Detect a baked transparency checkerboard / flat background in the corners."""
    h, w = rgb.shape[:2]
    s = max(16, min(h, w) // 20)
    corners = [rgb[:s, :s], rgb[:s, -s:], rgb[-s:, :s], rgb[-s:, -s:]]
    for patch in corners:
        flat = patch.reshape(-1, 3).astype(int)
        colors, counts = np.unique(flat, axis=0, return_counts=True)
        coverage = np.sort(counts)[::-1][:2].sum() / flat.shape[0]
        if coverage > 0.9:  # one or two colours dominate the corner -> background was baked in
            return True
    return False


def analyze(path: Path, profile_cfg: dict[str, Any]) -> tuple[SourceImage, Profile]:
    if not path.is_file():
        raise SplitterError(f"Input image not found: {path}")
    try:
        img = Image.open(path)
        img.load()
    except Exception as exc:  # noqa: BLE001
        raise SplitterError(f"Cannot open input image {path}: {exc}") from exc

    fmt, mode = img.format, img.mode
    LOG.info("Source: %s | format=%s mode=%s size=%dx%d", path, fmt, mode, img.width, img.height)
    if fmt != "PNG":
        raise SplitterError(f"Expected a PNG source, got {fmt}")

    has_alpha_channel = mode in ("RGBA", "LA", "PA") or (mode == "P" and "transparency" in img.info)
    if not has_alpha_channel:
        rgb = np.asarray(img.convert("RGB"))
        kind = "checkerboard/flat background" if _looks_like_checkerboard(rgb) else "opaque background"
        raise SplitterError(
            f"Source has no alpha channel (mode={mode}); detected {kind}. "
            "Background pixels cannot be treated as transparent. Export the base with real transparency."
        )
    if mode != "RGBA":
        LOG.warning("Converting mode %s -> RGBA (lossless for %s)", mode, mode)
        img = img.convert("RGBA")

    rgba = np.array(img, dtype=np.uint8)
    alpha = rgba[..., 3]
    if alpha.min() == 255:
        kind = "checkerboard/flat background" if _looks_like_checkerboard(rgba[..., :3]) else "no transparent pixels"
        raise SplitterError(f"Alpha channel is fully opaque ({kind}). Cannot separate the character from the background.")

    h, w = alpha.shape
    exp = profile_cfg.get("expected_source", {})
    if exp:
        ar_src, ar_exp = w / h, exp["width"] / exp["height"]
        if abs(ar_src - ar_exp) > exp.get("aspect_tolerance", 0.01):
            raise SplitterError(
                f"Aspect ratio {w}x{h} does not match the segmentation profile ({exp['width']}x{exp['height']})."
            )
        if (w, h) != (exp["width"], exp["height"]):
            LOG.warning("Resolution %dx%d differs from profile %dx%d; normalized coordinates are used.",
                        w, h, exp["width"], exp["height"])

    profile = Profile(raw=profile_cfg, width=w, height=h)
    acfg = profile_cfg["analysis"]

    visible = alpha > 0
    core = alpha >= acfg["core_alpha_threshold"]
    if not core.any():
        raise SplitterError("No pixel reaches the core alpha threshold; the image looks empty.")

    # The character = 8-connected component(s) of visible pixels that touch the opaque core.
    lab, n = ndi.label(visible, structure=EIGHT)
    core_labels = np.unique(lab[core])
    core_labels = core_labels[core_labels > 0]
    character = np.isin(lab, core_labels)
    stray = visible & ~character

    core_lab, n_core = ndi.label(core, structure=EIGHT)
    if n_core != 1:
        sizes = ndi.sum(core, core_lab, range(1, n_core + 1))
        LOG.warning("Core silhouette has %d components (sizes %s)", n_core, sorted(sizes.astype(int).tolist(), reverse=True)[:5])

    stray_max_alpha = int(alpha[stray].max()) if stray.any() else 0
    policy = acfg["stray_pixel_policy"]
    if stray.any() and stray_max_alpha > acfg["stray_pixel_max_alpha"] and policy == "exclude":
        raise SplitterError(
            f"{int(stray.sum())} detached pixels have alpha up to {stray_max_alpha} "
            f"(> stray_pixel_max_alpha={acfg['stray_pixel_max_alpha']}). They are real content, not noise; "
            "set analysis.stray_pixel_policy='nearest_part' or fix the profile."
        )
    if policy == "nearest_part":
        character = visible.copy()
        stray = np.zeros_like(visible)
    elif policy != "exclude":
        raise SplitterError(f"Unknown stray_pixel_policy '{policy}'")

    ys, xs = np.nonzero(character)
    bbox = [int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1]  # x0,y0,x1,y1 (exclusive)
    vys, vxs = np.nonzero(visible)

    report = {
        "path": str(path),
        "format": fmt,
        "original_mode": mode,
        "width": w,
        "height": h,
        "has_alpha_channel": True,
        "pixels_total": int(w * h),
        "transparent_pixels": int((alpha == 0).sum()),
        "opaque_pixels": int((alpha == 255).sum()),
        "semi_transparent_pixels": int(((alpha > 0) & (alpha < 255)).sum()),
        "alpha_histogram": {
            "1-31": int(((alpha >= 1) & (alpha < 32)).sum()),
            "32-127": int(((alpha >= 32) & (alpha < 128)).sum()),
            "128-249": int(((alpha >= 128) & (alpha < 250)).sum()),
            "250-254": int(((alpha >= 250) & (alpha < 255)).sum()),
            "255": int((alpha == 255).sum()),
        },
        "visible_bbox_including_noise": [int(vxs.min()), int(vys.min()), int(vxs.max()) + 1, int(vys.max()) + 1],
        "character_pixels": int(character.sum()),
        "character_bbox": bbox,
        "character_bbox_normalized": [bbox[0] / w, bbox[1] / h, bbox[2] / w, bbox[3] / h],
        "character_center_normalized": [float(xs.mean() / w), float(ys.mean() / h)],
        "core_components": int(n_core),
        "stray_pixel_policy": policy,
        "stray_pixels": int(stray.sum()),
        "stray_pixels_max_alpha": stray_max_alpha,
    }
    LOG.info("Alpha: transparent=%d opaque(255)=%d semi=%d", report["transparent_pixels"],
             report["opaque_pixels"], report["semi_transparent_pixels"])
    LOG.info("Character: %d px, bbox=%s", report["character_pixels"], bbox)
    if stray.any():
        LOG.warning("Stray noise: %d detached pixels (max alpha %d) excluded from parts (policy=%s)",
                    report["stray_pixels"], stray_max_alpha, policy)

    src = SourceImage(path=path, rgba=rgba, sha256=_sha256(path), original_mode=mode,
                      character_mask=character, stray_mask=stray, report=report)
    return src, profile
