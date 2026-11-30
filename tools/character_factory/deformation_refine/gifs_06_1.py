#!/usr/bin/env python3
"""Module 06.1 - 14 GIFs from the REAL Godot frames of motions_06_1.py (no drawing, no post-editing of the character pixels:
frames are pasted side by side, labels are drawn in a separate header band). Each GIF: Module 06 (left) | Module 06.1 (right),
header = motion, frame, joint angles, class, per-frame measured visible gap of both. Validated with Pillow afterwards.
  python3 gifs_06_1.py --final v12_w2 --out review/module06_1/gifs"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
RES = ROOT / "tests/deformation_refine/results"
GIFS = {"elbow_near_refinement": "elbow_near", "elbow_far_refinement": "elbow_far", "knee_near_refinement": "knee_near", "knee_far_refinement": "knee_far",
        "neck_refinement": "neck", "shoulder_refinement": "shoulder", "hip_regression": "hip", "idle_preview": "idle", "run_preview": "run",
        "sprint_preview": "sprint", "pass_preview": "pass", "shoot_preview": "shoot", "celebration_preview": "celebration"}
BG = (52, 120, 62)


def font(sz=13):
    for p in ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/dejavu/DejaVuSans.ttf"):
        if Path(p).exists():
            return ImageFont.truetype(p, sz)
    return ImageFont.load_default()


def on_bg(p: Path) -> Image.Image:
    im = Image.open(p).convert("RGBA")
    bg = Image.new("RGBA", im.size, BG + (255,))
    bg.alpha_composite(im)
    return bg.convert("RGB")


def angles_txt(d: dict) -> str:
    return " ".join(f"{k} {v:+.0f}" for k, v in sorted(d.items()) if abs(v) >= 0.5)[:110] or "rest"


def build(final: str, out: Path) -> dict:
    mm = json.loads((RES / "motion_metrics.json").read_text())
    rdir = RES / "motion_render"
    out.mkdir(parents=True, exist_ok=True)
    f13, f11 = font(13), font(11)
    report = {}
    for gname, mn in GIFS.items():
        m = mm["motions"][mn]
        n = len(m["anat_deg_frames"])
        frames = []
        for fi in range(n):
            L = on_bg(rdir / f"gv__{mn}#{fi:03d}__m06__tex.png")
            R = on_bg(rdir / f"gv__{mn}#{fi:03d}__{final}__tex.png")
            W, H = L.width + R.width + 6, L.height + 54
            c = Image.new("RGB", (W, H), (20, 20, 20))
            c.paste(L, (0, 54))
            c.paste(R, (L.width + 6, 54))
            d = ImageDraw.Draw(c)
            a, b = m["m06"]["frames"][fi], m[final]["frames"][fi]
            d.text((4, 2), f"{gname}  frame {fi + 1}/{n}  [{a['class']}]", fill=(255, 255, 255), font=f13)
            d.text((4, 19), angles_txt(m["anat_deg_frames"][fi]), fill=(200, 200, 200), font=f11)
            d.text((4, 36), f"Module 06: gap {a['visible_deformation_gap_px']} px inv {a['inverted']}", fill=(255, 180, 160), font=f11)
            d.text((L.width + 10, 36), f"Module 06.1: gap {b['visible_deformation_gap_px']} px inv {b['inverted']}", fill=(170, 255, 170), font=f11)
            frames.append(c)
        p = out / f"{gname}.gif"
        frames[0].save(p, save_all=True, append_images=frames[1:], duration=90, loop=0, optimize=False)
        report[gname] = {"motion": mn, "source_frames": n}
    # multi-character preview: crowd m06 (top) / 06.1 (bottom)
    cframes = sorted(rdir.glob(f"crowd_run__{final}__f*__tex.png"))
    frames = []
    for p in cframes:
        fi = p.name.split("__f")[1][:3]
        top = on_bg(rdir / f"crowd_run__m06__f{fi}__tex.png").resize((840, 400), Image.BILINEAR)
        bot = on_bg(p).resize((840, 400), Image.BILINEAR)
        c = Image.new("RGB", (840, 836), (20, 20, 20))
        c.paste(top, (0, 18))
        c.paste(bot, (0, 436))
        d = ImageDraw.Draw(c)
        d.text((4, 2), f"multi_character_preview  22 instances  run  frame {int(fi) + 1}/{len(cframes)}  - Module 06", fill=(255, 180, 160), font=f13)
        d.text((4, 420), "Module 06.1 (mesh v1.2 + skin weights v2)", fill=(170, 255, 170), font=f13)
        frames.append(c)
    if frames:
        frames[0].save(out / "multi_character_preview.gif", save_all=True, append_images=frames[1:], duration=90, loop=0)
        report["multi_character_preview"] = {"motion": "run (22 instances, phase offsets)", "source_frames": len(frames)}
    return report


def validate(out: Path, report: dict) -> dict:
    res = {}
    for g in report:
        p = out / f"{g}.gif"
        im = Image.open(p)
        n = getattr(im, "n_frames", 1)
        hashes, durs, diffs = [], [], []
        prev = None
        for i in range(n):
            im.seek(i)
            fr = np.asarray(im.convert("RGB"))
            hashes.append(hashlib.md5(fr.tobytes()).hexdigest())
            durs.append(im.info.get("duration", 0))
            body = fr[56:] if g != "multi_character_preview" else fr[18:]
            if prev is not None:
                diffs.append(float((np.abs(body.astype(int) - prev.astype(int)).sum(-1) > 30).mean()))
            prev = body
        ok = n >= 12 and len(set(hashes)) >= n * 0.6 and max(diffs or [0]) > 0.001
        res[g] = {"file": str(p.relative_to(ROOT)), "readable": True, "sha256": hashlib.sha256(p.read_bytes()).hexdigest(), "frames": n,
                  "unique_frames": len(set(hashes)), "size": list(im.size), "duration_ms": durs[0], "total_duration_ms": int(sum(durs)),
                  "loop": im.info.get("loop"), "max_frame_change_fraction": round(max(diffs or [0]), 4), "bytes": p.stat().st_size,
                  "real_motion": max(diffs or [0]) > 0.001, "status": "PASS" if ok else "FAIL", **report[g]}
    return res


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--final", default="v12_w2")
    ap.add_argument("--out", type=Path, default=ROOT / "review/module06_1/gifs")
    a = ap.parse_args()
    rep = build(a.final, a.out)
    val = validate(a.out, rep)
    doc = {"validator": "Pillow (frame count, unique frames, per-frame body change, loop, duration)", "gifs": val,
           "summary": {"count": len(val), "pass": sum(v["status"] == "PASS" for v in val.values())}}
    (RES / "gif_validation.json").write_text(json.dumps(doc, indent=1))
    print(doc["summary"])
    return 0 if doc["summary"]["pass"] == doc["summary"]["count"] == 14 else 1


if __name__ == "__main__":
    sys.exit(main())
