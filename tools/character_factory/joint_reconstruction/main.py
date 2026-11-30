#!/usr/bin/env python3
"""Huyen Thoai FC — Character Factory — Module 02: Auto Joint Reconstruction.

Usage (from the project root, after Module 01):
    python tools/character_factory/joint_reconstruction/main.py --base assets/characters/base

Exit codes: 0 = PASS, 3 = NEEDS_REVIEW (no FAIL), 2 = FAIL, 1 = error.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import assembly_preview as ap  # noqa: E402
import boundary_classifier  # noqa: E402
import exporter  # noqa: E402
import motion_probe  # noqa: E402
import part_reconstructor  # noqa: E402
import validator  # noqa: E402
from color_reconstructor import palette  # noqa: E402
from common import LOG, ReconError, load_module01, setup_logging, write_json  # noqa: E402
from lineart_generator import measure_stroke  # noqa: E402
from shading_reconstructor import continuity  # noqa: E402
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

GENERATED = ["parts_completed", "reconstruction_masks", "debug/reconstruction"]
GENERATED_FILES = ["metadata/body_parts_completed.json", "metadata/reconstruction_report.json"]

FOCUS = [
    {"title": "Neck (under head + inside shirt)", "part": "neck", "box": [560, 380, 730, 560]},
    {"title": "Far arm (behind torso)", "part": "arm_far", "box": [630, 470, 900, 780]},
    {"title": "Far shoulder", "part": "arm_far", "box": [650, 480, 800, 620]},
    {"title": "Torso shoulder under near sleeve", "part": "torso", "box": [440, 450, 640, 680]},
    {"title": "Near hip (thigh under shorts)", "part": "leg_near", "box": [430, 790, 650, 970]},
    {"title": "Far hip (thigh under shorts)", "part": "leg_far", "box": [610, 790, 800, 970]},
    {"title": "Waistband under shirt", "part": "pelvis", "box": [460, 660, 820, 800]},
    {"title": "Near sock bottom (inside boot)", "part": "leg_near", "box": [420, 1020, 640, 1180]},
    {"title": "Far sock bottom (inside boot)", "part": "leg_far", "box": [620, 1000, 820, 1160]},
]


def parse(argv=None):
    ap_ = argparse.ArgumentParser(description="Module 02 — complete occluded joint regions of the 10 body parts.")
    ap_.add_argument("--base", type=Path, required=True, help="Module 01 output root, e.g. assets/characters/base")
    ap_.add_argument("--config", type=Path, default=HERE / "reconstruction_config.json")
    ap_.add_argument("--skip-probe", action="store_true", help="skip the motion probe (faster, validation will be incomplete)")
    ap_.add_argument("--version", choices=["v1", "v2"], default="v1",
                     help="v1 = Module 02 (baseline); v2 = Module 02.1 joint-aware refinement (versioned *_v2 output)")
    ap_.add_argument("--optimize", action="store_true", help="v2: re-run the per-joint parameter search")
    ap_.add_argument("--no-gif", action="store_true", help="v2: skip GIF generation (faster iteration; validation then lacks the GIFs)")
    ap_.add_argument("--promote", action="store_true", help="v2: copy v2 over the canonical output after validation (no FAIL)")
    ap_.add_argument("--verbose", action="store_true")
    return ap_.parse_args(argv)


def _clean(root: Path) -> None:
    for d in GENERATED:
        t = root / d
        if t.exists():
            shutil.rmtree(t)
        t.mkdir(parents=True)
    for f in GENERATED_FILES:
        (root / f).unlink(missing_ok=True)


def _raw_parts(m01) -> list[ap.LoadedPart]:
    out = []
    for n, p in m01.parts.items():
        rgba = np.array(Image.open(m01.root / p["texture_path"]))
        out.append(ap.LoadedPart(n, p["suggested_z_index"], p["x"], p["y"], rgba, rgba[..., 3] > 0,
                                 np.zeros(rgba.shape[:2], bool)))
    return sorted(out, key=lambda q: q.z)


def run(argv=None) -> int:
    args = parse(argv)
    setup_logging(args.verbose)
    if args.version == "v2":
        from main_v2 import run_v2
        return run_v2(args)
    t0 = time.time()
    try:
        cfg = json.loads(args.config.read_text(encoding="utf-8"))
        root = args.base
        LOG.info("== Module 02 Auto Joint Reconstruction | profile=%s", cfg["profile_name"])
        LOG.info("-- Re-validating Module 01 data (read-only)")
        m01 = load_module01(root, cfg["global"]["lineart_luminance_threshold"])
        _clean(root)
        dbg = root / "debug" / "reconstruction"

        LOG.info("-- Boundary classification")
        cls_map, cls_report = boundary_classifier.classify(m01, cfg)
        Image.fromarray(boundary_classifier.preview(m01, cls_map)).save(dbg / "boundary_classes.png")

        LOG.info("-- Reconstruction")
        results = part_reconstructor.reconstruct_all(m01, cfg)
        targets_info = {n: r.targets for n, r in results.items()}

        probe_piv = motion_probe.pivots(m01, cfg)
        joint_piv = {v["joint"]: v["pivot"] for v in probe_piv.values()}
        LOG.info("-- Export")
        meta = exporter.export(m01, cfg, results, cls_map, cls_report, joint_piv, root)

        LOG.info("-- Idle assembly (mode A protected / mode B actual layer composite), from disk")
        meta, parts = ap.load_completed(root)
        mode_a = ap.mode_a_protected(parts, m01.h, m01.w)
        mode_b = ap.mode_b_composite(parts, m01.h, m01.w)
        comp_stats = ap.analyse_composite(m01, mode_b, parts)
        LOG.info("   mode B: %d px differ (max RGB step %d, alpha step %d), unexplained %d, silhouette +%d/-%d",
                 comp_stats["pixels_different"], comp_stats["rgb_max_difference"], comp_stats["alpha_max_difference"],
                 comp_stats["unexplained_pixels"], comp_stats["silhouette_added_pixels"], comp_stats["silhouette_lost_pixels"])

        previews = {}
        def save(img, name):
            (img if isinstance(img, Image.Image) else Image.fromarray(img)).save(dbg / name)
            previews[name] = f"debug/reconstruction/{name}"
        save(ap.parts_sheet(parts, False, "Completed parts (Module 02)"), "completed_parts_sheet.png")
        save(ap.parts_sheet(parts, True, "Reconstructed pixels in green"), "reconstruction_mask_preview.png")
        save(ap.before_after(m01, parts, FOCUS), "before_after.png")
        save(mode_a, "idle_assembly_protected_A.png")
        save(mode_b, "idle_assembly_composite_B.png")
        diff = (np.abs(mode_b.astype(int) - m01.source.astype(int)).max(axis=2))
        dimg = np.zeros(m01.source.shape[:2] + (3,), "uint8")
        dimg[m01.source[..., 3] > 0] = (40, 40, 40)
        dimg[diff > 0] = (255, 200, 0)
        dimg[diff > 8] = (255, 0, 0)
        save(dimg, "idle_composite_B_difference.png")
        previews["boundary_classes.png"] = "debug/reconstruction/boundary_classes.png"

        probes, probe_sheet = [], None
        if not args.skip_probe:
            LOG.info("-- Motion probe (completed vs Module 01 raw)")
            probes, probe_sheet, _ = motion_probe.run(m01, cfg, parts, _raw_parts(m01))
            save(probe_sheet, "motion_probe_sheet.png")
            for r in probes:
                LOG.info("   %-20s %-12s max gap completed %4d px | raw %4d px", r["probe"], r["status"],
                         r["max_completed_gap_pixels"], r["max_raw_gap_pixels"])

        LOG.info("-- Validation")
        val = validator.validate(m01, cfg, meta, parts, mode_a, comp_stats, probes, targets_info, root, list(previews.values()))
        report = {
            "schema_version": "1.0.0",
            "overall_status": val["overall_status"],
            "status_counts": val["counts"],
            "module01_revalidation": m01.checks,
            "per_part": {n: {"original_pixels": int(r.original_mask.sum()), "reconstructed_pixels": int(r.new_mask.sum()),
                             "method": cfg["parts"][n]["method"], "confidence": cfg["parts"][n]["confidence"],
                             "targets": r.targets, "seam_continuity": continuity(r.rgba, r.original_mask, r.new_mask),
                             "palette": palette(m01.source, m01.masks[n], cfg["global"]["lineart_luminance_threshold"]),
                             "outline": measure_stroke(m01, n)} for n, r in results.items()},
            "idle_actual_layer_composite": comp_stats,
            "motion_probe": probes,
            "boundary_classification": cls_report,
            "checks": val["checks"],
            "previews": previews,
        }
        write_json(root / "metadata" / "reconstruction_report.json", report)
    except ReconError as exc:
        LOG.error("FAILED: %s", exc)
        return 1
    LOG.info("Done in %.1fs | %s | %s", time.time() - t0, val["overall_status"], val["counts"])
    return {"PASS": 0, "NEEDS_REVIEW": 3, "FAIL": 2}[val["overall_status"]]


if __name__ == "__main__":
    sys.exit(run())
