#!/usr/bin/env python3
"""Module 06.1 A02 - rest pose of every 06.1 variant rendered by Godot (1254x1254, the Module 06 W22 framing) must be
pixel-identical to the accepted Module 06 production rest render tests/auto_weights/results/render/rest_optimized_1254.png:
0 changed pixels, same alpha bbox, same ground anchor (lowest opaque row / centre). Anything else -> BLOCKED / NEEDS_REVIEW.
  python3 rest_check.py [--variants v12_w1,v12_w2] [--extra jobs.json]"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE))
from compare_variants import RES, render  # noqa: E402
from jobs_06_1 import write  # noqa: E402

from pinned import evidence  # noqa: E402
REF = evidence("tests/auto_weights/results/render/rest_optimized_1254.png")


def rgba(p):
    return np.asarray(Image.open(p).convert("RGBA")).astype(int)


def stats(a):
    ys, xs = np.nonzero(a[..., 3] > 0)
    bottom = int(ys.max())
    row = xs[ys == bottom]
    return {"bbox": [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())], "ground_row": bottom, "ground_centre_x": round(float(row.mean()), 2)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--variants", default="m06,v12_w1,v12_w2")
    ap.add_argument("--extra", type=Path, default=None)
    a = ap.parse_args()
    vs = a.variants.split(",")
    extra = json.loads(a.extra.read_text()) if a.extra else {}
    jobs = [{"name": f"rest__{v}", "type": "rest1254", "variant": v} for v in vs]
    jp = ROOT / "tests/deformation_refine/jobs/rest_jobs.json"
    write(jp, [v for v in vs if v not in extra], jobs, extra_variants=extra)
    rdir = RES / "rest_render"
    secs, cache = render(jp, rdir, RES / "godot_rest_render.log", use_cache=False)
    ref = rgba(REF)
    sref = stats(ref)
    out = {"reference": str(REF.relative_to(ROOT)), "reference_stats": sref, "variants": {}}
    for v in vs:
        im = rgba(rdir / f"rest__{v}__tex.png")
        d = np.abs(im - ref).max(axis=2)
        s = stats(im)
        ok = int((d > 0).sum()) == 0 and s == sref
        out["variants"][v] = {"changed_px": int((d > 0).sum()), "max_channel_diff": int(d.max()), **s, "bbox_identical": s["bbox"] == sref["bbox"],
                              "ground_anchor_identical": s["ground_row"] == sref["ground_row"] and s["ground_centre_x"] == sref["ground_centre_x"],
                              "status": "PASS" if ok else "BLOCKED_NEEDS_REVIEW"}
        Image.fromarray(np.where((d > 0)[..., None], np.array([255, 0, 255, 255]), np.c_[ref[..., :3] // 3, np.full(d.shape + (1,), 255)]).astype(np.uint8)).save(RES / f"rest_diff_{v}.png")
    (RES / "rest_check.json").write_text(json.dumps(out, indent=1))
    print({v: (o["changed_px"], o["status"]) for v, o in out["variants"].items()})
    return 0 if all(o["status"] == "PASS" for o in out["variants"].values()) else 1


if __name__ == "__main__":
    sys.exit(main())
