#!/usr/bin/env python3
"""Pack Godot-rendered pose/motion frames (tests/auto_skeleton/pose_probe.gd) into sheets and GIFs, then reopen every
GIF with Pillow (S27). Python draws only labels/layout; every character pixel comes from Godot renders."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

MOTIONS = {"head_tilt": "skeleton_head_tilt.gif", "arm_bend": "skeleton_arm_bend.gif",
           "leg_bend": "skeleton_leg_bend.gif", "full_pose_transition": "skeleton_full_pose_transition.gif"}
SHEETS = {"skeleton": ("skeleton_pose_probe_sheet.png", "SKELETON ONLY (Godot Skeleton2D)"),
          "overlay": ("skeleton_overlay_pose_sheet.png", "SKELETON OVERLAY on rigid textures"),
          "rigid": ("rigid_attachment_probe_sheet.png", "RIGID ATTACHMENT preview - textures are NOT skinned (no mesh before Module 05)")}


def font(sz):
    for f in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"):
        if Path(f).is_file():
            return ImageFont.truetype(f, sz)
    return ImageFont.load_default()


def label(im: Image.Image, text: str, sz: int = 18) -> Image.Image:
    im = im.convert("RGB")
    d = ImageDraw.Draw(im)
    f = font(sz)
    w = d.textlength(text, font=f)
    d.rectangle([0, 0, w + 12, sz + 10], fill=(20, 20, 20))
    d.text((6, 4), text, fill=(255, 255, 255), font=f)
    return im


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", type=Path, default=Path("tests/auto_skeleton/results/pose_probe"))
    ap.add_argument("--out", type=Path, default=Path("tests/auto_skeleton/results"))
    a = ap.parse_args()
    mp = a.src / "pose_probe_manifest.json"
    if not mp.is_file():
        rep = {"status": "NOT_TESTED", "reason": f"{mp} missing - run pose_probe.gd in Godot"}
        (a.out / "skeleton_gif_validation.json").write_text(json.dumps(rep, indent=2))
        print(json.dumps(rep))
        return 2
    man = json.loads(mp.read_text())
    # sheets: 5 columns x 3 rows (P00..P14)
    for mode, (fname, title) in SHEETS.items():
        tiles = [label(Image.open(a.src / f"{p['id']}_{mode}.png"), f"{p['id']} {p['name']}") for p in man["poses"]]
        tw, th = tiles[0].size
        cols = 5
        rows = (len(tiles) + cols - 1) // cols
        sheet = Image.new("RGB", (cols * tw, rows * th + 50), (255, 255, 255))
        d = ImageDraw.Draw(sheet)
        d.text((12, 12), title, fill=(0, 0, 0), font=font(24))
        for i, t in enumerate(tiles):
            sheet.paste(t, ((i % cols) * tw, 50 + (i // cols) * th))
        sheet.save(a.out / fname)
    # GIFs
    rep = {"status": "PASS", "files": {}}
    for mo, gname in MOTIONS.items():
        n = man["motions"][mo]["frames"]
        frames = [label(Image.open(a.src / f"{mo}_f{f:02d}.png"), f"{mo}  (rigid textures, skeleton overlay)", 15) for f in range(n)]
        pal = frames[n // 4].quantize(255)
        q = [fr.quantize(palette=pal, dither=Image.Dither.NONE) for fr in frames]
        q[0].save(a.out / gname, save_all=True, append_images=q[1:], duration=60, loop=0, optimize=False, disposal=2)
        g = Image.open(a.out / gname)
        hashes, rest_like = set(), 0
        first = None
        for i in range(g.n_frames):
            g.seek(i)
            b = g.convert("RGB").tobytes()
            h = hashlib.md5(b).hexdigest()
            hashes.add(h)
            first = first or h
            rest_like += h == first
        ok = g.n_frames >= 24 and len(hashes) >= 12 and len(hashes) > 1
        rep["files"][gname] = {"n_frames": g.n_frames, "distinct_frames": len(hashes), "frames_equal_to_first": rest_like,
                               "godot_distinct_pose_states": man["motions"][mo]["distinct_pose_states"], "passed": ok,
                               "sha256": hashlib.sha256((a.out / gname).read_bytes()).hexdigest()}
        if not ok:
            rep["status"] = "FAIL"
    rep["criterion"] = ">= 24 real frames, >= 12 distinct frames, not only rest pose; reopened with Pillow"
    (a.out / "skeleton_gif_validation.json").write_text(json.dumps(rep, indent=2))
    print(json.dumps({k: {kk: vv for kk, vv in v.items() if kk != "sha256"} for k, v in rep["files"].items()}, indent=1))
    print("status", rep["status"])
    return 0 if rep["status"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
