#!/usr/bin/env python3
"""Module 08 render helper: builds frame_render.gd job lists, runs Godot (xvfb on Linux), and returns frame paths + the
character->viewport transforms. Python never draws a character pixel; overlays (ground lines, contact points, ball proxy, labels)
are drawn from the same FK the validators use (anim_core / contacts), mapped with the transform Godot reports."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import anim_core as A  # noqa: E402
import contacts as C  # noqa: E402

GODOT = os.environ.get("GODOT_BIN") or shutil.which("godot") or "/opt/godot/Godot_v4.7.2-stable_linux.x86_64"
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FONTB = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
BG = (24, 25, 28)
FG = (235, 235, 235)
MUTED = (160, 165, 175)
OK = (110, 210, 120)
WARN = (240, 190, 70)
BAD = (240, 90, 90)
PITCH = [0.20, 0.42, 0.22]
DARK = [0.16, 0.17, 0.19]
GREY = [0.5, 0.5, 0.5]


def font(sz, bold=False):
    try:
        return ImageFont.truetype(FONTB if bold else FONT, sz)
    except OSError:
        return ImageFont.load_default()


def res(p) -> str:
    p = Path(p)
    return "res://" + str(p.relative_to(ROOT)) if p.is_absolute() else ("res://" + str(p) if not str(p).startswith("res://") else str(p))


def run(views: list, out_dir: Path, log: Path | None = None) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    jp = out_dir / "jobs.json"
    jp.write_text(json.dumps({"out_dir": str(out_dir), "views": views}))
    wrap = ["xvfb-run", "-a", "-s", "-screen 0 1920x1400x24"] if (os.name != "nt" and not os.environ.get("DISPLAY") and shutil.which("xvfb-run")) else []
    r = subprocess.run(wrap + [GODOT, "--audio-driver", "Dummy", "--path", str(ROOT), "--rendering-driver", "opengl3", "-s",
                               "res://tests/animation/frame_render.gd", "--", f"--jobs={jp}"], capture_output=True, text=True, timeout=7200)
    if log:
        log.write_text(r.stdout[-20000:] + r.stderr[-20000:])
    if r.returncode != 0 or not (out_dir / "render_meta.json").exists():
        raise SystemExit(f"frame_render failed rc={r.returncode}: {r.stderr[-2000:]}")
    return json.loads((out_dir / "render_meta.json").read_text())


def to_screen(xf, p):
    return (xf[0] * p[0] + xf[2] * p[1] + xf[4], xf[1] * p[0] + xf[3] * p[1] + xf[5])


def overlay(im: Image.Image, xf, clip: dict | None, t: float, rig: A.Rig, ground=True, contacts=True, ball=True, rot=None, pos=None):
    """ground lines per side, contact state + lowest point, ball proxy at the ball-contact socket (preview only)"""
    d = ImageDraw.Draw(im)
    if clip is not None:
        ev = A.evaluate(clip, t)
        rot, pos = ev["rotation_delta_degrees"], {k: tuple(v) for k, v in ev["position_delta_px"].items()}
    fp = C.foot_points(rig, rot or {}, pos or {})
    st = C.contact_state(fp)
    col = {"PLANTED": OK, "TOE_CONTACT": (120, 200, 255), "HEEL_CONTACT": (120, 200, 255), "SWING": MUTED, "AIRBORNE": WARN}
    for s, f in fp.items():
        if ground:
            a = to_screen(xf, (f["named"]["heel"][0] - 60, f["ground_y"]))
            b = to_screen(xf, (f["named"]["toe"][0] + 60, f["ground_y"]))
            d.line([a, b], fill=(255, 255, 255) if s == "near" else (200, 200, 200), width=1)
        if contacts:
            q = to_screen(xf, f["lowest"])
            c = BAD if f["penetration_px"] > C.PEN_TOL else col[st[s]]
            d.ellipse([q[0] - 4, q[1] - 4, q[0] + 4, q[1] + 4], outline=c, width=2)
    if ball and clip is not None and clip["metadata"].get("ball_contact"):
        bc = clip["metadata"]["ball_contact"]
        bd = json.loads((ROOT / "assets/animations/rig/ball_contact_definition.json").read_text())
        rad = bd["ball_preview_radius_px"]
        sk = bd["sockets"][bc["socket"]]
        g = rig.globals(rot, pos)
        sp = A.apply(g[sk["bone"]], sk["local"])
        # the proxy rests where the contact happens: centred one radius in front of / below the contact socket, never inside the body
        cx = sp[0] + (rad * 0.8 if sk["bone"].startswith(("foot", "hand")) or bc["socket"] in ("forehead", "chest") else 0.0)
        cy = min(sp[1], C.definition()["sides"]["near"]["ground_y"] - rad) if bc["socket"].startswith(("instep", "toe", "sole")) else sp[1]
        cc = to_screen(xf, (bc["contact_position"][0] + rad * 0.8, cy)) if abs(t - bc["time_seconds"]) < 1e-6 else None
        if cc is None:
            cc = to_screen(xf, (bc["contact_position"][0] + rad * 0.8, cy))
        r = rad * abs(xf[3])
        d.ellipse([cc[0] - r, cc[1] - r, cc[0] + r, cc[1] + r], outline=(255, 255, 255), width=2)
    return st, fp


def label(im, text, pos=(6, 6), color=FG, size=13):
    d = ImageDraw.Draw(im)
    f = font(size, True)
    bb = d.textbbox(pos, text, font=f)
    d.rectangle([bb[0] - 3, bb[1] - 2, bb[2] + 3, bb[3] + 2], fill=(0, 0, 0))
    d.text(pos, text, fill=color, font=f)
    return im


def header(w, title, sub="", h=56):
    im = Image.new("RGB", (w, h), BG)
    d = ImageDraw.Draw(im)
    d.text((12, 8), title, fill=FG, font=font(19, True))
    if sub:
        d.text((12, 33), sub, fill=MUTED, font=font(12))
    return im


def stack(parts):
    w = max(p.width for p in parts)
    o = Image.new("RGB", (w, sum(p.height for p in parts)), BG)
    y = 0
    for p in parts:
        o.paste(p, (0, y))
        y += p.height
    return o


def row(parts, pad=4):
    h = max(p.height for p in parts)
    o = Image.new("RGB", (sum(p.width for p in parts) + pad * (len(parts) - 1), h), BG)
    x = 0
    for p in parts:
        o.paste(p, (x, 0))
        x += p.width + pad
    return o
