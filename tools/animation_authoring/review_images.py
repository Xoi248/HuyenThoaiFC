#!/usr/bin/env python3
"""Module 07 review images + GIFs. Every character pixel comes from Godot (tests/animation/render_suite.gd and
tests/animation/editor_ui_test.gd); this script only arranges frames, draws labels / skeleton lines / IK target markers
from the coordinates Godot wrote (render_meta.json), and measures.
  python3 review_images.py --render /tmp/m7/render --editor /tmp/m7/editor --out review/module07
Writes review/module07/images/*.png, review/module07/gifs/*.gif, review/module07/gif_validation.json,
review/module07/rest_pose_regression.json."""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FONTB = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"


def font(sz, bold=False):
    try:
        return ImageFont.truetype(FONTB if bold else FONT, sz)
    except OSError:
        return ImageFont.load_default()


BG = (24, 25, 28)
FG = (235, 235, 235)
MUTED = (160, 165, 175)
OK = (110, 210, 120)
WARN = (240, 190, 70)
BAD = (240, 90, 90)
SKEL = (60, 200, 255)


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def header(w, title, sub="", h=58):
    im = Image.new("RGB", (w, h), BG)
    d = ImageDraw.Draw(im)
    d.text((14, 8), title, fill=FG, font=font(20, True))
    if sub:
        d.text((14, 34), sub, fill=MUTED, font=font(13))
    return im


def stack(parts, bg=BG):
    w = max(p.width for p in parts)
    h = sum(p.height for p in parts)
    o = Image.new("RGB", (w, h), bg)
    y = 0
    for p in parts:
        o.paste(p, (0, y))
        y += p.height
    return o


