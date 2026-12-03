#!/usr/bin/env python3
"""Module 08.3 - line-art integrity metric (visual metric lineart_v1; the visual_metrics_v2 / v3 metrics are unchanged).

Why the Module 08.2 validator missed GT_missing_lineart_test_asset: boundary_fill (visual_metrics_v2) only looks at the OUTER silhouette of
the whole character; the near arm hangs in front of the torso, so almost all of its outline is INTERIOR to the full silhouette and its loss
only showed as a negative interior_outline excess (-4258 px), which is pose dependent and not a defect signal by itself.

lineart_v1 works per PART GROUP render (visual_validator GROUPS g1..g5, the same Godot frames, nothing re-rendered):
  boundary  B = opaque pixels (alpha > 128) of the group render with a non-opaque 4-neighbour (the part silhouettes)
  line art  L = dark pixels (luma < 100, alpha > 128) of the same render, dilated by a 3 px disk (anti-aliased / thinner strokes count)
              (a tuning attempt with alpha > 40 - to accept the semi-transparent outer pixels of the thinned stroke of CTRL_lineart_thinner -
              was REJECTED: it also hid the missing-segment fixtures behind their anti-aliased fringe; see visual_validator_holdout.json)
  visible   V = pixels where the full render shows exactly the group pixel (|RGB difference| < 40, alpha > 128): a boundary hidden behind
              another part (occluded) or a part cut-end covered by the torso is NOT counted
  uncovered U = B & ~L & V; connected components (8-neighbourhood) of U
Decision per sample (thresholds fixed from the rest render statistics BEFORE the fixtures were evaluated):
  largest uncovered run excess over the same group at rest >= 25 px  -> NEEDS_REVIEW (missing line art)
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

GROUPS = ["g1", "g2", "g3", "g4", "g5"]
DARK, DIL, VIS_TOL, RUN_MIN = 100, 3, 40, 25
LINE_ALPHA = 128
METRIC_VERSION = "lineart_v1 (Module 08.3)"


def _disk(r):
    y, x = np.ogrid[-r:r + 1, -r:r + 1]
    return x * x + y * y <= r * r


def _rgba(p):
    return np.asarray(Image.open(p).convert("RGBA")).astype(np.int32)


def group_metric(group_png: Path, full_png: Path, full=None) -> dict:
    g = _rgba(group_png)
    f = _rgba(full_png) if full is None else full
    op = g[..., 3] > 128
    b = op & ~ndimage.binary_erosion(op, structure=np.array([[0, 1, 0], [1, 1, 1], [0, 1, 0]]))
    lum = 0.299 * g[..., 0] + 0.587 * g[..., 1] + 0.114 * g[..., 2]
    line = ndimage.binary_dilation((lum < DARK) & (g[..., 3] > LINE_ALPHA), structure=_disk(DIL))
    vis = (f[..., 3] > 128) & (np.abs(f[..., :3] - g[..., :3]).sum(-1) < VIS_TOL)
    u = b & ~line & vis
    lab, n = ndimage.label(u, structure=np.ones((3, 3)))
    sizes = np.bincount(lab.ravel())[1:] if n else np.array([0])
    largest = int(sizes.max()) if n else 0
    ys, xs = (np.nonzero(lab == (int(sizes.argmax()) + 1)) if n else (np.array([]), np.array([])))
    return {"boundary_px": int(b.sum()), "uncovered_px": int(u.sum()), "largest_run_px": largest,
            "largest_run_bbox": [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())] if n else None}


def frame_metric(frames_dir: Path, name: str) -> dict:
    full = _rgba(frames_dir / f"{name}__full.png")
    out = {}
    for gname in GROUPS:
        p = frames_dir / f"{name}__{gname}.png"
        if p.exists():
            out[gname] = group_metric(p, frames_dir / f"{name}__full.png", full)
    return out


def decide(m: dict, rest: dict) -> dict:
    ex = {g: m[g]["largest_run_px"] - rest.get(g, {}).get("largest_run_px", 0) for g in m}
    worst = max(ex, key=ex.get) if ex else None
    st = "NEEDS_REVIEW" if worst and ex[worst] >= RUN_MIN else "PASS"
    return {"status": st, "largest_run_excess_px": ex, "worst_group": worst, "worst_bbox": m[worst]["largest_run_bbox"] if worst else None}


if __name__ == "__main__":
    fd = Path(sys.argv[1])
    rest = frame_metric(fd, "rest")
    print("rest", {g: (v["largest_run_px"], v["uncovered_px"]) for g, v in rest.items()})
    for nm in sys.argv[2:]:
        m = frame_metric(fd, nm)
        print(nm, decide(m, rest)["status"], {g: (v["largest_run_px"], v["uncovered_px"]) for g, v in m.items()})
