"""Self-test of validate_render.compare() with SYNTHETIC inputs (not Godot output)."""
import sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools/character_factory/character_assembly"))
import validate_render as vr

REF = Path(__file__).resolve().parents[2] / "assets/characters/base/debug/reconstruction_v2/idle_assembly_composite_v2.png"


def test_identical_passes():
    r = vr.load_rgba(REF)
    res = vr.compare(r.copy(), r)
    assert res["status"] == "PASS" and res["position"]["best_shift_px"] == [0, 0]


def test_shift_detected():
    r = vr.load_rgba(REF)
    res = vr.compare(vr.shift(r, 2, -1), r)
    assert res["position"]["best_shift_px"] == [-2, 1] and res["status"] == "FAIL"


def test_premultiplied_detected_and_not_a_failure():
    r = vr.load_rgba(REF)
    g = r.copy()
    g[..., :3] = np.round(g[..., :3] * g[..., 3:4] / 255.0)
    res = vr.compare(g, r)
    assert res["blending"]["godot_output_looks"] == "premultiplied"
    assert res["opaque"]["ok"] and res["silhouette"]["ok"]


def test_color_bias_reported_as_import():
    r = vr.load_rgba(REF)
    g = r.copy()
    g[..., :3] = np.clip(g[..., :3] + 6, 0, 255)
    res = vr.compare(g, r)
    assert not res["import"]["ok"] and not res["opaque"]["ok"]
