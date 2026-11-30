#!/usr/bin/env python3
"""Pack Godot deformation renders (tests/auto_mesh/deformation_smoke_test.gd) into mesh_deformation_probe_sheet.png and
the motion GIFs; reopen every GIF with Pillow (M29) and zip the ORIGINAL GIF bytes + report into mesh_motion.zip.
Python adds labels/layout only; every character pixel is a Godot render."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import zipfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

GIFS = {"arm_near": "mesh_arm_near_test.gif", "leg_near": "mesh_leg_near_test.gif", "torso": "mesh_torso_test.gif"}


def font(sz):
    f = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
    return ImageFont.truetype(f, sz) if Path(f).is_file() else ImageFont.load_default()


def label(im, text, sz=16):
    im = im.convert("RGB")
    d = ImageDraw.Draw(im)
    f = font(sz)
    d.rectangle([0, 0, d.textlength(text, font=f) + 12, sz + 10], fill=(20, 20, 20))
    d.text((6, 4), text, fill=(255, 255, 255), font=f)
    return im


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", type=Path, default=Path("tests/auto_mesh/results/deform"))
    ap.add_argument("--out", type=Path, default=Path("tests/auto_mesh/results"))
    a = ap.parse_args()
    mp = a.src / "deform_manifest.json"
    if not mp.is_file():
        rep = {"status": "NOT_TESTED", "reason": "deformation renders missing"}
        (a.out / "mesh_gif_validation.json").write_text(json.dumps(rep, indent=2))
        return 2
    man = json.loads(mp.read_text())
    # probe sheet: one row per part, 6 angles, each cell rigid | mesh
    rows = []
    for pid, pr in man["probes"].items():
        cells = []
        for ang in pr["angles"]:
            r = Image.open(a.src / f"probe_{pid}_{ang:02d}_rigid.png").convert("RGB")
            m = Image.open(a.src / f"probe_{pid}_{ang:02d}_mesh.png").convert("RGB")
            shown = ang * pr["torso_angle_scale"]
            pair = Image.new("RGB", (r.width * 2 + 4, r.height), (255, 255, 255))
            pair.paste(label(r, f"{pid} {shown:.0f}° rigid", 14), (0, 0))
            pair.paste(label(m, f"{pid} {shown:.0f}° mesh", 14), (r.width + 4, 0))
            cells.append(pair.resize((pair.width // 2, pair.height // 2), Image.LANCZOS))
        rows.append(cells)
    cw, chh = rows[0][0].size
    sheet = Image.new("RGB", (cw * 6 + 7 * 8, chh * len(rows) + 60 + 8 * len(rows)), (255, 255, 255))
    d = ImageDraw.Draw(sheet)
    d.text((10, 14), "Deformation smoke test (Godot 4.7.2 renders) - left: rigid Module 04 | right: Polygon2D two-bone TEMPORARY weights (not production)", fill=(0, 0, 0), font=font(18))
    for r_i, cells in enumerate(rows):
        for c_i, c in enumerate(cells):
            sheet.paste(c, (8 + c_i * (cw + 8), 60 + r_i * (chh + 8)))
    sheet.save(a.out / "mesh_deformation_probe_sheet.png")
    # GIFs
    rep = {"status": "PASS", "criterion": ">= 48 saved frames, >= 24 distinct, reopened with Pillow", "files": {}}
    names = {"rigid": "rigid (Module 04)", "mesh": "mesh (Module 05)", "mesh_skeleton": "mesh + skeleton"}
    for mo, gname in GIFS.items():
        if mo not in man["motions"]:
            continue
        n = man["motions"][mo]["frames"]
        frames = []
        for f in range(n):
            panels = [label(Image.open(a.src / f"motion_{mo}_f{f:02d}_{w}.png"), names[w], 15) for w in ("rigid", "mesh", "mesh_skeleton")]
            fr = Image.new("RGB", (sum(p.width for p in panels) + 16, panels[0].height), (255, 255, 255))
            x = 0
            for p in panels:
                fr.paste(p, (x, 0))
                x += p.width + 8
            frames.append(fr)
        pal = frames[n // 4].quantize(255)
        q = [fr.quantize(palette=pal, dither=Image.Dither.NONE) for fr in frames]
        q[0].save(a.out / gname, save_all=True, append_images=q[1:], duration=60, loop=0, optimize=False, disposal=2)
        g = Image.open(a.out / gname)
        hashes, durs = set(), []
        for i in range(g.n_frames):
            g.seek(i)
            hashes.add(hashlib.md5(g.convert("RGB").tobytes()).hexdigest())
            durs.append(g.info.get("duration", 0))
        ok = g.n_frames >= 48 and len(hashes) >= 24
        rep["files"][gname] = {"n_frames": g.n_frames, "distinct_frames": len(hashes), "frame_duration_ms": durs[0],
                               "total_duration_ms": int(sum(durs)), "size": list(g.size), "passed": ok,
                               "sha256": hashlib.sha256((a.out / gname).read_bytes()).hexdigest()}
        rep["status"] = rep["status"] if ok else "FAIL"
    (a.out / "mesh_gif_validation.json").write_text(json.dumps(rep, indent=2))
    zp = a.out / "mesh_motion.zip"
    with zipfile.ZipFile(zp, "w", compression=zipfile.ZIP_STORED) as z:
        for gname in rep["files"]:
            z.write(a.out / gname, gname)
        z.write(a.out / "mesh_gif_validation.json", "mesh_gif_validation.json")
    with zipfile.ZipFile(zp) as z:            # verify the zipped bytes are the original GIF bytes
        for gname, info in rep["files"].items():
            assert hashlib.sha256(z.read(gname)).hexdigest() == info["sha256"]
    for k, v in rep["files"].items():
        print(k, {kk: vv for kk, vv in v.items() if kk != "sha256"}, v["sha256"][:16])
    print("status", rep["status"], "->", zp)
    return 0 if rep["status"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
