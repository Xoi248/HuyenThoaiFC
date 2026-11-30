"""End-to-end and unit tests for Module 01.

Run from the project root:  python -m pytest tools/character_factory/body_splitter/tests -q
"""
from __future__ import annotations

import hashlib
import json
import shutil
import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

HERE = Path(__file__).resolve().parent
PKG = HERE.parent
sys.path.insert(0, str(PKG))

import main  # noqa: E402
from common import SplitterError, load_config  # noqa: E402
import image_analyzer  # noqa: E402

PROJECT = PKG.parents[2]
SOURCE = PROJECT / "assets" / "characters" / "base" / "source" / "base_idle_34.png"
needs_source = pytest.mark.skipif(not SOURCE.is_file(), reason="base_idle_34.png not present")


def _digest(root: Path) -> dict[str, str]:
    out = {}
    for p in sorted(root.rglob("*")):
        if p.is_file() and p.suffix == ".png":
            out[str(p.relative_to(root))] = hashlib.sha256(p.read_bytes()).hexdigest()
    meta = json.loads((root / "metadata" / "body_parts.json").read_text())
    meta.pop("generated_at")
    out["body_parts.json"] = hashlib.sha256(json.dumps(meta, sort_keys=True).encode()).hexdigest()
    return out


@needs_source
def test_full_pipeline_passes_and_is_deterministic(tmp_path):
    src_hash = hashlib.sha256(SOURCE.read_bytes()).hexdigest()
    out1, out2 = tmp_path / "run1", tmp_path / "run2"
    assert main.run(["--input", str(SOURCE), "--output", str(out1)]) == 0
    assert main.run(["--input", str(SOURCE), "--output", str(out2)]) == 0
    # re-run into the same folder must also work (stale outputs are replaced)
    assert main.run(["--input", str(SOURCE), "--output", str(out1)]) == 0

    report = json.loads((out1 / "debug" / "validation_report.json").read_text())
    assert report["overall_passed"]
    assert report["pixel_stats"]["missing_pixels"] == 0
    assert report["pixel_stats"]["duplicated_pixels"] == 0
    assert report["pixel_stats"]["changed_rgba_pixels"] == 0
    assert _digest(out1) == _digest(out2)
    assert hashlib.sha256(SOURCE.read_bytes()).hexdigest() == src_hash


@needs_source
def test_parts_rebuild_source_exactly(tmp_path):
    out = tmp_path / "o"
    assert main.run(["--input", str(SOURCE), "--output", str(out)]) == 0
    meta = json.loads((out / "metadata" / "body_parts.json").read_text())
    src = np.array(Image.open(SOURCE))
    canvas = np.zeros_like(src)
    count = np.zeros(src.shape[:2], int)
    for p in meta["parts"]:
        crop = np.array(Image.open(out / p["texture_path"]))
        vis = crop[..., 3] > 0
        canvas[p["y"]:p["y"] + p["height"], p["x"]:p["x"] + p["width"]][vis] = crop[vis]
        count[p["y"]:p["y"] + p["height"], p["x"]:p["x"] + p["width"]] += vis
    assert count.max() == 1
    stray = np.array(Image.open(out / "debug" / "stray_noise_excluded.png"))[..., 3] > 0
    vis_src = (src[..., 3] > 0) & ~stray
    assert np.array_equal(canvas[vis_src], src[vis_src])
    assert (count[vis_src] == 1).all()
    assert src[stray][..., 3].max() <= 2  # only invisible noise is excluded


def test_rejects_image_without_alpha(tmp_path):
    p = tmp_path / "opaque.png"
    rgb = np.full((64, 64, 3), 255, np.uint8)
    rgb[::8, ::8] = 200  # checkerboard-ish
    Image.fromarray(rgb).save(p)
    with pytest.raises(SplitterError):
        image_analyzer.analyze(p, load_config(PKG / "config.json"))


def test_rejects_fully_opaque_rgba(tmp_path):
    p = tmp_path / "opaque_rgba.png"
    arr = np.full((1254, 1254, 4), 255, np.uint8)
    Image.fromarray(arr).save(p)
    with pytest.raises(SplitterError):
        image_analyzer.analyze(p, load_config(PKG / "config.json"))


def test_missing_input_returns_error_code(tmp_path):
    assert main.run(["--input", str(tmp_path / "nope.png"), "--output", str(tmp_path / "o")]) == 1


def test_config_requires_ten_parts(tmp_path):
    cfg = json.loads((PKG / "config.json").read_text())
    cfg["parts"] = cfg["parts"][:9]
    p = tmp_path / "c.json"
    p.write_text(json.dumps(cfg))
    with pytest.raises(SplitterError):
        load_config(p)
