#!/usr/bin/env python3
"""Module 08 review images + GIFs. Every character pixel is rendered by Godot (frame_render.gd, production scene, accepted rig) or captured
from the real tool scenes (football_ui_capture.gd). Python only arranges frames and draws labels / ground lines / contact points / ball
proxy from the same FK the validators use.
  python3 review_08.py [--ui /tmp/m8/ui] [--only images|gifs]
Writes review/module08/images/*.png, review/module08/gifs/*.gif (+ gifs/clips/<id>.gif), review/module08/gif_validation.json,
review/module08/rest_pose_regression.json"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import anim_core as A  # noqa: E402
import contacts as C  # noqa: E402
import render08 as R  # noqa: E402

OUT = ROOT / "review/module08"
IMG, GIF = OUT / "images", OUT / "gifs"
TMP = Path("/tmp/m8/review")
REG = json.loads((ROOT / "assets/animations/registry/football_animation_registry.json").read_text())
ENT = {e["animation_id"]: e for e in REG["animations"]}
RIG = A.Rig()
PITCH = [0.2, 0.42, 0.22]
GREY = [0.5, 0.5, 0.52]


def final(aid):
    p = ROOT / f"tests/animation/results/football/{aid}.final.json"
    return json.loads(p.read_text()) if p.exists() else {}


def clip(aid):
    return A.load(ROOT / ENT[aid]["source_clip"])


def phase_at(c, t):
    for p in c["metadata"].get("phases", []):
        if p["from"] - 1e-6 <= t <= p["to"] + 1e-6:
            return p["name"]
    return ""


def sheet_times(c, n):
    d = c["duration_seconds"]
    return [d * k / (n if c["loop_mode"] == "loop" else n - 1) for k in range(n)]


def cell_view(name, aid, t, w=220, h=300, sc=0.21, bg=None, extra=None):
    v = {"name": name, "w": w, "h": h, "bg": bg or R.DARK, "chars": [{"x": w // 2 + 6, "y": h - 30, "scale": sc, "clip": R.res(ENT[aid]["source_clip"]), "t0": t}]}
    if extra:
        v.update(extra)
    return v


def contact_sheet(ids, name, title, n=8):
    views, plan = [], []
    for aid in ids:
        c = clip(aid)
        for k, t in enumerate(sheet_times(c, n)):
            views.append(cell_view(f"{name}_{aid}_{k}", aid, t))
            plan.append((aid, k, t))
    meta = R.run(views, TMP / name, TMP / f"{name}.log")
    rows = []
    for aid in ids:
        c = clip(aid)
        fin = final(aid)
        cells = []
        lab = Image.new("RGB", (150, 300), R.BG)
        R.label(lab, aid, (4, 6), size=12)
        R.label(lab, f"{c['duration_seconds']:.2f}s {c['loop_mode']}", (4, 28), size=10)
        R.label(lab, f"gate: {fin.get('final_status', '?')}", (4, 46), size=10, color=R.OK if fin.get("final_status") == "VALIDATED" else R.WARN)
        g = fin.get("ground", {})
        R.label(lab, f"pen {g.get('max_penetration_px', 0):.2f}px", (4, 64), size=10)
        R.label(lab, f"lock {g.get('foot_lock_error_px', 0):.1f} slide {g.get('foot_slide_world_px', 0):.1f}", (4, 82), size=10)
        R.label(lab, f"visual {fin.get('visual', {}).get('status', '?')[:20]}", (4, 100), size=10)
        for k, t in enumerate(sheet_times(c, n)):
            vn = f"{name}_{aid}_{k}"
            im = Image.open(TMP / name / f"{vn}.png").convert("RGB")
            R.overlay(im, meta["views"][vn]["chars"][0]["xf"], c, t, RIG)
            R.label(im, f"f{int(round(t * c['authoring_fps']))} {t:.2f}s", (4, 276), size=10)
            R.label(im, phase_at(c, t)[:16], (4, 4), size=10)
            cells.append(im)
        rows.append(R.row([lab] + cells))
    img = R.stack([R.header(rows[0].width, title, "Godot renders (production scene, accepted rig). Lines = per-side ground; circles = lowest boot point "
                            "(green planted, blue toe/heel, grey swing, amber airborne, red > 2 px below); white ring = ball proxy (preview only)"), *rows])
    img.save(IMG / f"{name}.png", optimize=True)
    return img


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def save_gif(frames, path, ms, colors=96):
    path.parent.mkdir(parents=True, exist_ok=True)
    pal = [f.convert("RGB").quantize(colors=colors, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE) for f in frames]
    pal[0].save(path, save_all=True, append_images=pal[1:], duration=ms, loop=0, optimize=False, disposal=1)
    return path


def gif_check(path, src_frames, label, note=""):
    im = Image.open(path)
    n, durs, hs = 0, [], []
    try:
        while True:
            durs.append(im.info.get("duration", 0))
            hs.append(hashlib.md5(im.convert("RGB").tobytes()).hexdigest())
            n += 1
            im.seek(im.tell() + 1)
    except EOFError:
        pass
    distinct_src = len({hashlib.md5(f.convert("RGB").tobytes()).hexdigest() for f in src_frames})
    ok = n >= 48 and distinct_src >= 24 and all(d > 0 for d in durs)
    st = "PASS" if ok else ("BELOW_48_FRAMES_SHORT_CLIP" if note else "FAIL")
    return {"file": str(Path(path).relative_to(ROOT)), "label": label, "stored_frames": n, "distinct_frames": len(set(hs)), "distinct_content_frames": distinct_src,
            "frame_duration_ms": sorted(set(durs)), "total_seconds": round(sum(durs) / 1000, 3), "size": list(Image.open(path).size),
            "bytes": Path(path).stat().st_size, "sha256": sha(path), "readable": True, "status": st, "note": note}


def frames_of(views_dir, name, n):
    return [Image.open(views_dir / name / f"{k:03d}.png").convert("RGB") for k in range(n)]


def clip_gif_views(aid, fps=50, w=260, h=330, sc=0.24, prefix="g", bg=None, cycles=None):
    c = clip(aid)
    d = c["duration_seconds"]
    if c["loop_mode"] == "loop":
        cyc = cycles or max(1, int(np.ceil(2.0 / d)))
        n = int(round(d * fps * cyc))
    else:
        n = int(round(d * fps)) + 1
    return {"name": f"{prefix}_{aid}", "w": w, "h": h, "bg": bg or R.DARK, "frames": n, "dt": 1.0 / fps,
            "chars": [{"x": w // 2 + 6, "y": h - 26, "scale": sc, "clip": R.res(ENT[aid]["source_clip"]), "t0": 0.0, "loop_override": 1 if c["loop_mode"] == "loop" else 0}]}, n


def annotate_clip_frames(aid, meta, vdir, vname, n, fps):
    c = clip(aid)
    d = c["duration_seconds"]
    xf = meta["views"][vname]["chars"][0]["xf"]
    out = []
    evt = {round(e["time_seconds"], 3): e["event_id"] for e in c["events"]}
    for k in range(n):
        t = (k / fps) % d if c["loop_mode"] == "loop" else min(k / fps, d)
        im = Image.open(vdir / vname / f"{k:03d}.png").convert("RGB")
        R.overlay(im, xf, c, t, RIG)
        R.label(im, f"{aid}  {t:.2f}s  {phase_at(c, t)}", (4, 4), size=10)
        near = [v for tt, v in evt.items() if abs(tt - t) <= 0.5 / fps + 1e-6]
        if near:
            R.label(im, "event: " + ", ".join(near), (4, 22), size=10, color=R.WARN)
        out.append(im)
    return out


def group_gif(name, ids, label, fps=50, seconds=None, bg=None, sc=0.24, w=260, h=330):
    """clips side by side, each looping (once-clips restart after a short hold) over a common duration, real time"""
    durs = [clip(a)["duration_seconds"] for a in ids]
    total = seconds or max(2.0, max(durs) + 0.4)
    n = int(round(total * fps))
    views = []
    for a in ids:
        c = clip(a)
        views.append({"name": f"{name}__{a}", "w": w, "h": h, "bg": bg or R.DARK, "frames": n, "dt": 1.0 / fps,
                      "chars": [{"x": w // 2 + 6, "y": h - 26, "scale": sc, "clip": R.res(ENT[a]["source_clip"]), "t0": 0.0, "loop_override": 1}]})
    meta = R.run(views, TMP / name, TMP / f"{name}.log")
    frames = []
    src = []
    for k in range(n):
        cells = []
        raw = []
        for a in ids:
            c = clip(a)
            t = (k / fps) % c["duration_seconds"]
            im = Image.open(TMP / name / f"{name}__{a}" / f"{k:03d}.png").convert("RGB")
            raw.append(im.copy())
            R.overlay(im, meta["views"][f"{name}__{a}"]["chars"][0]["xf"], c, t, RIG)
            R.label(im, f"{a}  {t:.2f}s", (4, 4), size=10)
            R.label(im, phase_at(c, t)[:18], (4, 20), size=10)
            cells.append(im)
        frames.append(R.row(cells))
        src.append(R.row(raw))
    p = save_gif(frames, GIF / f"{name}.gif", int(1000 / fps))
    return gif_check(p, src, label)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ui", type=Path, default=Path("/tmp/m8/ui"))
    ap.add_argument("--only", default="")
    a = ap.parse_args()
    IMG.mkdir(parents=True, exist_ok=True)
    GIF.mkdir(parents=True, exist_ok=True)
    TMP.mkdir(parents=True, exist_ok=True)
    made = {}
    gifs = []
    if a.only in ("", "images"):
        # contact sheets
        groups = {"locomotion_contact_sheet": (["idle", "walk", "run", "sprint", "run_start", "run_stop"], "Locomotion"),
                  "dribble_contact_sheet": (["dribble_walk", "dribble_run", "receive_ball", "trap_ball", "turn_with_ball"], "Ball control"),
                  "passing_contact_sheet": (["short_pass", "long_pass", "through_pass"], "Passing"),
                  "defending_contact_sheet": (["standing_tackle", "sliding_tackle", "block", "interception"], "Defending"),
                  "aerial_contact_sheet": (["jump", "header", "landing", "volley"], "Aerial (+ volley)"),
                  "goalkeeper_contact_sheet": (["gk_ready", "gk_catch", "gk_dive"], "Goalkeeper"),
                  "reaction_contact_sheet": (["celebration", "disappointed", "hit_reaction"], "Reactions")}
        for n, (ids, title) in groups.items():
            contact_sheet(ids, n, f"{title} contact sheet - 8 samples per clip")
            made[n] = True
        contact_sheet(["walk", "run", "sprint"], "walk_run_sprint_comparison", "Walk vs Run vs Sprint - same 8 normalized cycle phases", n=8)
        contact_sheet(["normal_shot", "power_shot"], "normal_shot_vs_power_shot", "Normal shot vs Power shot - 8 samples", n=8)
        # shooting phase breakdown: one frame per phase start + ball contact
        c = clip("normal_shot")
        ph = c["metadata"]["phases"]
        ts = [p["from"] for p in ph] + [c["metadata"]["ball_contact"]["time_seconds"]]
        ts = sorted(set(round(t, 4) for t in ts))
        views = [cell_view(f"ph_{k}", "normal_shot", t, w=260, h=340, sc=0.25) for k, t in enumerate(ts)]
        meta = R.run(views, TMP / "phases", TMP / "phases.log")
        cells = []
        for k, t in enumerate(ts):
            im = Image.open(TMP / "phases" / f"ph_{k}.png").convert("RGB")
            R.overlay(im, meta["views"][f"ph_{k}"]["chars"][0]["xf"], c, t, RIG)
            evs = [e["event_id"] for e in c["events"] if abs(e["time_seconds"] - t) < 1e-4]
            R.label(im, f"{phase_at(c, t + 1e-4)}", (4, 4), size=12)
            R.label(im, f"f{int(round(t * 30))} t={t:.3f}s", (4, 24), size=10)
            if evs:
                R.label(im, ", ".join(evs), (4, 42), size=10, color=R.WARN)
            cells.append(im)
        R.stack([R.header(sum(x.width + 4 for x in cells), "Normal shot - phase breakdown (anticipation, plant, backswing, acceleration, contact, follow-through, recovery)",
                          "frame at each phase start + the ball_contact event; support foot (far) PLANTED from the plant phase"), R.row(cells)]).save(IMG / "shooting_phase_breakdown.png", optimize=True)
        # library overview: representative frame per clip
        views, picks = [], []
        for aid, e in ENT.items():
            cc = clip(aid)
            bc = cc["metadata"].get("ball_contact")
            pk = next((x["time_seconds"] for x in cc["events"] if x["event_id"] == "animation_peak"), cc["duration_seconds"] * 0.4)
            t = bc["time_seconds"] if bc else pk
            views.append(cell_view(f"ov_{aid}", aid, t))
            picks.append((aid, t))
        meta = R.run(views, TMP / "overview", TMP / "overview.log")
        cells = []
        for aid, t in picks:
            cc = clip(aid)
            im = Image.open(TMP / "overview" / f"ov_{aid}.png").convert("RGB")
            R.overlay(im, meta["views"][f"ov_{aid}"]["chars"][0]["xf"], cc, t, RIG)
            fin = final(aid)
            R.label(im, f"{aid} [{ENT[aid]['category']}]", (4, 4), size=10)
            R.label(im, f"{fin.get('final_status', '?')} {t:.2f}s", (4, 276), size=10, color=R.OK if fin.get("final_status") == "VALIDATED" else R.WARN)
            cells.append(im)
        rows = [R.row(cells[i:i + 6]) for i in range(0, len(cells), 6)]
        R.stack([R.header(rows[0].width, "Football Animation Library V1 - 30 clips (contact / peak frame)", "label = gate status (VALIDATED / NEEDS_REVIEW / REJECTED); "
                          "APPROVED only by the owner"), *rows]).save(IMG / "football_library_overview.png", optimize=True)
        # ball contact validation
        bl = [aid for aid in ENT if clip(aid)["metadata"].get("ball_contact")]
        views = [cell_view(f"bc_{aid}", aid, clip(aid)["metadata"]["ball_contact"]["time_seconds"]) for aid in bl]
        meta = R.run(views, TMP / "ball", TMP / "ball.log")
        cells = []
        bd = json.loads((ROOT / "assets/animations/rig/ball_contact_definition.json").read_text())
        for aid in bl:
            cc = clip(aid)
            bc = cc["metadata"]["ball_contact"]
            im = Image.open(TMP / "ball" / f"bc_{aid}.png").convert("RGB")
            xf = meta["views"][f"bc_{aid}"]["chars"][0]["xf"]
            R.overlay(im, xf, cc, bc["time_seconds"], RIG)
            sk = bd["sockets"][bc["socket"]]
            ev = A.evaluate(cc, bc["time_seconds"])
            g = RIG.globals(ev["rotation_delta_degrees"], {k: tuple(v) for k, v in ev["position_delta_px"].items()})
            sp = R.to_screen(xf, A.apply(g[sk["bone"]], sk["local"]))
            ImageDraw.Draw(im).ellipse([sp[0] - 3, sp[1] - 3, sp[0] + 3, sp[1] + 3], fill=(255, 80, 80))
            R.label(im, f"{aid}", (4, 4), size=10)
            R.label(im, f"{bc['contact_type']} @{bc['time_seconds']:.3f}s {bc['socket']}", (4, 276), size=10)
            cells.append(im)
        rows = [R.row(cells[i:i + 6]) for i in range(0, len(cells), 6)]
        R.stack([R.header(rows[0].width, "Ball contact validation - frame of the gameplay-equivalent contact event",
                          "red dot = contact socket (FK of the clip at the event time), white ring = ball proxy (preview only, not physics)"), *rows]).save(IMG / "ball_contact_validation.png", optimize=True)
        # gameplay scale comparison
        sizes = [64, 96, 128, 192, 256]
        ids = ["run", "normal_shot", "standing_tackle", "header", "gk_catch"]
        views = []
        for aid in ids:
            cc = clip(aid)
            bc = cc["metadata"].get("ball_contact")
            t = bc["time_seconds"] if bc else cc["duration_seconds"] * 0.35
            for s in sizes:
                views.append({"name": f"gs_{aid}_{s}", "w": int(s * 1.0) + 40, "h": int(s * 1.25) + 30, "bg": PITCH,
                              "chars": [{"x": int(s * 0.5) + 20, "y": int(s * 1.25) + 10, "scale": s / 1170.0, "clip": R.res(ENT[aid]["source_clip"]), "t0": t}]})
        R.run(views, TMP / "gscale", TMP / "gscale.log")
        rows = []
        for aid in ids:
            cells = [Image.open(TMP / "gscale" / f"gs_{aid}_{s}.png").convert("RGB") for s in sizes]
            hmax = max(x.height for x in cells)
            pad = [Image.new("RGB", (x.width, hmax), tuple(int(v * 255) for v in PITCH)) for x in cells]
            for p_, x in zip(pad, cells):
                p_.paste(x, (0, hmax - x.height))
            lab = Image.new("RGB", (130, hmax), R.BG)
            R.label(lab, aid, (4, 6), size=12)
            rows.append(R.row([lab] + pad))
        R.stack([R.header(max(r.width for r in rows), "Gameplay scale comparison - character height 64 / 96 / 128 / 192 / 256 px on pitch green",
                          "llvmpipe render, not a device screenshot"), *rows]).save(IMG / "gameplay_scale_comparison.png", optimize=True)
        # foot lock before / after (kick probe M07 vs kick_probe_v2 M08)
        kv2 = ROOT / "assets/animations/football/regression/kick_probe_v2.json"
        if kv2.exists():
            old = A.load(ROOT / "assets/animations/probes/kick_probe.json")
            new = A.load(kv2)
            ts = [0.35, 0.45, 0.5222, 0.55, 0.62, 0.8]
            views = []
            for k, t in enumerate(ts):
                for tag, path in (("m07", "assets/animations/probes/kick_probe.json"), ("m08", "assets/animations/football/regression/kick_probe_v2.json")):
                    views.append({"name": f"fl_{tag}_{k}", "w": 240, "h": 320, "bg": R.DARK, "chars": [{"x": 126, "y": 292, "scale": 0.23, "clip": R.res(path), "t0": t}]})
            meta = R.run(views, TMP / "footlock", TMP / "footlock.log")
            rows = []
            for tag, c_ in (("m07", old), ("m08", new)):
                cells = []
                for k, t in enumerate(ts):
                    im = Image.open(TMP / "footlock" / f"fl_{tag}_{k}.png").convert("RGB")
                    st, fp = R.overlay(im, meta["views"][f"fl_{tag}_{k}"]["chars"][0]["xf"], c_, t, RIG)
                    R.label(im, f"t={t:.3f}s", (4, 4), size=10)
                    R.label(im, f"far {st['far']} {fp['far']['lowest'][1] - fp['far']['ground_y']:+.1f}px", (4, 298), size=10)
                    cells.append(im)
                lab = Image.new("RGB", (150, 320), R.BG)
                R.label(lab, "Module 07 kick_probe" if tag == "m07" else "Module 08 kick_probe_v2", (4, 6), size=11)
                R.label(lab, "(unchanged)" if tag == "m07" else "same keys, 08C lock", (4, 26), size=10)
                rows.append(R.row([lab] + cells))
            kr = json.loads((ROOT / "tests/animation/results/football/kick_regression.json").read_text())
            sub = (f"support foot lock error {kr['module07_kick_probe']['support_far']['foot_lock_error_px']} -> {kr['module08_kick_probe_v2']['support_far']['foot_lock_error_px']} px, "
                   f"penetration {kr['module07_kick_probe']['max_penetration_px']} -> {kr['module08_kick_probe_v2']['max_penetration_px']} px (Module 08 outline metric, same contract)")
            R.stack([R.header(rows[0].width, "Foot lock before / after - support foot (far) of the kick", sub), *rows]).save(IMG / "foot_lock_before_after.png", optimize=True)
        # rest pose regression (06.2 framing, pixel exact)
        defn = json.loads((ROOT / "assets/characters/base/metadata/character_definition_v4.json").read_text())
        ox, oy = defn["character_origin"]["source"]
        views = [{"name": "rest_static", "w": 1254, "h": 1254, "bg": None, "chars": [{"x": ox, "y": oy, "scale": 1.0, "pose": {}, "pos": {}}]},
                 {"name": "rest_idle_t0", "w": 1254, "h": 1254, "bg": None, "chars": [{"x": ox, "y": oy, "scale": 1.0, "actions": [{"frame": 0, "play": "res://assets/animations/probes/rest_probe.json"}]}]}]
        R.run(views, TMP / "rest", TMP / "rest.log")
        ref = np.asarray(Image.open(ROOT / "tests/deformation_refine/results/rest_render/rest__v13__tex.png").convert("RGBA")).astype(int)
        rr = {}
        tiles = []
        for nme in ("rest_static", "rest_idle_t0"):
            im = np.asarray(Image.open(TMP / "rest" / f"{nme}.png").convert("RGBA")).astype(int)
            dm = np.abs(im - ref).max(axis=2)
            rr[nme] = {"changed_px_vs_06_2": int((dm > 0).sum()), "max_channel_diff": int(dm.max())}
            vis = np.where((dm > 0)[..., None], np.array([255, 0, 255]), ref[..., :3] // 3).astype(np.uint8)
            t_ = Image.fromarray(vis).crop((330, 20, 1000, 1240)).resize((335, 610))
            R.label(t_, f"{nme}: {rr[nme]['changed_px_vs_06_2']} px differ", (4, 4), size=11, color=R.OK if rr[nme]["changed_px_vs_06_2"] == 0 else R.BAD)
            tiles.append(t_)
        st = "PASS" if all(v["changed_px_vs_06_2"] == 0 for v in rr.values()) else "FAIL"
        (OUT / "rest_pose_regression.json").write_text(json.dumps({"reference": "tests/deformation_refine/results/rest_render/rest__v13__tex.png",
                                                                    "comparisons": rr, "status": st}, indent=1) + "\n")
        R.stack([R.header(700, f"Rest pose regression vs accepted 06.2 rest render ({st})", "magenta = any channel differs"), R.row(tiles)]).save(IMG / "rest_pose_regression.png", optimize=True)
        # worst deformation cases (visual validator frames)
        vv = ROOT / "tests/animation/results/visual/visual_validation.json"
        if vv.exists():
            vd = json.loads(vv.read_text())
            cases = []
            for aid, r in vd["clips"].items():
                wf = r["worst_frame"]
                if not wf["joints"]:
                    continue
                j, m = max(wf["joints"].items(), key=lambda kv: kv[1]["largest_component_px"])
                cases.append((m["largest_component_px"], aid, wf, j, m))
            cases.sort(reverse=True)
            cells = []
            for lg, aid, wf, j, m in cases[:8]:
                fpath = ROOT / "tests/animation/results/visual/frames" / f"{wf['frame_png']}.png"
                im = Image.open(fpath).convert("RGBA")
                bgc = Image.new("RGBA", im.size, (70, 70, 74, 255))
                bgc.alpha_composite(im)
                cc = clip(aid)
                ev = A.evaluate(cc, wf["t"])
                rot, pos = ev["rotation_delta_degrees"], {k: tuple(v) for k, v in ev["position_delta_px"].items()}
                import visual_validator as VV
                jb, rad = VV.JOINTS[j]
                xf = [1.0, 0.0, 0.0, 1.0, VV.OX, VV.OY]
                cx, cy = R.to_screen(xf, RIG.joint_positions(rot, pos)[jb]["start"])
                crop = bgc.crop((int(cx - 160), int(cy - 160), int(cx + 160), int(cy + 160))).convert("RGB")
                d = ImageDraw.Draw(crop)
                d.ellipse([160 - rad, 160 - rad, 160 + rad, 160 + rad], outline=(255, 200, 0), width=2)
                R.label(crop, f"{aid} t={wf['t']:.2f}s {j}", (4, 4), size=11)
                R.label(crop, f"{m['status']}  excess {m['excess_px']} largest {m['largest_component_px']} outline+{m['outline_breaks']}", (4, 300), size=10,
                        color=R.BAD if m["status"] == "REJECTED" else R.WARN)
                cells.append(crop)
            if cells:
                rows = [R.row(cells[i:i + 4]) for i in range(0, len(cells), 4)]
                R.stack([R.header(rows[0].width, "Worst deformation cases - Godot frames at source resolution, joint ROI (yellow)",
                                  "metrics vs the accepted rest render; envelope = Module 06.2 per-joint accepted maxima"), *rows]).save(IMG / "worst_deformation_cases.png", optimize=True)
        # UI captures
        for src, dst in (("animation_library_browser.png", "animation_library_browser.png"), ("multi_instance_preview.png", "multi_instance_preview.png")):
            if (a.ui / src).exists():
                Image.open(a.ui / src).convert("RGB").save(IMG / dst, optimize=True)
        bd_ = OUT / "images/baseline_defects.png"
        print("images done", sorted(p.name for p in IMG.glob("*.png")), bd_.exists())
    if a.only in ("", "gifs"):
        # 30 individual clip GIFs (real time, 25 fps; loops show >= 2 s)
        views, ns = [], {}
        for aid in ENT:
            v, n = clip_gif_views(aid, cycles=None)
            views.append(v)
            ns[aid] = n
        meta = R.run(views, TMP / "clipgifs", TMP / "clipgifs.log")
        for aid in ENT:
            src = frames_of(TMP / "clipgifs", f"g_{aid}", ns[aid])
            fr = annotate_clip_frames(aid, meta, TMP / "clipgifs", f"g_{aid}", ns[aid], 50)
            p = save_gif(fr, GIF / "clips" / f"{aid}.gif", 20, colors=64)
            c = clip(aid)
            note = "" if ns[aid] >= 48 else f"once-clip of {c['duration_seconds']} s at real time 50 fps = {ns[aid]} frames (not slowed down, not duplicated)"
            gifs.append(gif_check(p, src, f"clip {aid}", note))
        # group GIFs
        gifs.append(group_gif("idle_preview", ["idle", "gk_ready"], "idle"))
        gifs.append(group_gif("locomotion_comparison", ["walk", "run", "sprint"], "locomotion"))
        gifs.append(group_gif("dribble_preview", ["dribble_walk", "dribble_run"], "dribble"))
        gifs.append(group_gif("ball_control_preview", ["receive_ball", "trap_ball", "turn_with_ball"], "ball control"))
        gifs.append(group_gif("passing_comparison", ["short_pass", "long_pass", "through_pass"], "passing"))
        gifs.append(group_gif("shooting_comparison", ["normal_shot", "power_shot", "volley"], "shooting"))
        gifs.append(group_gif("tackle_preview", ["standing_tackle", "sliding_tackle", "block", "interception"], "defending", sc=0.2, w=230, h=300))
        gifs.append(group_gif("aerial_preview", ["jump", "header", "landing"], "aerial"))
        gifs.append(group_gif("celebration_preview", ["celebration", "disappointed", "hit_reaction"], "reactions"))
        gifs.append(group_gif("goalkeeper_preview", ["gk_ready", "gk_catch", "gk_dive"], "goalkeeper", sc=0.2, w=300, h=300))
        # moving preview: world-space, virtual speed (character node moves; camera fixed) - shows foot sliding in the world
        fps = 25
        mv = []
        for aid in ["walk", "run", "sprint", "dribble_run"]:
            c = clip(aid)
            v = c["metadata"]["locomotion"]["virtual_speed_px_s"]
            sc = 0.2
            n = int(round(max(2.0, c["duration_seconds"] * 3) * fps))
            mv.append((aid, v, sc, n))
        views = []
        for aid, v, sc, n in mv:
            for k in range(n):
                t = k / fps
                x = 40 + (v * sc * t) % 520
                views.append({"name": f"mv_{aid}_{k:03d}", "w": 640, "h": 280, "bg": PITCH, "chars": [{"x": x, "y": 250, "scale": sc, "clip": R.res(ENT[aid]["source_clip"]), "t0": t % c["duration_seconds"] if False else t}]})
        meta = R.run(views, TMP / "moving", TMP / "moving.log")
        nmax = max(n for _, _, _, n in mv)
        frames, src = [], []
        for k in range(nmax):
            rows, raws = [], []
            for aid, v, sc, n in mv:
                kk = k % n
                im = Image.open(TMP / "moving" / f"mv_{aid}_{kk:03d}.png").convert("RGB")
                raws.append(im.copy())
                c = clip(aid)
                t = (kk / fps) % c["duration_seconds"]
                R.overlay(im, meta["views"][f"mv_{aid}_{kk:03d}"]["chars"][0]["xf"], c, t, RIG, ball=False)
                R.label(im, f"{aid}  preview speed {v:.0f} px/s (x{sc} -> {v * sc:.0f})", (4, 4), size=11)
                rows.append(im)
            frames.append(R.stack(rows))
            src.append(R.stack(raws))
        p = save_gif(frames, GIF / "locomotion_moving_preview.gif", int(1000 / fps), colors=96)
        gifs.append(gif_check(p, src, "world-space moving preview (virtual speed = stride / stance time, authoring metadata)"))
        # foot lock before/after GIF + ground blend before/after GIF (runtime AnimPlayer, linear vs ground-aware)
        kv2 = "assets/animations/football/regression/kick_probe_v2.json"
        if (ROOT / kv2).exists():
            n = int(round(1.4 * fps)) + 1
            views = [{"name": "fl_m07", "w": 300, "h": 380, "bg": R.DARK, "frames": n, "dt": 1 / fps, "chars": [{"x": 156, "y": 350, "scale": 0.28, "clip": R.res("assets/animations/probes/kick_probe.json"), "t0": 0, "loop_override": 0}]},
                     {"name": "fl_m08", "w": 300, "h": 380, "bg": R.DARK, "frames": n, "dt": 1 / fps, "chars": [{"x": 156, "y": 350, "scale": 0.28, "clip": R.res(kv2), "t0": 0, "loop_override": 0}]}]
            meta = R.run(views, TMP / "flg", TMP / "flg.log")
            old, new = A.load(ROOT / "assets/animations/probes/kick_probe.json"), A.load(ROOT / kv2)
            frames, src = [], []
            for k in range(n):
                t = min(k / fps, 1.4)
                cells, raws = [], []
                for nm, c in (("fl_m07", old), ("fl_m08", new)):
                    im = Image.open(TMP / "flg" / nm / f"{k:03d}.png").convert("RGB")
                    raws.append(im.copy())
                    R.overlay(im, meta["views"][nm]["chars"][0]["xf"], c, t, RIG, ball=False)
                    R.label(im, ("Module 07 kick_probe" if nm == "fl_m07" else "Module 08 kick_probe_v2") + f"  {t:.2f}s", (4, 4), size=11)
                    cells.append(im)
                frames.append(R.row(cells))
                src.append(R.row(raws))
            p = save_gif(frames, GIF / "foot_lock_before_after.gif", int(1000 / fps))
            gifs.append(gif_check(p, src, "foot lock before / after (same keys, same contract)", "once-clip 1.4 s at real time 25 fps" if n < 48 else ""))
        n = 60
        acts = lambda ga: [{"frame": 0, "play": R.res(ENT["run"]["source_clip"])}, {"frame": 18, "play": R.res(ENT["normal_shot"]["source_clip"]), "blend": 0.3, "ground_aware": ga},
                           {"frame": 40, "play": R.res(ENT["idle"]["source_clip"]), "blend": 0.3, "ground_aware": ga}]
        views = [{"name": "gb_lin", "w": 300, "h": 380, "bg": R.DARK, "frames": n, "dt": 1 / 30, "chars": [{"x": 156, "y": 350, "scale": 0.28, "actions": acts(False)}]},
                 {"name": "gb_ga", "w": 300, "h": 380, "bg": R.DARK, "frames": n, "dt": 1 / 30, "chars": [{"x": 156, "y": 350, "scale": 0.28, "actions": acts(True)}]}]
        meta = R.run(views, TMP / "gb", TMP / "gb.log")
        frames, src, worst = [], [], (0.0, 0)
        import importlib
        for k in range(n):
            cells, raws = [], []
            for nm in ("gb_lin", "gb_ga"):
                im = Image.open(TMP / "gb" / nm / f"{k:03d}.png").convert("RGB")
                raws.append(im.copy())
                stt = meta["views"][nm]["frames"][k][0] if meta["views"][nm].get("frames") else {}
                R.label(im, ("Module 07 linear crossfade" if nm == "gb_lin" else "Module 08 ground-aware") + f"  f{k}", (4, 4), size=11)
                R.label(im, f"{stt.get('from', '')}->{stt.get('clip', '')} w={stt.get('w', 1):.2f} dy={stt.get('ground_dy', 0):.1f}", (4, 22), size=10)
                # ground line of the character (white)
                xf = meta["views"][nm]["chars"][0]["xf"]
                for s, gy in (("near", 0.0), ("far", -10.0)):
                    a_, b_ = R.to_screen(xf, (-260, gy)), R.to_screen(xf, (260, gy))
                    ImageDraw.Draw(im).line([a_, b_], fill=(255, 255, 255) if s == "near" else (190, 190, 190), width=1)
                cells.append(im)
            frames.append(R.row(cells))
            src.append(R.row(raws))
        p = save_gif(frames, GIF / "ground_blend_before_after.gif", 33)
        gifs.append(gif_check(p, src, "runtime crossfade run -> normal_shot -> idle (0.3 s blends): linear vs ground-aware"))
        R.stack([R.header(frames[0].width, "Ground-aware blend before / after (runtime AnimPlayer, 0.3 s crossfades run -> normal_shot -> idle)",
                          "left: Module 07 linear crossfade, right: Module 08 ground-aware (visual root correction only while blending); frames 20 / 28 / 44"),
                 *[frames[i] for i in (20, 28, 44)]]).save(IMG / "ground_blend_before_after.png", optimize=True)
        # UI GIFs: showcase + multi-character demo
        sdir = a.ui / "showcase/blend_m07_vs_ground_aware_m08"
        for nm, d_, lab in (("football_showcase_preview", a.ui / "showcase/walk_run_sprint", "Football Animation Showcase (real scene, comparison mode walk/run/sprint)"),
                            ("multi_character_preview", a.ui / "demo", "22-player demo (real scene, demo controller, depth sorter)")):
            fs = sorted(d_.glob("*.png"))
            if fs:
                raws = [Image.open(f).convert("RGB") for f in fs]
                fr = [x.resize((960, 600), Image.LANCZOS) for x in raws]
                p = save_gif(fr, GIF / f"{nm}.gif", 40 if nm == "football_showcase_preview" else 83, colors=96)
                gifs.append(gif_check(p, raws, lab))
        gv = {"gifs": gifs, "count": len(gifs), "rule": ">= 48 stored frames and >= 24 distinct CONTENT frames (Godot source frames before labels); "
              "short once-clips are rendered at real time and reported, never slowed or duplicated", "all_pass": all(g["status"] == "PASS" for g in gifs if not g["note"])}
        (OUT / "gif_validation.json").write_text(json.dumps(gv, indent=1) + "\n")
        print("gifs", len(gifs), sum(g["status"] == "PASS" for g in gifs), sum(g["bytes"] for g in gifs) // 1024, "KB")


if __name__ == "__main__":
    main()
