#!/usr/bin/env python3
"""Module 05.1 - pack the Godot hip motion frames (tests/auto_mesh/hip_deformation_probe.gd) into
hip_near_swing_test.gif / hip_near_combined_pose_test.gif, reopen them with Pillow and zip the ORIGINAL GIF bytes
into module05_1_motion.zip (stored, sha256 verified). Python adds labels/layout only."""
from __future__ import annotations

import hashlib
import json
import sys
import zipfile
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pack_mesh_motion import label  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]
SRC = ROOT / "tests/auto_mesh/results_v1_1/hip"
OUT = ROOT / "tests/auto_mesh/results_v1_1"
GIFS = {"hip_swing": "hip_near_swing_test.gif", "combined": "hip_near_combined_pose_test.gif"}
PANELS = [("rigid_v2", "rigid V2 (M04)"), ("mesh_v1", "v1 + hip weights (before)"), ("mesh_v11", "v1.1 hip weights (05.1)"), ("mesh_v11_skeleton", "v1.1 + skeleton")]


def main() -> int:
    man = json.loads((SRC / "hip_manifest.json").read_text())
    rep = {"status": "PASS", "criterion": ">= 48 saved frames, >= 24 distinct, duration > 0, reopened with Pillow", "source": "Godot 4.7.2 renders (" + man.get("adapter", "") + ")",
           "weights_note": man.get("note"), "files": {}}
    for mo, gname in GIFS.items():
        n = man["motions"][mo]["frames"]
        frames = []
        for f in range(n):
            ps = [label(Image.open(SRC / f"motion_{mo}_f{f:02d}_{k}.png"), t, 13) for k, t in PANELS]
            fr = Image.new("RGB", (sum(p.width for p in ps) + 6 * (len(ps) - 1), ps[0].height), (255, 255, 255))
            x = 0
            for p in ps:
                fr.paste(p, (x, 0))
                x += p.width + 6
            frames.append(fr)
        pal = frames[n // 4].quantize(255)
        q = [fr.quantize(palette=pal, dither=Image.Dither.NONE) for fr in frames]
        q[0].save(OUT / gname, save_all=True, append_images=q[1:], duration=60, loop=0, optimize=False, disposal=2)
        g = Image.open(OUT / gname)
        hs, durs = set(), []
        for i in range(g.n_frames):
            g.seek(i)
            hs.add(hashlib.md5(g.convert("RGB").tobytes()).hexdigest())
            durs.append(g.info.get("duration", 0))
        ok = g.n_frames >= 48 and len(hs) >= 24 and min(durs) > 0
        rep["files"][gname] = {"n_frames": g.n_frames, "distinct_frames": len(hs), "frame_duration_ms": durs[0], "total_duration_ms": int(sum(durs)),
                               "size": list(g.size), "panels": [t for _, t in PANELS], "passed": ok, "sha256": hashlib.sha256((OUT / gname).read_bytes()).hexdigest()}
        if not ok:
            rep["status"] = "FAIL"
    (OUT / "module05_1_gif_validation.json").write_text(json.dumps(rep, indent=2))
    zp = OUT / "module05_1_motion.zip"
    with zipfile.ZipFile(zp, "w", compression=zipfile.ZIP_STORED) as z:
        for gname in rep["files"]:
            z.write(OUT / gname, gname)
        z.write(OUT / "module05_1_gif_validation.json", "module05_1_gif_validation.json")
    with zipfile.ZipFile(zp) as z:
        for gname, info in rep["files"].items():
            assert hashlib.sha256(z.read(gname)).hexdigest() == info["sha256"]
    for k, v in rep["files"].items():
        print(k, {kk: vv for kk, vv in v.items() if kk not in ("sha256", "panels")}, v["sha256"][:16])
    print("status", rep["status"], zp)
    return 0 if rep["status"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
