"""Self-test of validate_overlap.py with SYNTHETIC disc 'characters' (not Godot output)."""
import json, subprocess, sys
from pathlib import Path
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
COL = [(255, 0, 0), (0, 255, 0), (0, 0, 255)]


def disc(p, r=60, size=(640, 360)):
    yy, xx = np.mgrid[0:size[1], 0:size[0]]
    return (xx - p[0]) ** 2 + (yy - p[1] + r) ** 2 <= r * r


def write(src, tag, pos, wrong):
    n = len(pos)
    masks = [disc(p) for p in pos]
    order = sorted(range(n), key=lambda i: (pos[i][1], i))          # back to front
    if wrong:
        order = order[::-1]
    idimg = np.zeros((360, 640, 4), np.uint8)
    for i in order:
        idimg[masks[i]] = (*COL[i], 255)
    Image.fromarray(idimg).save(src / f"{tag}_id.png")
    Image.fromarray(np.dstack([idimg[..., :3], np.full((360, 640), 255, np.uint8)])[..., :3]).save(src / f"{tag}_color.png")
    for i in range(n):
        s = np.zeros((360, 640, 4), np.uint8)
        s[masks[i]] = (*COL[i], 255)
        Image.fromarray(s).save(src / f"{tag}_solo{i}.png")
    return {"positions": [list(p) for p in pos]}


def build(tmp, sorted_wrong):
    src = tmp / "overlap"
    src.mkdir(parents=True, exist_ok=True)
    cases = {"A": [(280, 300), (345, 312)], "B": [(250, 285), (320, 330), (385, 305)], "D": [(290, 310), (350, 310)]}
    man = {"cases": {}}
    for k, pos in cases.items():
        for m in ("naive", "sorted"):
            man["cases"][f"{k}_{m}"] = write(src, f"case_{k}_{m}", pos, m == "naive" or sorted_wrong)
    for m in ("naive", "sorted"):
        for f in range(24):
            y = 270 + 80 * f / 23
            t = f"case_C_{m}_f{f:02d}"
            man["cases"][t] = write(src, t, [(310, 310), (350, y)], m == "naive" or sorted_wrong)
    (src / "overlap_manifest.json").write_text(json.dumps(man))
    return subprocess.run([sys.executable, str(ROOT / "tools/character_factory/character_assembly/validate_overlap.py"),
                           "--src", str(src), "--out-dir", str(tmp)], capture_output=True, text=True)


def test_correct_order_passes(tmp_path):
    r = build(tmp_path, sorted_wrong=False)
    out = json.loads((tmp_path / "overlap_validation.json").read_text())
    assert r.returncode == 0 and out["status"] == "PASS", r.stderr
    assert out["summary"]["A_naive"]["violation_px"] > 0 and out["gif_frames_reopened"] == 24


def test_wrong_order_fails(tmp_path):
    r = build(tmp_path, sorted_wrong=True)
    assert r.returncode == 1
