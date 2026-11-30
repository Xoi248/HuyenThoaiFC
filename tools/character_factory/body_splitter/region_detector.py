"""Step 6.2 — Body Region Detection.

Colour alone cannot separate shirt / shorts / socks / boots (all white), so the
detector works on *structure*:

1. Black lineart (luminance threshold) is a barrier between regions.
2. Where the drawing has no black line between two parts (the shoulder seams),
   a seam cut polyline from the profile is snapped to the darkest seam pixels
   and rasterised as an extra barrier.
3. The remaining fill pixels split into connected components (4-connectivity,
   so nothing leaks diagonally through a line).
4. Components containing a profile seed get that part; a component containing
   seeds of two different parts is a hard error (barrier leak).
5. Unseeded components (ear interior, cleats, small enclosed shapes) are
   assigned to the part that surrounds them (majority vote in a ring).

Output: a label map for fill pixels only. Lineart / anti-aliased edge pixels
are assigned in mask_generator (pixel ownership step).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import cv2
import numpy as np
from scipy import ndimage as ndi

from common import LOG, Profile, SplitterError
from image_analyzer import SourceImage

FOUR = ndi.generate_binary_structure(2, 1)


def luminance(rgba: np.ndarray) -> np.ndarray:
    rgb = rgba[..., :3].astype(np.float32)
    return 0.299 * rgb[..., 0] + 0.587 * rgb[..., 1] + 0.114 * rgb[..., 2]


@dataclass
class RegionResult:
    fill_labels: np.ndarray          # int16, 0 = not a fill pixel
    lineart_mask: np.ndarray
    cut_mask: np.ndarray
    snapped_cuts: dict[str, list[list[int]]]
    report: dict[str, Any] = field(default_factory=dict)


def _snap_polyline(points_px: list[tuple[int, int]], lum: np.ndarray, valid: np.ndarray,
                   radius: int) -> tuple[list[tuple[int, int]], float]:
    """Move interior vertices to the darkest valid pixel within `radius` (seam centre line).
    End points are kept: they intentionally reach into the outline / existing black line."""
    h, w = lum.shape
    out, max_shift = [points_px[0]], 0.0
    for x, y in points_px[1:-1]:
        best, best_v = (x, y), np.inf
        for dy in range(-radius, radius + 1):
            for dx in range(-radius, radius + 1):
                xx, yy = x + dx, y + dy
                if 0 <= xx < w and 0 <= yy < h and valid[yy, xx] and dx * dx + dy * dy <= radius * radius:
                    v = lum[yy, xx] + 0.5 * (dx * dx + dy * dy) ** 0.5  # small preference for no move
                    if v < best_v:
                        best_v, best = v, (xx, yy)
        max_shift = max(max_shift, float(np.hypot(best[0] - x, best[1] - y)))
        out.append(best)
    out.append(points_px[-1])
    return out, max_shift


def detect(src: SourceImage, profile: Profile) -> RegionResult:
    cfg = profile.raw
    alpha = src.alpha
    char = src.character_mask
    lum = luminance(src.rgba)

    line_thr = cfg["lineart"]["luminance_threshold"]
    lineart = char & (lum < line_thr)
    solid = char & (alpha >= cfg["analysis"]["fill_alpha_threshold"])
    LOG.info("Lineart pixels (lum<%s): %d", line_thr, int(lineart.sum()))

    # --- seam cuts -------------------------------------------------------
    cut_mask = np.zeros(char.shape, dtype=bool)
    snapped: dict[str, list[list[int]]] = {}
    cut_reports = []
    for cut in cfg.get("seam_cuts", []):
        pts = [profile.to_px(*p) for p in cut["points"]]
        radius = max(1, int(round(profile.px(cut["snap_radius_px_at_1254"]))))
        thick = max(1, int(round(profile.px(cut["thickness_px_at_1254"]))))
        spts, shift = _snap_polyline(pts, lum, solid & ~lineart, radius)
        canvas = np.zeros(char.shape, dtype=np.uint8)
        cv2.polylines(canvas, [np.array(spts, dtype=np.int32).reshape(-1, 1, 2)], False, 1,
                      thickness=thick, lineType=cv2.LINE_8)
        cut_mask |= canvas.astype(bool) & char
        snapped[cut["name"]] = [list(map(int, p)) for p in spts]
        cut_reports.append({"name": cut["name"], "separates": cut["separates"],
                            "points_px": snapped[cut["name"]], "max_snap_shift_px": round(shift, 2),
                            "pixels": int((canvas.astype(bool) & char).sum())})
        LOG.info("Seam cut %-20s %d vertices, max snap shift %.1f px", cut["name"], len(spts), shift)

    fill = solid & ~lineart & ~cut_mask
    comp, n_comp = ndi.label(fill, structure=FOUR)
    LOG.info("Fill components: %d", n_comp)

    # --- seeds -----------------------------------------------------------
    comp_part = np.zeros(n_comp + 1, dtype=np.int32)
    seed_reports = []
    for part in profile.parts:
        for nx, ny in part["seeds"]:
            x, y = profile.to_px(nx, ny)
            c = int(comp[y, x])
            if c == 0:  # seed landed on a line pixel: look for the nearest fill pixel within 4 px
                win = comp[max(0, y - 4):y + 5, max(0, x - 4):x + 5]
                cand = np.argwhere(win > 0)
                if cand.size == 0:
                    raise SplitterError(f"Seed {part['name']} at ({x},{y}) is not inside any fill region")
                cy, cx = cand[np.argmin(((cand - [min(4, y), min(4, x)]) ** 2).sum(1))]
                c = int(win[cy, cx])
                LOG.warning("Seed %s (%d,%d) was on a line pixel; snapped into component %d", part["name"], x, y, c)
            if comp_part[c] not in (0, part["id"]):
                other = next(p["name"] for p in profile.parts if p["id"] == comp_part[c])
                raise SplitterError(
                    f"Barrier leak: fill component {c} contains seeds of both '{other}' and '{part['name']}' "
                    f"(seed at {x},{y}). Add/adjust a seam cut in config.json."
                )
            comp_part[c] = part["id"]
            seed_reports.append({"part": part["name"], "px": [x, y], "component": c})

    sizes = ndi.sum(fill, comp, index=np.arange(n_comp + 1)).astype(np.int64)

    # --- unseeded components: majority vote of surrounding labelled fill ---
    ring_r = int(round(profile.px(cfg["lineart"]["line_width_px_at_1254"]) + 4))
    ring_k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * ring_r + 1, 2 * ring_r + 1))
    objects = ndi.find_objects(comp)
    unseeded_reports = []
    pending = [c for c in range(1, n_comp + 1) if comp_part[c] == 0]
    pending.sort(key=lambda c: -sizes[c])
    for _ in range(10):
        if not pending:
            break
        still = []
        label_img = comp_part[comp]
        for c in pending:
            sl = objects[c - 1]
            y0, y1 = max(0, sl[0].start - ring_r), min(comp.shape[0], sl[0].stop + ring_r)
            x0, x1 = max(0, sl[1].start - ring_r), min(comp.shape[1], sl[1].stop + ring_r)
            m = (comp[y0:y1, x0:x1] == c).astype(np.uint8)
            ring = cv2.dilate(m, ring_k).astype(bool) & ~m.astype(bool)
            votes = label_img[y0:y1, x0:x1][ring]
            votes = votes[votes > 0]
            if votes.size == 0:
                still.append(c)
                continue
            counts = np.bincount(votes)
            winner = int(np.argmax(counts))
            share = counts[winner] / votes.size
            comp_part[c] = winner
            unseeded_reports.append({"component": c, "pixels": int(sizes[c]),
                                     "assigned_to": profile.parts[[p["id"] for p in profile.parts].index(winner)]["name"],
                                     "vote_share": round(float(share), 3),
                                     "bbox": [x0 + ring_r, y0 + ring_r, x1 - ring_r, y1 - ring_r]})
            if share < 0.7 and sizes[c] > 20:
                LOG.warning("Ambiguous component %d (%d px) -> part id %d, vote share %.2f",
                            c, sizes[c], winner, share)
        if len(still) == len(pending):
            break
        pending = still

    if pending:  # isolated specks: nearest labelled fill pixel
        label_img = comp_part[comp]
        _, (iy, ix) = ndi.distance_transform_edt(label_img == 0, return_indices=True)
        for c in pending:
            ys, xs = np.nonzero(comp == c)
            comp_part[c] = int(label_img[iy[ys[0], xs[0]], ix[ys[0], xs[0]]])

    fill_labels = comp_part[comp].astype(np.int16)
    fill_labels[~fill] = 0

    unseeded_px = sum(r["pixels"] for r in unseeded_reports)
    LOG.info("Seeded components: %d | unseeded assigned: %d (%d px)",
             int((comp_part[1:] > 0).sum()) - len(unseeded_reports), len(unseeded_reports), unseeded_px)

    report = {
        "lineart_luminance_threshold": line_thr,
        "lineart_pixels": int(lineart.sum()),
        "fill_pixels": int(fill.sum()),
        "fill_components": int(n_comp),
        "seeds": seed_reports,
        "seam_cuts": cut_reports,
        "unseeded_components_assigned": len(unseeded_reports),
        "unseeded_pixels_assigned": int(unseeded_px),
        "ambiguous_components": [r for r in unseeded_reports if r["vote_share"] < 0.7 and r["pixels"] > 20],
        "largest_unseeded_components": sorted(unseeded_reports, key=lambda r: -r["pixels"])[:15],
    }
    return RegionResult(fill_labels=fill_labels, lineart_mask=lineart, cut_mask=cut_mask,
                        snapped_cuts=snapped, report=report)
