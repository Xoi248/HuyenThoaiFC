#!/usr/bin/env python3
"""Test 13 — GIF validation on the files ON DISK (never on in-memory frame lists).

For every motion GIF: n_frames (Pillow), distinct decoded frames, per-frame durations, optional ffprobe
frame count, sha256 (so a copy on another machine can be compared byte-for-byte).

    python tools/character_factory/character_assembly/validate_gifs.py --gifs assets/characters/base/debug/reconstruction_v2/gifs
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image

REQUIRED = ["head_tilt_test.gif", "arm_near_swing_test.gif", "arm_far_swing_test.gif", "leg_near_swing_test.gif",
            "leg_far_swing_test.gif", "ankle_test.gif", "upper_body_bounce_test.gif"]


def check(path: Path, min_frames: int) -> dict:
    with Image.open(path) as im:
        n = im.n_frames
        hashes, durs = set(), []
        for i in range(n):
            im.seek(i)
            hashes.add(hashlib.md5(im.convert("RGB").tobytes()).hexdigest())
            durs.append(im.info.get("duration"))
    out = {"n_frames": n, "distinct_frames": len(hashes), "durations_ms": sorted(set(durs)),
           "sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "bytes": path.stat().st_size}
    if shutil.which("ffprobe"):
        r = subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0", "-show_entries",
                            "stream=nb_read_frames", "-of", "csv=p=0", str(path)], capture_output=True, text=True)
        out["ffprobe_frames"] = int(r.stdout.strip() or 0)
    out["passed"] = n >= min_frames and len(hashes) >= min_frames
    return out


def main(argv=None) -> int:
    a = argparse.ArgumentParser()
    a.add_argument("--gifs", type=Path, required=True)
    a.add_argument("--min-frames", type=int, default=24)
    a.add_argument("--out", type=Path)
    args = a.parse_args(argv)
    res = {}
    for name in REQUIRED:
        p = args.gifs / name
        res[name] = check(p, args.min_frames) if p.is_file() else {"passed": False, "error": "missing"}
        r = res[name]
        print(f"{name:28s} {'PASS' if r['passed'] else 'FAIL'}  frames={r.get('n_frames')} distinct={r.get('distinct_frames')} "
              f"ffprobe={r.get('ffprobe_frames')} sha256={r.get('sha256', '')[:12]}")
    ok = all(r["passed"] for r in res.values())
    report = {"min_frames": args.min_frames, "passed": ok, "files": res}
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(report, indent=2))
    return 0 if ok else 2


if __name__ == "__main__":
    sys.exit(main())
