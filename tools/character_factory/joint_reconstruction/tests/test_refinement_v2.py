"""Module 02.1 tests. Run from the project root:
    python -m pytest tools/character_factory/joint_reconstruction/tests/test_refinement_v2.py -q"""
from __future__ import annotations

import hashlib
import json
import shutil
import sys
from pathlib import Path

import numpy as np
import pytest

HERE = Path(__file__).resolve().parent
PKG = HERE.parent
sys.path.insert(0, str(PKG))

import adaptive_geometry as ag  # noqa: E402
import main  # noqa: E402

BASE = PKG.parents[2] / "assets" / "characters" / "base"
needs_v1 = pytest.mark.skipif(not (BASE / "metadata" / "body_parts_completed.json").is_file(), reason="Module 02 v1 output missing")


def test_cap_stays_inside_allowed_and_connected():
    h = w = 200
    orig = np.zeros((h, w), bool); orig[100:180, 80:120] = True
    allowed = np.zeros((h, w), bool); allowed[40:100, 50:150] = True
    base = np.zeros((h, w), bool); base[90:100, 80:120] = True
    reg = ag.cap_region(base, orig, allowed, (100, 95), (0, -1), 40.0, kr=0.9, kd=0.9, cs=0.2)
    assert reg.any()
    assert not (reg & ~allowed).any()
    assert not (reg & orig).any()
    ys, xs = np.nonzero(reg)
    assert xs.min() >= 80 - 6 and xs.max() <= 120 + 6          # not wider than the limb (+ smoothing)


def test_exposure_only_where_occluder_moves_away():
    import cv2
    h = w = 120
    new = np.zeros((h, w), bool); new[40:60, 40:80] = True
    final = new.copy()
    occ = np.zeros((h, w), np.float32); occ[30:70, 30:90] = 1.0
    assert not ag.exposure(new, final, occ, [None], False, np.ones((h, w), np.uint8), 10).any()
    M = np.float32([[1, 0, 25], [0, 1, 0]])                      # occluder slides right by 25 px
    exp = ag.exposure(new, final, occ, [M], False, np.ones((h, w), np.uint8), 10)
    assert exp[:, :50].any() and not exp[:, 70:].any()


@needs_v1
def test_v2_end_to_end_versioned_and_safe(tmp_path):
    root = tmp_path / "base"
    for d in ("source", "parts_raw", "parts_full_canvas", "metadata", "debug", "parts_completed", "reconstruction_masks"):
        shutil.copytree(BASE / d, root / d, ignore=shutil.ignore_patterns("reconstruction_v2", "*_v2.json"))
    guard = {p: hashlib.sha256(p.read_bytes()).hexdigest()
             for d in ("source", "parts_raw", "parts_completed") for p in (root / d).rglob("*.png")}
    assert main.run(["--base", str(root), "--version", "v2", "--no-gif"]) in (0, 3)
    for p, hsh in guard.items():                                  # Module 01 + v1 baseline untouched
        assert hashlib.sha256(p.read_bytes()).hexdigest() == hsh
    rep = json.loads((root / "metadata" / "reconstruction_report_v2.json").read_text())
    assert rep["status_counts"]["FAIL"] == 0
    idle = rep["idle"]["v2"]
    assert idle["silhouette_added_pixels"] == 0 and idle["silhouette_lost_pixels"] == 0
    assert idle["ground_contact_unchanged"] and idle["unexplained_pixels"] == 0
    assert (root / "parts_completed_v2").is_dir()
