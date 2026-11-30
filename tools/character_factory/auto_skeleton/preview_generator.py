"""Metadata visualisations drawn by Python on the SOURCE image (landmarks, anatomical vs test pivots, hierarchy,
candidate influence regions). Skeleton renders of the runtime skeleton come from Godot (tests/auto_skeleton/*)."""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

CORE, NEAR, FAR = (230, 160, 0), (220, 40, 40), (40, 90, 230)
VIS, INF, TEST = (200, 0, 0), (0, 110, 255), (0, 160, 0)


def _font(sz: int):
    for f in ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"):
        if Path(f).is_file():
            return ImageFont.truetype(f, sz)
    return ImageFont.load_default()


def _bg(base: Path, fade: float = 0.55) -> Image.Image:
    src = Image.open(base / "source/base_idle_34.png").convert("RGBA")
    a = np.asarray(src).astype(float)
    a[..., 3] *= fade
    bg = Image.new("RGBA", src.size, (245, 245, 245, 255))
    bg.alpha_composite(Image.fromarray(a.astype(np.uint8)))
    return bg.convert("RGB")


def _side_col(bid: str):
    return NEAR if bid.endswith("_near") else FAR if bid.endswith("_far") else CORE


def landmarks_preview(base: Path, lms: dict, out: Path):
    im = _bg(base)
    d = ImageDraw.Draw(im)
    f = _font(13)
    for k, v in lms.items():
        x, y = v["source"]
        c = VIS if v["visibility"] == "visible" else INF
        r = 6
        d.ellipse([x - r, y - r, x + r, y + r], outline=c, width=3)
        d.text((x + 9, y - 8), f"{k} ({v['confidence']:.2f})", fill=c, font=f)
    im = im.crop((180, 0, 1080, 1254))
    ImageDraw.Draw(im).text((10, 10), "Anatomical landmarks (Module 04) - red: measured (visible), blue: inferred (hidden in clothing). (confidence)", fill=(0, 0, 0), font=_font(16))
    im.save(out)


def anatomical_vs_test(base: Path, comps: list, out: Path):
    im = _bg(base)
    d = ImageDraw.Draw(im)
    f = _font(14)
    for c in comps:
        a, t = c["anatomical_source"], c["test_pivot_source"]
        d.line([tuple(t), tuple(a)], fill=(90, 90, 90), width=2)
        d.rectangle([t[0] - 7, t[1] - 7, t[0] + 7, t[1] + 7], outline=TEST, width=3)
        d.ellipse([a[0] - 8, a[1] - 8, a[0] + 8, a[1] + 8], outline=INF, width=3)
        side = 1 if a[0] > 640 else -1
        tx = a[0] + (12 if side > 0 else -250)
        d.text((tx, a[1] - 10), f"{c['landmark']}: {c['distance_px']:.1f} px", fill=(0, 0, 0), font=f)
    im = im.crop((180, 0, 1080, 1254))
    ImageDraw.Draw(im).text((10, 10), "Green square = Module 02.1 test pivot | blue circle = Module 04 anatomical joint | grey line = offset", fill=(0, 0, 0), font=_font(16))
    im.save(out)


def influence_regions(base: Path, mapping: dict, out: Path):
    src = np.asarray(Image.open(base / "source/base_idle_34.png").convert("RGBA"))
    ids = np.asarray(Image.open(base / "debug/ownership_map_ids.png"))
    names = {1: "head", 2: "neck", 3: "torso", 4: "arm_near", 5: "arm_far", 6: "pelvis", 7: "leg_near", 8: "leg_far", 9: "boot_near", 10: "boot_far"}
    pal = [(239, 83, 80), (255, 167, 38), (255, 238, 88), (102, 187, 106), (38, 198, 218), (66, 165, 245), (126, 87, 194), (236, 64, 122), (141, 110, 99), (120, 144, 156)]
    out_a = np.full(src.shape[:2] + (3,), 245, np.uint8)
    lum = (src[..., :3].mean(axis=2))[..., None] / 255.0
    for i, (pid, nm) in enumerate(names.items()):
        m = (ids == pid) & (src[..., 3] > 128)
        out_a[m] = (np.array(pal[i]) * (0.45 + 0.55 * lum[m])).astype(np.uint8)
    im = Image.fromarray(out_a)
    d = ImageDraw.Draw(im)
    f = _font(14)
    y = 60
    d.text((10, 10), "CANDIDATE bone influences per part (Module 05 input) - NOT vertex weights", fill=(0, 0, 0), font=_font(18))
    for i, (pid, nm) in enumerate(names.items()):
        p = mapping["parts"][nm]
        txt = f"{nm}: rigid={p['rigid_bone']} | candidates: " + ", ".join(c["bone"] + ("*" if c["status"] != "candidate" else "") for c in p["candidate_influences"])
        d.rectangle([10, y, 28, y + 16], fill=pal[i])
        d.text((34, y), txt, fill=(0, 0, 0), font=f)
        y += 22
    d.text((10, y + 4), "* = future optional", fill=(0, 0, 0), font=f)
    im.save(out)


def hierarchy(skel: dict, out: Path):
    bones = skel["bones"]
    kids = {b["id"]: [c["id"] for c in bones if c["parent_id"] == b["id"]] for b in bones}
    byid = {b["id"]: b for b in bones}
    rows: list[tuple[int, str]] = []

    def walk(bid, depth):
        rows.append((depth, bid))
        for k in kids[bid]:
            walk(k, depth + 1)
    walk("root", 0)
    f = _font(16)
    im = Image.new("RGB", (980, 40 + 30 * len(rows)), (250, 250, 250))
    d = ImageDraw.Draw(im)
    d.text((20, 8), f"Bone hierarchy ({len(bones)} Bone2D) - id | length px | global rest angle deg | confidence", fill=(0, 0, 0), font=_font(17))
    for i, (dep, bid) in enumerate(rows):
        b = byid[bid]
        y = 40 + 30 * i
        x = 20 + dep * 34
        if dep:
            d.line([(x - 22, y + 10), (x - 4, y + 10)], fill=(150, 150, 150), width=2)
        d.text((x, y), f"{bid}", fill=_side_col(bid), font=f)
        d.text((560, y), f"{b['length']:7.1f}   {math.degrees(b['global_rest_angle_rad']):7.1f}   {b['confidence']:.2f}", fill=(40, 40, 40), font=f)
    im.save(out)