def grid(cells, cols, pad=6, bg=BG):
    cw = max(c.width for c in cells)
    chh = max(c.height for c in cells)
    rows = (len(cells) + cols - 1) // cols
    o = Image.new("RGB", (cols * (cw + pad) + pad, rows * (chh + pad) + pad), bg)
    for i, c in enumerate(cells):
        o.paste(c, (pad + (i % cols) * (cw + pad), pad + (i // cols) * (chh + pad)))
    return o


def caption(im, lines, colors=None, h=None):
    lines = lines if isinstance(lines, list) else [lines]
    h = h or (8 + 16 * len(lines))
    o = Image.new("RGB", (im.width, im.height + h), BG)
    o.paste(im.convert("RGB"), (0, 0))
    d = ImageDraw.Draw(o)
    for i, ln in enumerate(lines):
        d.text((6, im.height + 4 + 16 * i), ln, fill=(colors[i] if colors else FG), font=font(12))
    return o


def skeleton(im, joints, color=SKEL, width=2, chains=None):
    im = im.convert("RGB").copy()
    d = ImageDraw.Draw(im)
    for b, (sx, sy, ex, ey) in joints.items():
        if chains and b not in chains:
            continue
        if abs(sx - ex) + abs(sy - ey) < 0.5:
            continue
        d.line([(sx, sy), (ex, ey)], fill=color, width=width)
        d.ellipse([sx - 3, sy - 3, sx + 3, sy + 3], outline=color, width=1)
    return im


def target(im, t, eff=None, ok=True):
    d = ImageDraw.Draw(im)
    x, y = t
    c = OK if ok else BAD
    d.line([(x - 9, y), (x + 9, y)], fill=c, width=2)
    d.line([(x, y - 9), (x, y + 9)], fill=c, width=2)
    d.ellipse([x - 6, y - 6, x + 6, y + 6], outline=c, width=2)
    if eff is not None:
        ex, ey = eff
        d.ellipse([ex - 4, ey - 4, ex + 4, ey + 4], fill=(255, 255, 255))
        if not ok:
            d.line([(ex, ey), (x, y)], fill=BAD, width=1)
    return im


def label_box(im, text, pos=(6, 6), color=FG):
    d = ImageDraw.Draw(im)
    f = font(13, True)
    bb = d.textbbox(pos, text, font=f)
    d.rectangle([bb[0] - 4, bb[1] - 3, bb[2] + 4, bb[3] + 3], fill=(0, 0, 0))
    d.text(pos, text, fill=color, font=f)
    return im


def save_png(im, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    im.save(path, optimize=True)
    return path


def save_gif(frames, path, ms, colors=128):
    path.parent.mkdir(parents=True, exist_ok=True)
    frames = [counter(f.convert("RGB"), k, len(frames)) for k, f in enumerate(frames)]   # every stored frame carries its index
    pal = [f.convert("RGB").quantize(colors=colors, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE) for f in frames]
    pal[0].save(path, save_all=True, append_images=pal[1:], duration=ms, loop=0, optimize=False, disposal=1)
    return path


def content_distinct(frames):
    """distinct frames of the SOURCE content (before labels / frame counters are drawn)"""
    return len({hashlib.md5(f.convert("RGB").tobytes()).hexdigest() for f in frames})


def counter(im, k, n):
    d = ImageDraw.Draw(im)
    t = f"{k + 1:02d}/{n}"
    f = font(11)
    bb = d.textbbox((0, 0), t, font=f)
    x, y = im.width - (bb[2] - bb[0]) - 8, im.height - (bb[3] - bb[1]) - 8
    d.rectangle([x - 3, y - 2, im.width - 4, im.height - 4], fill=(0, 0, 0))
    d.text((x, y), t, fill=MUTED, font=f)
    return im


def gif_check(path, label, min_frames=48, min_distinct=24, src_distinct=None):
    im = Image.open(path)
    n, durs, hashes = 0, [], []
    try:
        while True:
            durs.append(im.info.get("duration", 0))
            hashes.append(hashlib.md5(im.convert("RGB").tobytes()).hexdigest())
            n += 1
            im.seek(im.tell() + 1)
    except EOFError:
        pass
    distinct = len(set(hashes))
    cd = distinct if src_distinct is None else src_distinct
    ok = n >= min_frames and cd >= min_distinct and all(d > 0 for d in durs)
    return {"file": str(path.relative_to(ROOT)), "label": label, "stored_frames": n, "distinct_frames": distinct, "distinct_content_frames": cd, "frame_duration_ms": sorted(set(durs)),
            "total_seconds": round(sum(durs) / 1000, 3), "size": list(Image.open(path).size), "bytes": path.stat().st_size, "sha256": sha(path),
            "readable": True, "status": "PASS" if ok else "FAIL", "min_frames": min_frames, "min_distinct": min_distinct}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--render", type=Path, default=Path("/tmp/m7/render"))
    ap.add_argument("--editor", type=Path, default=Path("/tmp/m7/editor"))
    ap.add_argument("--out", type=Path, default=ROOT / "review/module07")
    a = ap.parse_args()
    R, E, O = a.render, a.editor, a.out
    IMG, GIF = O / "images", O / "gifs"
    meta = json.loads((R / "render_meta.json").read_text())["jobs"]
    made = {}

    # ---- editor screenshots (real Godot editor UI captures, unchanged pixels)
    for n in ["animation_editor_overview", "skeleton_hierarchy_preview", "pose_editor_preview", "bone_inspector_preview",
              "timeline_keyframe_preview", "animation_event_preview", "animation_validation_preview"]:
        src = E / f"{n}.png"
        if src.exists():
            IMG.mkdir(parents=True, exist_ok=True)
            Image.open(src).convert("RGB").save(IMG / f"{n}.png", optimize=True)
            made[n] = IMG / f"{n}.png"

    # ---- FK
    cells = []
    for j in meta["fk"]:
        im = Image.open(R / j["file"]).convert("RGB")
        cls = j["classification"]
        st = cls.get("class", "?") if isinstance(cls, dict) else str(cls)
        top = caption(label_box(im.copy(), j["pose"]), [f"pose file: {j['pose']}.json", f"limit class: {st}"])
        bot = caption(label_box(skeleton(im, j["joints"]), "FK skeleton"), ["bones = AnimRig FK (same deltas)", ""])
        cells.append(stack([top, bot]))
    img = stack([header(grid(cells, 6).width, "FK pose comparison - 6 technical pose files on the accepted rig",
                        "top: Godot render via AnimPlayer; bottom: same frame + skeleton from AnimRig forward kinematics (overlay must sit on the bones)"),
                 grid(cells, 6)])
    made["fk_pose_comparison"] = save_png(img, IMG / "fk_pose_comparison.png")

    # ---- IK
    for kind in ("arm", "leg"):
        cells = []
        for j in meta["ik_" + kind]:
            im = Image.open(R / j["file"]).convert("RGB")
            ch = j["chain"]
            bones = {"arm": ["upper_arm", "forearm", "hand"], "leg": ["thigh", "shin", "foot"]}[kind]
            im = skeleton(im, j["joints"], chains=[f"{b}_{ch.split('_')[1]}" for b in bones], width=3)
            im = target(im, j["target_screen"], j["effector_screen"], j["reachable"] and j["error_px"] < 0.5)
            col = OK if j["reachable"] and j["error_px"] < 0.5 else (WARN if j["clamped"] else BAD)
            rot = ", ".join(f"{k.split('_')[0][:5]} {v:.1f}" for k, v in j["rotation"].items())
            cells.append(caption(label_box(im, f"{ch} | {j['case']}"),
                                 [f"reachable={j['reachable']}  clamped={','.join(j['clamped']) if j['clamped'] else 'no'}  bend={j['bend']}", f"effector error {j['error_px']:.3f} px", rot],
                                 [col, col, MUTED]))
        g = grid(cells, 4)
        img = stack([header(g.width, f"{kind.upper()} two-bone IK - {', '.join(sorted(set(c['chain'] for c in meta['ik_' + kind])))}",
                            "cross = IK target, white dot = solved effector (Godot Bone2D chain). Cases: reachable natural / reverse bend, unreachable (no stretching), target forcing the production clamp"), g])
        made[f"ik_{kind}_comparison"] = save_png(img, IMG / f"ik_{kind}_comparison.png")

    # ---- interpolation
    ip = meta["interp"]
    rows = []
    for mode in ["step", "linear", "smooth"]:
        cells = [caption(Image.open(R / f).convert("RGB").resize((150, 150), Image.LANCZOS), f"t={t:.3f}") for f, t in zip(ip["rows"][mode], ip["times"])]
        lab = Image.new("RGB", (90, cells[0].height), BG)
        ImageDraw.Draw(lab).text((8, 60), mode, fill=FG, font=font(16, True))
        r = Image.new("RGB", (90 + len(cells) * 154, cells[0].height), BG)
        r.paste(lab, (0, 0))
        for i, c in enumerate(cells):
            r.paste(c, (90 + i * 154, 0))
        rows.append(r)
    # curve plot drawn from the Godot evaluator samples
    pw, ph = rows[0].width, 260
    plot = Image.new("RGB", (pw, ph), BG)
    d = ImageDraw.Draw(plot)
    x0, x1, y0, y1 = 90, pw - 30, 20, ph - 40
    vmin, vmax = -100, 10
    d.rectangle([x0, y0, x1, y1], outline=(80, 80, 90))
    for v in (-90, -45, 0):
        y = y1 - (v - vmin) / (vmax - vmin) * (y1 - y0)
        d.line([(x0, y), (x1, y)], fill=(50, 52, 58))
        d.text((x0 - 40, y - 7), f"{v}", fill=MUTED, font=font(11))
    for kt in (0.0, 0.5, 1.0):
        x = x0 + kt * (x1 - x0)
        d.line([(x, y0), (x, y1)], fill=(70, 70, 80))
        d.text((x - 10, y1 + 6), f"key {kt}", fill=MUTED, font=font(11))
    for mode, c in (("step", BAD), ("linear", WARN), ("smooth", OK)):
        pts = [(x0 + i / 200 * (x1 - x0), y1 - (v - vmin) / (vmax - vmin) * (y1 - y0)) for i, v in enumerate(ip["curves"][mode])]
        d.line(pts, fill=c, width=2)
    d.text((x0 + 8, y0 + 6), "forearm_near delta (deg) vs time - red step, amber linear, green smooth (Godot AnimClip.evaluate, 201 samples)", fill=FG, font=font(12))
    g = stack(rows + [plot])
    img = stack([header(g.width, "Interpolation comparison - keys 0 / -90 / -20 deg at t = 0 / 0.5 / 1.0 s",
                        "step holds the LEFT key, linear is C0, smooth = u^2(3-2u) per segment (no overshoot, never beyond the key range)"), g])
    made["interpolation_comparison"] = save_png(img, IMG / "interpolation_comparison.png")

    # ---- production probe contact sheet
    rows = []
    batch = {}
    bp = ROOT / "tests/animation/results/batch/batch_report.json"
    if bp.exists():
        batch = {r["clip"].split("/")[-1].replace(".json", ""): r for r in json.loads(bp.read_text())["results"]}
    for aid, pr in sorted(meta["probes"].items()):
        cells = [caption(Image.open(R / f["file"]).convert("RGB"), f"t={f['t']:.2f}s") for f in pr["frames"]]
        b = batch.get(aid, {})
        st = b.get("python_validation", "?")
        gst = b.get("validate", "")
        lab = Image.new("RGB", (190, cells[0].height), BG)
        dd = ImageDraw.Draw(lab)
        dd.text((8, 10), aid, fill=FG, font=font(13, True))
        dd.text((8, 32), f"{pr['duration']}s {'loop' if pr['loop'] else 'once'}", fill=MUTED, font=font(12))
        dd.text((8, 50), f"quality: {pr['quality_status']}", fill=MUTED, font=font(12))
        dd.text((8, 68), f"python: {st}", fill=OK if st == "VALIDATED" else WARN, font=font(12))
        dd.text((8, 86), f"godot+geometry: {gst}", fill=OK if gst == "VALIDATED" else WARN, font=font(12))
        dd.text((8, 104), f"export parity: {b.get('export', '?')}", fill=OK if b.get("export") == "PASS" else BAD, font=font(12))
        r = Image.new("RGB", (190 + len(cells) * 224, cells[0].height + 4), BG)
        r.paste(lab, (0, 0))
        for i, c in enumerate(cells):
            r.paste(c, (190 + i * 224, 0))
        rows.append(r)
    g = stack(rows)
    img = stack([header(g.width, "Production probe contact sheet - 11 probe clips x 6 samples (runtime AnimPlayer on the accepted rig)",
                        "white line = ground (character origin). quality_status stays DRAFT: nothing is APPROVED without a user approval record"), g])
    made["production_probe_contact_sheet"] = save_png(img, IMG / "production_probe_contact_sheet.png")

    # ---- gameplay scale
    im = Image.open(R / "gameplay_scale.png").convert("RGB")
    for j in meta["gameplay_scale"]:
        label_box(im, f"{int(j['height_px'])} px", (int(j["x"]) - 30, 8))
    img = stack([header(im.width, "Gameplay scale preview - character height 220 / 140 / 96 / 64 px",
                        "probes idle / run / kick / shoulder_swing next to run_cycle; readability check only (llvmpipe render, not a device screenshot)"), im])
    made["gameplay_scale_preview"] = save_png(img, IMG / "gameplay_scale_preview.png")

    # ---- multi instance still
    mi = meta["gif_multi_instance"]
    im = Image.open(R / mi["frames"][0]).convert("RGB")
    img = stack([header(im.width, "Multi-instance animation - 22 independent AnimPlayers, 7 shared clips",
                        f"shared clip cache entries {mi['shared_cache_entries']}, file parses {mi['clip_loads']} (one per clip), random phase + speed 0.8-1.25 per player; team B tinted"), im])
    made["multi_instance_animation_preview"] = save_png(img, IMG / "multi_instance_animation_preview.png")

    # ---- rest regression
    ref_p = ROOT / meta["rest"]["reference_06_2"]
    ref = np.asarray(Image.open(ref_p).convert("RGBA")).astype(int)
    rest = {"reference": meta["rest"]["reference_06_2"], "reference_sha256": sha(ref_p), "comparisons": {}}
    tiles = []
    crop = (330, 20, 1000, 1240)
    tiles.append(caption(Image.open(ref_p).convert("RGBA").crop(crop).resize((335, 610)), ["06.2 accepted rest (reference)"]))
    for f in meta["rest"]["files"]:
        im = np.asarray(Image.open(R / f).convert("RGBA")).astype(int)
        dmax = np.abs(im - ref).max(axis=2)
        ch = int((dmax > 0).sum())
        rest["comparisons"][f.split("/")[-1].replace(".png", "")] = {"changed_px_vs_06_2": ch, "max_channel_diff": int(dmax.max()),
                                                                       "alpha_bbox_identical": bool((im[..., 3] > 0).any() and np.array_equal(np.argwhere(im[..., 3] > 0).min(0), np.argwhere(ref[..., 3] > 0).min(0)) and np.array_equal(np.argwhere(im[..., 3] > 0).max(0), np.argwhere(ref[..., 3] > 0).max(0)))}
        vis = Image.fromarray(np.where((dmax > 0)[..., None], np.array([255, 0, 255, 255]), np.c_[ref[..., :3] // 3, np.full(dmax.shape + (1,), 255)]).astype(np.uint8))
        tiles.append(caption(vis.crop(crop).resize((335, 610)), [f.split("/")[-1], f"changed px {ch}, max diff {int(dmax.max())}"], [FG, OK if ch == 0 else BAD]))
    d_dr = np.abs(np.asarray(Image.open(R / "rest/direct.png").convert("RGBA")).astype(int) - np.asarray(Image.open(R / "rest/runtime_rest_probe.png").convert("RGBA")).astype(int)).max(axis=2)
    rest["runtime_vs_direct_changed_px"] = int((d_dr > 0).sum())
    rest["status"] = "PASS" if all(v["changed_px_vs_06_2"] == 0 for v in rest["comparisons"].values()) else "FAIL"
    g = grid(tiles, 4)
    img = stack([header(g.width, f"Rest pose regression - runtime animation system vs the accepted 06.2 rest render ({rest['status']})",
                        "1254x1254 transparent, character at definition origin, scale 1 (06.2 framing). Magenta = any channel differs; dim = identical"), g])
    made["rest_pose_regression"] = save_png(img, IMG / "rest_pose_regression.png")
    (O / "rest_pose_regression.json").write_text(json.dumps(rest, indent=1) + "\n")

    # ---- GIFs
    gifs = []
    def edit_frames(sub, tag):
        fs = sorted((E / sub).glob("*.png"))
        out = []
        for f in fs:
            im = Image.open(f).convert("RGB")
            if im.width > 1100:
                im = im.resize((im.width * 1000 // im.width, im.height * 1000 // im.width), Image.LANCZOS)
            out.append(label_box(im, tag, (8, im.height - 26), WARN))
        return out
    for name, sub, tag in (("editor_pose_control", "frames_pose", "EDITOR INTERACTION PREVIEW - gizmo FK drag + IK target drag (scripted input, real editor UI)"),
                           ("timeline_scrubbing", "frames_scrub", "EDITOR INTERACTION PREVIEW - timeline scrubbing (scripted input, real editor UI)")):
        src = [Image.open(f) for f in sorted((E / sub).glob("*.png"))]
        fr = edit_frames(sub, tag)
        if fr:
            p = save_gif(fr, GIF / f"{name}.gif", 83, colors=160)
            gifs.append(gif_check(p, "editor interaction preview", src_distinct=content_distinct(src)))
    for name, chain in (("arm_ik_probe", "arm_ik"), ("leg_ik_probe", "leg_ik")):
        j = meta["gif_" + chain]
        sd = content_distinct([Image.open(R / f["file"]) for f in j["frames"]])
        fr = []
        for k, f in enumerate(j["frames"]):
            im = Image.open(R / f["file"]).convert("RGB")
            ids = {"arm_near": ["upper_arm_near", "forearm_near", "hand_near"], "leg_far": ["thigh_far", "shin_far", "foot_far"]}[j["chain"]]
            im = skeleton(im, f["joints"], chains=ids, width=3)
            ok = f["reachable"] and f["error_px"] < 0.5
            im = target(im, f["target"], f["effector"], ok)
            label_box(im, f"{j['chain']} live IK  frame {k:02d}  {'reachable' if f['reachable'] else 'UNREACHABLE'}{' clamped' if f['clamped'] else ''}  err {f['error_px']:.1f}px",
                      (6, 6), OK if ok else WARN)
            fr.append(im)
        p = save_gif(fr, GIF / f"{name}.gif", 1000 // j["fps"])
        r = gif_check(p, "runtime IK probe", src_distinct=sd)
        r["ik"] = {"frames_reachable": sum(f["reachable"] for f in j["frames"]), "frames_clamped": sum(bool(f["clamped"]) for f in j["frames"]),
                   "max_error_reachable_unclamped_px": max([f["error_px"] for f in j["frames"] if f["reachable"] and not f["clamped"]] or [0]),
                   "max_step_deg_all": max(f["max_step_deg"] for f in j["frames"]),
                   "max_step_deg_between_reachable_frames": max(f["max_step_deg"] for k, f in enumerate(j["frames"]) if k > 0 and f["reachable"] and j["frames"][k - 1]["reachable"]),
                   "unreachable_frames": [k for k, f in enumerate(j["frames"]) if not f["reachable"]],
                   "note": "the large steps happen only when the target crosses the reach boundary (chain snaps straight toward the target, no stretching)"}
        gifs.append(r)
    for pid in ("idle_probe", "run_cycle_probe", "kick_probe"):
        j = meta["gif_" + pid]
        evf = {}
        for e in j["events"]:
            evf.setdefault(e["frame"] - 1 if e["frame"] > 0 else 0, []).append(e["event"])
        fr = []
        for k, f in enumerate(j["frames"]):
            im = Image.open(R / f["file"]).convert("RGB")
            label_box(im, f"{pid}  t={f['t']:.3f}s", (6, 6))
            if k in evf:
                label_box(im, "event: " + ", ".join(evf[k]), (6, 30), WARN)
            fr.append(im)
        p = save_gif(fr, GIF / f"{pid}.gif", 1000 // j["fps"])
        sd = content_distinct([Image.open(R / f["file"]) for f in j["frames"]])
        gifs.append(dict(gif_check(p, "runtime probe playback", src_distinct=sd), events=j["events"]))
    j = meta["gif_blend_transition_probe"]
    fr = []
    for k, f in enumerate(j["frames"]):
        im = Image.open(R / f["file"]).convert("RGB")
        label_box(im, f"runtime crossfade  {f['clip']}", (6, 6))
        if f["blend"] < 1.0:
            label_box(im, f"blending w={f['blend']:.2f}", (6, 30), WARN)
        fr.append(im)
    p = save_gif(fr, GIF / "blend_transition_probe.gif", 1000 // j["fps"])
    sd = content_distinct([Image.open(R / f["file"]) for f in j["frames"]])
    gifs.append(dict(gif_check(p, "runtime crossfade (AnimPlayer.play(blend_seconds=0.3))", src_distinct=sd), switches=j["switches"]))
    j = meta["gif_multi_instance"]
    fr = [Image.open(R / f).convert("RGB") for f in j["frames"]]
    p = save_gif(fr, GIF / "multi_instance_animation.gif", 1000 // j["fps"], colors=96)
    gifs.append(gif_check(p, "22 instances", src_distinct=content_distinct(fr)))
    gv = {"gifs": gifs, "count": len(gifs), "all_pass": all(g["status"] == "PASS" for g in gifs),
          "rule": ">= 48 stored frames, >= 24 distinct CONTENT frames (measured on the Godot source frames before any label / frame counter is drawn), every frame duration > 0, file re-opened and decoded",
          "note": "editor_pose_control / timeline_scrubbing are editor interaction previews (scripted input into the real editor), not gameplay animation"}
    (O / "gif_validation.json").write_text(json.dumps(gv, indent=1) + "\n")
    print(json.dumps({"images": {k: str(v.relative_to(ROOT)) for k, v in made.items()}, "gifs": [(g["file"], g["status"], g["stored_frames"], g["distinct_frames"]) for g in gifs],
                      "rest": rest["status"], "rest_detail": rest["comparisons"]}, indent=1))


if __name__ == "__main__":
    main()
