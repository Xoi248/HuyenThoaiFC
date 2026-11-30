#!/usr/bin/env python3
"""Module 03 — re-export the Module 02.1 motion GIFs with the fixed exporter (no reconstruction re-run).

Reads the existing v1 / v2 completed textures and optimized_params_v2.json; writes only into
debug/reconstruction_v2/gifs/ (GIF + lossless animated WebP + gif_validation.json).

    python tools/character_factory/character_assembly/regenerate_motion_gifs.py --base assets/characters/base
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
JR = HERE.parent / "joint_reconstruction"
sys.path.insert(0, str(JR))

import numpy as np  # noqa: E402

import assembly_preview as ap  # noqa: E402
import boundary_classifier  # noqa: E402
import joint_optimizer as jo  # noqa: E402
import motion_probe_v2 as mp2  # noqa: E402
import part_reconstructor  # noqa: E402
from common import load_module01, setup_logging, write_json  # noqa: E402


def main(argv=None) -> int:
    a = argparse.ArgumentParser()
    a.add_argument("--base", type=Path, required=True)
    args = a.parse_args(argv)
    setup_logging(False)
    cfg = json.loads((JR / "reconstruction_config_v2.json").read_text())
    root = args.base
    m01 = load_module01(root, cfg["global"]["lineart_luminance_threshold"])
    cls_map, _ = boundary_classifier.classify(m01, cfg)
    v1 = part_reconstructor.reconstruct_all(m01, cfg)              # in memory only (needed for joint contexts)
    ctxs = {n: jo.build_ctx(m01, cfg, cls_map, n, {k: r.new_mask for k, r in v1.items()}) for n in cfg["joints_v2"]}
    opt = {n: {"best": v["best"]} for n, v in json.loads((JR / "optimized_params_v2.json").read_text())["joints"].items()}
    _, p1 = ap.load_completed(root)
    _, p2 = ap.load_completed(root, "body_parts_completed_v2.json")
    sets = {"v1": {p.name: ap.place(p, m01.h, m01.w) for p in p1}, "v2": {p.name: ap.place(p, m01.h, m01.w) for p in p2}}
    order = [p.name for p in p2]
    H = float(np.ptp(np.nonzero((m01.alpha > 0) & ~m01.stray)[0]))
    out = root / "debug" / "reconstruction_v2" / "gifs"
    out.mkdir(parents=True, exist_ok=True)
    info = mp2.gifs(m01, cfg, {"H": H}, sets, order, ctxs, opt, out)
    write_json(out / "gif_validation.json", info)
    for k, v in info.items():
        print(f"{k:28s} written {v['frames_written']:3d} | on disk {v['n_frames_on_disk']:3d} | distinct {v['distinct_frames_on_disk']:3d} | webp {v.get('webp_n_frames_on_disk')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
