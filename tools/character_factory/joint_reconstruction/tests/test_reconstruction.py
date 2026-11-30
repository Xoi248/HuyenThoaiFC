"""Module 02 tests. Run from the project root:
    python -m pytest tools/character_factory/joint_reconstruction/tests -q
The end-to-end tests work on a temporary COPY of the Module 01 output, never on the real folder."""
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

import contour_reconstructor as cr  # noqa: E402
import main  # noqa: E402
from common import ReconError  # noqa: E402

BASE = PKG.parents[2] / "assets" / "characters" / "base"
needs_m01 = pytest.mark.skipif(not (BASE / "metadata" / "body_parts.json").is_file(), reason="Module 01 output missing")


def _copy_m01(dst: Path) -> Path:
    root = dst / "base"
    for d in ("source", "parts_raw", "parts_full_canvas", "metadata", "debug"):
        shutil.copytree(BASE / d, root / d, ignore=shutil.ignore_patterns("reconstruction", "body_parts_completed.json",
                                                                          "reconstruction_report.json"))
    return root


def _hashes(root: Path) -> dict[str, str]:
    out = {}
    for d in ("parts_completed", "reconstruction_masks"):
        for p in sorted((root / d).rglob("*.png")):
            out[str(p.relative_to(root))] = hashlib.sha256(p.read_bytes()).hexdigest()
    return out


@needs_m01
def test_end_to_end_no_fail_and_deterministic(tmp_path):
    r1 = _copy_m01(tmp_path / "a")
    r2 = _copy_m01(tmp_path / "b")
    m01_hash = {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in (r1 / "parts_raw").glob("*.png")}
    assert main.run(["--base", str(r1)]) in (0, 3)          # PASS or NEEDS_REVIEW, never FAIL
    assert main.run(["--base", str(r2)]) in (0, 3)
    assert _hashes(r1) == _hashes(r2)
    assert main.run(["--base", str(r1)]) in (0, 3)          # re-run in place
    for p, h in m01_hash.items():                            # Module 01 untouched
        assert hashlib.sha256(p.read_bytes()).hexdigest() == h

    rep = json.loads((r1 / "metadata" / "reconstruction_report.json").read_text())
    assert rep["status_counts"]["FAIL"] == 0
    comp = rep["idle_actual_layer_composite"]
    assert comp["unexplained_pixels"] == 0
    assert comp["silhouette_added_pixels"] == 0 and comp["silhouette_lost_pixels"] == 0

    # original pixels inside every completed texture are bit-exact copies of parts_raw
    meta = json.loads((r1 / "metadata" / "body_parts_completed.json").read_text())
    for p in meta["parts"]:
        comp_img = np.array(Image.open(r1 / p["completed_texture_path"]))
        raw = np.array(Image.open(r1 / p["raw_texture_path"]))
        ox, oy = p["raw_offset_inside_completed"]
        window = comp_img[oy:oy + raw.shape[0], ox:ox + raw.shape[1]]
        vis = raw[..., 3] > 0
        assert np.array_equal(window[vis], raw[vis]), p["name"]
        orig = np.array(Image.open(r1 / p["original_visible_mask_path"])) > 0
        new = np.array(Image.open(r1 / p["reconstruction_mask_path"])) > 0
        assert not (orig & new).any()
        assert np.array_equal(comp_img[..., 3] > 0, orig | new)


def test_tube_continues_side_outlines_without_end_cap():
    """Synthetic limb: white tube with 6 px black side outlines, its bottom hidden by a front part.
    The extension must continue both side outlines and must not draw a horizontal line."""
    h, w = 200, 200
    limb = np.zeros((h, w, 4), np.uint8)
    limb[20:120, 70:130] = (240, 240, 245, 255)
    limb[20:120, 70:76] = (20, 10, 5, 255)
    limb[20:120, 124:130] = (20, 10, 5, 255)
    mask = limb[..., 3] > 0
    allowed = np.zeros((h, w), bool)
    allowed[110:190, 40:160] = True                          # front part covering the bottom
    allowed &= ~mask
    bx = np.arange(70, 130); by = np.full_like(bx, 119)
    p = {"name": "synthetic", "overlap_ratio": 0.5, "overlap_min_px": 10, "overlap_max_px": 40,
         "reference_gap_px": 2, "fit_window_px": 20, "reference_slices": 5, "edge_fit": "linear",
         "s_pad_px": 20, "edge_zone_px": 10, "sides": {"low": "exterior", "high": "exterior"}}
    res = cr.tube_extrapolate(limb, mask, (bx, by), allowed, [0, 1], p, lambda v: v)
    assert res.mask.any()
    rows = range(125, 145)
    for y in rows:
        assert res.rgba[y, 72, 0] < 60 and res.rgba[y, 127, 0] < 60     # outlines continue
        assert res.rgba[y, 100, 0] > 200                                  # middle stays white
    assert res.rgba[150 - 1, 100, 0] > 200                                # no dark end cap line
    assert not res.mask[:110].any()                                       # only under the occluder


def test_occluder_must_be_in_front():
    from overlap_generator import allowed_region

    class Fake:
        owner = np.zeros((4, 4), np.int16)
        masks = {"a": np.zeros((4, 4), bool), "b": np.zeros((4, 4), bool)}
        alpha = np.zeros((4, 4), np.uint8)

        def z(self, n):
            return {"a": 5, "b": 1}[n]

    with pytest.raises(ReconError):
        allowed_region(Fake(), "a", ["b"], 240)
