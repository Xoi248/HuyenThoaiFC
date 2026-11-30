#!/usr/bin/env python3
"""Huyen Thoai FC — Character Factory — Module 01: Auto Body Splitter.

Usage (from the project root):
    python tools/character_factory/body_splitter/main.py \
        --input assets/characters/base/source/base_idle_34.png \
        --output assets/characters/base

Exit codes: 0 = all checks passed, 2 = ran but validation failed, 1 = error.
"""
from __future__ import annotations

import argparse
import shutil
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from common import LOG, SplitterError, load_config, setup_logging, write_json  # noqa: E402
import image_analyzer  # noqa: E402
import joint_analyzer  # noqa: E402
import mask_generator  # noqa: E402
import metadata_generator  # noqa: E402
import part_extractor  # noqa: E402
import preview_generator  # noqa: E402
import reconstruction  # noqa: E402
import region_detector  # noqa: E402
import validator  # noqa: E402

GENERATED_DIRS = ["parts_raw", "parts_full_canvas", "metadata", "debug"]


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="Split the Chibi body base into 10 parts (Module 01).")
    ap.add_argument("--input", required=True, type=Path, help="Source PNG with real alpha (never modified)")
    ap.add_argument("--output", required=True, type=Path, help="Output root, e.g. assets/characters/base")
    ap.add_argument("--config", type=Path, default=HERE / "config.json", help="Segmentation profile")
    ap.add_argument("--verbose", action="store_true")
    return ap.parse_args(argv)


def _prepare_output(out_root: Path, src_path: Path) -> None:
    out_root.mkdir(parents=True, exist_ok=True)
    src_res = src_path.resolve()
    for d in GENERATED_DIRS:
        target = (out_root / d).resolve()
        if src_res.is_relative_to(target):
            raise SplitterError(f"Refusing to clean {target}: the source image lives inside it")
        if target.exists():
            shutil.rmtree(target)  # only generated folders; stale results must not survive a re-run
        target.mkdir(parents=True)


def run(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    setup_logging(args.verbose)
    t0 = time.time()
    try:
        cfg = load_config(args.config)
        LOG.info("== Module 01 Auto Body Splitter | profile=%s", cfg["profile_name"])

        LOG.info("-- 6.1 Image analysis")
        src, profile = image_analyzer.analyze(args.input, cfg)
        _prepare_output(args.output, args.input)

        LOG.info("-- 6.2 Region detection")
        regions = region_detector.detect(src, profile)

        LOG.info("-- 6.3 Pixel ownership")
        own = mask_generator.build(src, profile, regions)

        LOG.info("-- 6.4 Part extraction")
        extracted = part_extractor.extract(src, profile, own, args.output)
        metadata_generator.body_parts(src, profile, extracted, args.output)

        LOG.info("-- 6.5 Joint boundary analysis")
        joints = joint_analyzer.analyze(src, profile, own, regions, args.output)
        metadata_generator.joint_boundaries(src, joints, args.output)

        LOG.info("-- 6.6 Reconstruction test (from files on disk)")
        recon = reconstruction.rebuild(args.output)

        LOG.info("-- 6.7 Previews")
        previews = preview_generator.generate(src, profile, own, regions, recon, joints, args.output)

        LOG.info("-- Validation")
        report = validator.validate(src, profile, own, recon, args.output, previews)
        write_json(args.output / "debug" / "segmentation_report.json",
                   {"region_detection": regions.report, "ownership": own.report, "previews": previews})
    except SplitterError as exc:
        LOG.error("FAILED: %s", exc)
        return 1

    LOG.info("Done in %.1fs | checks %d/%d | report: %s", time.time() - t0,
             report["automated_checks_passed"], report["automated_checks_total"],
             args.output / "debug" / "validation_report.json")
    if not report["overall_passed"]:
        LOG.error("Validation FAILED — module is NOT complete.")
        return 2
    LOG.info("Validation PASSED (still review debug/boundary_overlay.png visually).")
    return 0


if __name__ == "__main__":
    sys.exit(run())
