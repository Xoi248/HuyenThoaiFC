#!/usr/bin/env python3
"""Module 08.2 review assets. Every character pixel is a Godot render (frame_render.gd, production scene, accepted rig, same camera /
scale, real time, no motion blur, no frame dropped or duplicated); every plot is MEASURED data (golden_metrics / Godot tests / validators).
Ids: "v1:<id>" Module 08, "v2:<id>" Module 08.1, "v3:<id>" Module 08.2 candidate.
  python3 review_082.py [--only images,plots,gifs,transitions,ball,crowd,scale,rest,validator]"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import anim_core as A  # noqa: E402
import ball_targets as BT  # noqa: E402
import golden_metrics as G  # noqa: E402
import render08 as R  # noqa: E402
import review_08 as RV  # noqa: E402
import review_081 as R81  # noqa: E402

OUT = ROOT / "review/module08_2"
IMG, GIF, PLOT = OUT / "images", OUT / "gifs", OUT / "plots"
TMP = Path("/tmp/m82/review")
REGS = {"v1": "football_animation_registry.json", "v2": "football_animation_registry_v2.json", "v3": "football_animation_registry_v3.json"}
ENT = {}
for v, f in REGS.items():
    d = json.loads((ROOT / "assets/animations/registry" / f).read_text())
    for e in d["animations"] + d.get("supporting", []):
        ENT[f"{v}:{e['animation_id']}"] = e
RV.OUT, RV.IMG, RV.GIF, RV.TMP, RV.ENT = OUT, IMG, GIF, TMP, ENT
RIG = A.Rig()
GOLDEN = ["idle", "walk", "run", "sprint", "short_pass", "normal_shot"]
SPECS = {m["motion_id"]: m for m in json.loads((ROOT / "assets/animations/football_v3/motion_specifications_v3.json").read_text())["motions"]}
TP3 = json.loads((ROOT / "assets/animations/registry/animation_transition_profiles_v3.json").read_text())["profiles"]
TP2 = json.loads((ROOT / "assets/animations/registry/animation_transition_profiles_v2.json").read_text())["profiles"]
H_CHAR = 1170.0


def clip(aid):
    return A.load(ROOT / ENT[aid]["source_clip"])


def _tok(tok, e):
    return tok == "*" or any(t in (e["animation_id"], e.get("transition_profile")) for t in tok.split("|"))


def profile(profiles, a, b, reg):
    ea, eb = ENT[f"{reg}:{a}"], ENT[f"{reg}:{b}"]
    for p in profiles:
        if _tok(p["from"], ea) and _tok(p["to"], eb):
            return p
    return {"blend_seconds": 0.15, "ground_policy": "ground_aware"}


# ------------------------------------------------------------------------------------------------------------------------------ GIFs
def golden_gifs():
    rep = []
    for a in GOLDEN:
        rep.append(RV.group_gif(f"{a}_golden", [f"v2:{a}", f"v3:{a}"], f"{a}: Module 08.1 (left) vs 08.2 (right), same camera / scale, real time"))
    for a in ("walk", "run", "sprint"):
        d = clip(f"v3:{a}")["duration_seconds"]
        rep.append(RV.group_gif(f"{a}_5_cycles", [f"v3:{a}"], f"08.2 {a}: 5 consecutive cycles (seam every {d:.2f} s)", seconds=round(5 * d, 4)))
    rep.append(RV.group_gif("contact_acquisition_before_after", ["v2:walk", "v3:walk"], "walk foot strike: 08.1 (ankle kink at t=0.25) vs 08.2 (C2 approach)", seconds=3.0))
    rep.append(RV.group_gif("contact_release_before_after", ["v2:short_pass", "v3:short_pass"],
                            "short pass support-foot release: 08.1 (kink + 77 ms hop) vs 08.2 (forward support step)", seconds=2.0))
    return rep


def moving_preview():
    """in-place clips rendered by Godot, then translated by the clip's own virtual speed (authoring metadata) over a pitch with ground ticks:
    a planted foot must stay still against the ticks (foot sliding is visible)"""
    ids = ["v3:walk", "v3:run", "v3:sprint"]
    fps, total, sc = 50, 3.0, 0.2
    n = int(total * fps)
    w, h = 1500, 300
    views = []
    for a in ids:
        views.append({"name": f"mv_{a.split(':')[1]}", "w": 300, "h": h, "bg": None, "frames": n, "dt": 1.0 / fps,
                      "chars": [{"x": 150, "y": h - 24, "scale": sc, "clip": R.res(ENT[a]["source_clip"]), "t0": 0.0, "loop_override": 1}]})
    R.run(views, TMP / "moving", TMP / "moving.log")
    frames, src = [], []
    rows_y = [0, h, 2 * h]
    for k in range(n):
        im = Image.new("RGB", (w, 3 * h), (52, 107, 56))
        d = ImageDraw.Draw(im)
        for i, a in enumerate(ids):
            v = clip(a)["metadata"]["locomotion"]["virtual_speed_px_s"] * sc
            x = int((k / fps) * v) % (w + 300) - 300
            gy = rows_y[i] + h - 24
            d.line([0, gy, w, gy], fill=(230, 230, 230), width=1)
            for tx in range(0, w, 40):
                d.line([tx, gy, tx, gy + 8], fill=(230, 230, 230), width=1)
            fr = Image.open(TMP / "moving" / f"mv_{a.split(':')[1]}" / f"{k:03d}.png").convert("RGBA")
            im.paste(fr, (x, rows_y[i]), fr)
            R.label(im, f"{a.split(':')[1]}  virtual speed {v / sc:.0f} px/s (authoring metadata)", (6, rows_y[i] + 4), size=11)
        frames.append(im)
        src.append(im)
    p = RV.save_gif(frames, GIF / "locomotion_moving_preview.gif", int(1000 / fps))
    return RV.gif_check(p, src, "08.2 walk / run / sprint translated by their virtual speed over ground ticks")


def transition_gif(name, a, b, t_switch, pre=0.3, post=0.8, fps=50):
    """the SAME source state, switched at the SAME instant, with the 08.1 profile (left) and the 08.2 profile (right), runtime AnimPlayer"""
    views, labels = [], []
    for reg, profs in (("v2", TP2), ("v3", TP3)):
        pr = profile(profs, a, b, reg)
        k_sw = int(round(pre * fps))
        n = int(round((pre + post) * fps))
        views.append({"name": f"{name}__{reg}", "w": 300, "h": 340, "bg": R.DARK, "frames": n, "dt": 1.0 / fps,
                      "chars": [{"x": 156, "y": 314, "scale": 0.24, "actions": [
                          {"frame": 0, "play": R.res(ENT[f"{reg}:{a}"]["source_clip"]), "seek": max(t_switch - pre, 0.0)},
                          {"frame": k_sw, "play": R.res(ENT[f"{reg}:{b}"]["source_clip"]), "profile": pr}]}]})
        labels.append((reg, pr.get("id", "default"), pr.get("blend_seconds")))
    meta = R.run(views, TMP / name, TMP / f"{name}.log")
    n = views[0]["frames"]
    frames, src = [], []
    for k in range(n):
        cells, raw = [], []
        for (reg, pid, bl), v in zip(labels, views):
            im = Image.open(TMP / name / v["name"] / f"{k:03d}.png").convert("RGB")
            raw.append(im.copy())
            st = meta["views"][v["name"]]["frames"][k][0]
            R.label(im, f"{'08.1' if reg == 'v2' else '08.2'} {pid} ({bl}s)", (4, 4), size=10)
            R.label(im, f"{st.get('clip', '')} w={float(st.get('w', 1)):.2f} dy={float(st.get('ground_dy', 0)):.1f}", (4, 20), size=10,
                    color=R.WARN if st.get("from") else R.FG)
            cells.append(im)
        frames.append(R.row(cells))
        src.append(R.row(raw))
    p = RV.save_gif(frames, GIF / f"{name}.gif", int(1000 / fps))
    return RV.gif_check(p, src, f"{a} -> {b}: 08.1 profile vs 08.2 profile (switch at t={t_switch:.3f} s of {a})")


def transitions():
    rep = []
    for name, a, b, ph in (("run_to_idle", "run", "idle", 0.37), ("walk_to_run", "walk", "run", 0.37), ("run_to_sprint", "run", "sprint", 0.37),
                           ("sprint_to_run", "sprint", "run", 0.37), ("run_to_short_pass", "run", "short_pass", 0.52), ("run_to_normal_shot", "run", "normal_shot", 0.52)):
        d = clip(f"v3:{a}")["duration_seconds"]
        rep.append(transition_gif(name, a, b, d * ph))
    return rep


def ball_gifs():
    """independent ball target (ball_targets.target_for: rig rest + spec only) drawn on Godot frames; the ball moves only after the
    measured contact (presentation of the outgoing direction), it is never attached to the foot"""
    rep, stills = [], []
    for a in ("short_pass", "normal_shot"):
        aid = f"v3:{a}"
        c = clip(aid)
        tgt = BT.target_for(SPECS[a], RIG)
        val = BT.validate(c, tgt, RIG)
        fps = 50
        d = c["duration_seconds"]
        n = int(round(d * fps)) + 1
        v = {"name": f"ball_{a}", "w": 420, "h": 380, "bg": R.DARK, "frames": n, "dt": 1.0 / fps,
             "chars": [{"x": 230, "y": 350, "scale": 0.27, "clip": R.res(ENT[aid]["source_clip"]), "t0": 0.0, "loop_override": 0}]}
        meta = R.run([v], TMP / f"ball_{a}", TMP / f"ball_{a}.log")
        xf = meta["views"][v["name"]]["chars"][0]["xf"]
        tb = val["event_time_s"]
        sd = val["suggested_direction"]
        frames, src = [], []
        for k in range(n):
            t = min(k / fps, d)
            im = Image.open(TMP / f"ball_{a}" / v["name"] / f"{k:03d}.png").convert("RGB")
            src.append(im.copy())
            cx, cy = tgt["centre"]
            if t > tb:
                cx, cy = cx + 900.0 * (t - tb) * sd[0], cy + 900.0 * (t - tb) * sd[1]
            p = R.to_screen(xf, (cx, cy))
            rr = tgt["radius_px"] * abs(xf[0])
            dr = ImageDraw.Draw(im)
            dr.ellipse([p[0] - rr, p[1] - rr, p[0] + rr, p[1] + rr], outline=(255, 255, 255), width=2)
            rot, pos = G.FastClip(c).at(t, wrap=False)
            s_ = R.to_screen(xf, BT.socket_at(RIG, rot, pos))
            dr.ellipse([s_[0] - 4, s_[1] - 4, s_[0] + 4, s_[1] + 4], fill=(255, 80, 80))
            R.label(im, f"{a} t={t:.3f}s  target (independent) + instep socket", (4, 4), size=10)
            if abs(t - tb) <= 0.5 / fps + 1e-6:
                R.label(im, f"ball_contact: surface gap {val['contact_distance_px']} px, timing {val['timing_error_s']} s", (4, 22), size=10, color=R.WARN)
                stills.append(im.copy())
            frames.append(im)
        p = RV.save_gif(frames, GIF / f"{a}_ball_contact.gif", int(1000 / fps))
        rep.append(RV.gif_check(p, src, f"{a} independent ball target", f"once clip: {d} s at 50 fps = {n} frames" if n < 48 else ""))
    if stills:
        R.stack([R.header(sum(s.width for s in stills) + 8, "Independent ball contact at the ball_contact event (white = target from rig rest + spec, red = instep socket)"),
                 R.row(stills)]).save(IMG / "independent_ball_contact_preview.png")
    return rep


def crowd():
    fps, total = 30, 2.0
    n = int(fps * total)
    chars = []
    for i in range(22):
        a = GOLDEN[i % 6]
        c = clip(f"v3:{a}")
        chars.append({"x": 70 + 120 * (i % 11), "y": 230 + 230 * (i // 11), "scale": 0.17, "clip": R.res(ENT[f"v3:{a}"]["source_clip"]),
                      "t0": c["duration_seconds"] * ((i * 0.37) % 1.0), "speed": [0.8, 1.0, 1.25][i % 3], "loop_override": 1, "mirror": i >= 11})
    v = {"name": "crowd", "w": 1360, "h": 500, "bg": R.PITCH, "frames": n, "dt": 1.0 / fps, "chars": chars}
    R.run([v], TMP / "crowd", TMP / "crowd.log")
    frames = [Image.open(TMP / "crowd" / "crowd" / f"{k:03d}.png").convert("RGB") for k in range(n)]
    p = RV.save_gif(frames, GIF / "multi_character_golden_preview.gif", int(1000 / fps), colors=128)
    R.stack([R.header(frames[0].width, "22 independent characters, Golden Six (08.2), own clip / phase / speed 0.8-1.25x; team B mirrored"),
             frames[n // 2]]).save(IMG / "multi_instance_preview.png")
    return [RV.gif_check(p, frames, "22 characters, Golden Six, independent time / speed")]


# ----------------------------------------------------------------------------------------------------------------------- images
def sheets():
    RV.contact_sheet([f"v3:{a}" for a in GOLDEN], "golden_six_overview", "Module 08.2 Golden Six (candidate): 8 phases each, same camera / scale")
    for a in GOLDEN:
        RV.contact_sheet([f"v1:{a}", f"v2:{a}", f"v3:{a}"], f"{a}_comparison", f"{a}: Module 08 / 08.1 / 08.2 rows")


def scale():
    ids = [f"v3:{a}" for a in GOLDEN]
    views = []
    for hpx in (64, 96, 128, 192, 256):
        sc = hpx / H_CHAR
        for a in ids:
            c = clip(a)
            views.append({"name": f"s{hpx}_{a.split(':')[1]}", "w": int(hpx * 1.4) + 20, "h": int(hpx * 1.25) + 20, "bg": R.DARK,
                          "chars": [{"x": int(hpx * 0.7) + 10, "y": int(hpx * 1.1) + 10, "scale": sc, "clip": R.res(ENT[a]["source_clip"]), "t0": c["duration_seconds"] * 0.5}]})
    R.run(views, TMP / "scale", TMP / "scale.log")
    rows = []
    for hpx in (64, 96, 128, 192, 256):
        r = R.row([Image.open(TMP / "scale" / f"s{hpx}_{a.split(':')[1]}.png").convert("RGB") for a in ids])
        R.label(r, f"{hpx} px", (2, 2), size=10)
        rows.append(r)
    w = max(r.width for r in rows)
    R.stack([R.header(w, "Gameplay scale: character height 64 / 96 / 128 / 192 / 256 px - Golden Six at mid-clip (08.2)")] + rows).save(IMG / "gameplay_scale_comparison.png")


def validator_images():
    vis = json.loads((ROOT / "tests/animation/results/visual_v3/visual_validation_v3.json").read_text())
    gt = vis["ground_truth"]

    def tile(cid, use_diag=False, w=330, h=360):
        r = vis["clips"][cid]
        f = r["frames"][0] if cid in gt else max(r["frames"], key=lambda x: (G and 0, ["PASS", "ACCEPTED_BASELINE_LIMITATION", "NEEDS_REVIEW", "REJECTED"].index(x["status"])))
        fd = Path(r.get("frames_dir", "tests/animation/results/visual_v3/s0/frames"))
        fd = fd if fd.is_absolute() else ROOT / fd
        im = Image.open(fd / f"{f['diag_png' if use_diag else 'frame_png']}.png").convert("RGBA")
        bb = im.getbbox() or (0, 0, im.width, im.height)
        im = im.crop(bb)
        im.thumbnail((w, h))
        bg = Image.new("RGB", (w, h + 46), (40, 42, 46))
        bg.paste(im, ((w - im.width) // 2, 46), im)
        lab = gt[cid]["outcome"] if cid in gt else r["status"]
        R.label(bg, cid[:44], (4, 2), size=10)
        R.label(bg, f"{lab}  gap {r['gap_status'][:6]} exp {r['exposure_status'][:6]} tear {r['tear_status'][:6]}", (4, 18), size=10,
                color=R.OK if lab in ("TP", "TN", "PASS") else R.BAD)
        return bg
    pos = [c for c in gt if gt[c]["expected"] == "DETECT"]
    neg = [c for c in gt if gt[c]["expected"] == "CLEAN"]
    s = vis["ground_truth_summary"]
    R.stack([R.header(8 + 334 * 4, f"Validator v3 ground truth - fixtures that MUST be detected (TP {s['TP']} / FN {s['FN']})")]
            + [R.row([tile(c) for c in pos[i:i + 4]]) for i in range(0, len(pos), 4)]).save(IMG / "visual_validator_positive_fixtures.png")
    R.stack([R.header(8 + 334 * 4, f"Validator v3 ground truth - clean controls (TN {s['TN']} / FP {s['FP']})")]
            + [R.row([tile(c) for c in neg[i:i + 4]]) for i in range(0, len(neg), 4)]).save(IMG / "visual_validator_negative_fixtures.png")
    R.stack([R.header(8 + 334 * 3, "Diagnostic texture pass: white fill, green line art, blue = expected reconstruction, magenta = unexpected")]
            + [R.row([tile(c, True) for c in ("CTRL_neck_nod_expected_rec", "GT_neck_seam_run081", "GT_knee_near_tear_90")])]).save(IMG / "reconstruction_visibility_preview.png")
    R.stack([R.header(8 + 334 * 3, "Texture exposure fixtures (test-only assets): alpha hole, missing line art, override-path control")]
            + [R.row([tile(c) for c in ("GT_alpha_hole_test_asset", "GT_missing_lineart_test_asset", "CTRL_test_asset_path_copy")])]).save(IMG / "texture_exposure_preview.png")
    R.stack([R.header(8 + 334 * 3, "Worst frame per Golden clip (validator v3, full render)")]
            + [R.row([tile(c) for c in GOLDEN[i:i + 3]]) for i in (0, 3)]).save(IMG / "worst_deformation_cases.png")


# ------------------------------------------------------------------------------------------------------------------------ plots
def plots():
    PLOT.mkdir(parents=True, exist_ok=True)
    rep = {}
    # contact acquisition / release: ankle step per 1/240 s around the 08.1 failing boundaries, 08.1 vs 08.2 (same motion instant)
    for name, a, side, t1, t2, title in (("contact_acquisition_comparison", "walk", "near", 0.25, 0.25 - 0.3 + 0.0, "walk near-foot ACQUISITION"),
                                         ("contact_release_comparison", "short_pass", "far", 0.033, 0.05216, "short_pass support-foot RELEASE")):
        c2, c3 = G.FastClip(clip(f"v2:{a}")), G.FastClip(clip(f"v3:{a}"))
        if a == "walk":
            t2 = (0.25 - 0.3) % 1.0           # 08.2 walk seam moved 0.3 s: the same acquisition is at t = 0.95
        ser = []
        for lab, fc, tb, col in (("08.1", c2, t1, (240, 120, 90)), ("08.2", c3, t2, (110, 210, 120))):
            xs, ys, prev = [], [], None
            for k in range(-24, 25):
                p = G.ankle(RIG, fc, tb + k / 240.0, side)
                if prev is not None:
                    xs.append(k / 240.0)
                    ys.append(math.dist(p, prev))
                prev = p
            ser.append((f"{lab} ankle step / (1/240 s)", xs, ys, col))
        R81.plot_series(IMG / f"{name}.png", f"{title}: ankle step per 1/240 s around the contact instant (x = 0), measured", ser, [(0.0, "contact")])
    # loop seams: F27 quantity along the cycle, seam marked, v2 vs v3
    for a in ("walk", "run", "sprint"):
        ser = []
        for lab, reg, col in (("08.1", "v2", (240, 120, 90)), ("08.2", "v3", (110, 210, 120))):
            fc = G.FastClip(clip(f"{reg}:{a}"))
            d = fc.d
            xs = [i / 240 for i in range(int(d * 240))]
            ys = [G.seam_quantity(fc, t, 1 / 30)[0] for t in xs]
            ser.append((f"{lab} F27 quantity (h=1/30 s) at every phase", xs, ys, col))
        R81.plot_series(PLOT / f"loop_seam_{a}.png", f"{a}: F27 quantity along the cycle; the loop seam is t = 0 (08.1 and 08.2 cycles start at different phases)",
                        ser, [(0.0, "seam")], "deg/s")
    lv = json.loads((OUT / "loop_velocity_validation.json").read_text())["clips"]
    xs = list(range(6))
    ser = [(f"{reg} seam F27 (deg/s)", xs, [lv.get(a, {}).get(reg, {}).get("f27_deg_s", 0) for a in ("idle", "walk", "run", "sprint", "dribble_run", "dribble_walk")], col)
           for reg, col in (("v1", (180, 180, 180)), ("v2", (240, 120, 90)), ("v3", (110, 210, 120)))]
    R81.plot_series(IMG / "loop_velocity_comparison.png", "Loop seam F27 (h=1/30 s) for idle, walk, run, sprint, dribble_run, dribble_walk (x index): Module 08 / 08.1 / 08.2; threshold 360",
                    ser, [(0, "idle"), (1, "walk"), (2, "run"), (3, "sprint"), (4, "dribble_run"), (5, "dribble_walk")], "deg/s")
    # transition root trajectory: Godot trace (phase 0.37) of ground_dy, 08.1 profile vs 08.2 profile
    t2 = json.loads((ROOT / "tests/animation/results/m082/golden_transitions_v2.json").read_text())["transitions"]
    t3 = json.loads((ROOT / "tests/animation/results/m082/golden_transitions_v3.json").read_text())["transitions"]
    for key in ("run->idle", "run->short_pass", "run->normal_shot", "run->sprint"):
        ser = []
        for lab, tt, col in (("08.1 ground_dy (visual root correction, px)", t2, (240, 120, 90)), ("08.2 ground_dy", t3, (110, 210, 120))):
            tr = tt[key]["trace"]
            ser.append((lab, [x["k"] / 60.0 for x in tr], [x["ground_dy"] for x in tr], col))
        R81.plot_series(PLOT / f"transition_root_{key.replace('->', '_to_')}.png", f"{key}: visual root correction per 1/60 s tick (Godot runtime, source phase 0.37)", ser,
                        [(0.0, "blend start")], "px")
    ims = [Image.open(PLOT / f"transition_root_{k}.png") for k in ("run_to_idle", "run_to_short_pass", "run_to_normal_shot", "run_to_sprint")]
    R.stack([R.header(ims[0].width, "Transition root trajectory (measured): 08.1 vs 08.2 profiles")] + ims).save(IMG / "transition_root_trajectory.png")
    # per-clip trajectories: ankle x/y, speed, penetration, contacts / seam / ball marked
    for a in GOLDEN:
        c = clip(f"v3:{a}")
        fc = G.FastClip(c)
        d = fc.d
        xs = [i / 240 for i in range(int(d * 240) + 1)]
        import contacts as C
        sers = {"y": [], "speed": [], "pen": []}
        for side, col in (("near", (110, 170, 240)), ("far", (240, 170, 90))):
            ys, sp, pen = [], [], []
            prev = None
            for t in xs:
                rot, pos = fc.at(t, wrap=False)
                p = RIG.joint_positions(rot, pos)[f"foot_{side}"]["start"]
                ys.append(-p[1])
                sp.append(0.0 if prev is None else math.dist(p, prev) * 240)
                pen.append(C.foot_points(RIG, rot, pos)[side]["penetration_px"])
                prev = p
            sers["y"].append((f"{side} ankle height (px, up)", xs, ys, col))
            sers["speed"].append((f"{side} ankle speed (px/s)", xs, sp, col))
            sers["pen"].append((f"{side} ground penetration (px)", xs, pen, col))
        marks = []
        for cc in c["metadata"]["contacts"]:
            marks += [(cc["from"], f"{cc['side'][0]}+"), (cc["to"], f"{cc['side'][0]}-")]
        if c["loop_mode"] == "loop":
            marks.append((0.0, "seam"))
        bc = c["metadata"].get("ball_contact")
        if bc:
            marks.append((bc["time_seconds"], "ball"))
        for k, ttl in (("y", "ankle height"), ("speed", "ankle speed"), ("pen", "ground penetration")):
            R81.plot_series(PLOT / f"{a}_{k}.png", f"{a} (08.2): {ttl}; + acquisition, - release (n/f = near/far)", sers[k], marks, "px" if k != "speed" else "px/s")
    # foot-lock regression: support-foot (far) lowest-point error over the kick, 08.1 vs 08.2
    import contacts as C
    ser = []
    for lab, reg, col in (("08.1 normal_shot", "v2", (240, 120, 90)), ("08.2 normal_shot", "v3", (110, 210, 120))):
        c = clip(f"{reg}:normal_shot")
        fc = G.FastClip(c)
        con = max([x for x in c["metadata"]["contacts"] if x["side"] == "far"], key=lambda x: x["to"] - x["from"])
        ts = [con["from"] + (con["to"] - con["from"]) * k / 200 for k in range(201)]
        ys = []
        for t in ts:
            rot, pos = fc.at(t, wrap=False)
            f = C.foot_points(RIG, rot, pos)["far"]
            ys.append(abs(f["lowest"][1] - f["ground_y"]))
        ser.append((lab, ts, ys, col))
    R81.plot_series(IMG / "foot_lock_regression.png", "Support foot (far) lock error during the planted interval of normal_shot (|lowest point - ground|), measured", ser, None, "px")
    # ball contact distance
    ser = []
    for a, col in (("short_pass", (110, 210, 120)), ("normal_shot", (110, 170, 240))):
        c = clip(f"v3:{a}")
        fc = G.FastClip(c)
        tgt = BT.target_for(SPECS[a], RIG)
        tb = c["metadata"]["ball_contact"]["time_seconds"]
        ts = [tb + k / 240 for k in range(-48, 49)]
        ys = [math.dist(BT.socket_at(RIG, *fc.at(t, wrap=False)), tgt["centre"]) - tgt["radius_px"] for t in ts]
        ser.append((f"{a} instep-to-ball surface gap", [t - tb for t in ts], ys, col))
    R81.plot_series(PLOT / "ball_contact_distance.png", "Instep socket to INDEPENDENT ball target surface (px; 0 = touching) around the ball_contact event (x = 0)", ser, [(0.0, "event")], "px")
    return rep


def rest():
    R81.TMP = TMP
    R81.OUT = OUT
    R81.IMG = IMG
    R81.rest_regression()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="plots,sheets,scale,validator,golden,moving,transitions,ball,crowd,rest")
    a = ap.parse_args()
    for p in (IMG, GIF, PLOT, TMP):
        p.mkdir(parents=True, exist_ok=True)
    gv = OUT / "gif_validation.json"
    rep = json.loads(gv.read_text()) if gv.exists() else {"gifs": {}}
    todo = a.only.split(",")
    if "plots" in todo:
        plots()
    if "sheets" in todo:
        sheets()
    if "scale" in todo:
        scale()
    if "validator" in todo:
        validator_images()
    if "rest" in todo:
        rest()
    for k, f in (("golden", golden_gifs), ("moving", lambda: [moving_preview()]), ("transitions", transitions), ("ball", ball_gifs), ("crowd", crowd)):
        if k in todo:
            for r in f():
                rep["gifs"][Path(r["file"]).name] = r
    rep["rule"] = ("Godot renders at real time (50 fps unless noted), no frame duplicated or dropped; >= 48 stored / 24 distinct frames or a "
                   "documented short-clip exception; loop GIFs show >= 5 cycles where named *_5_cycles")
    gv.write_text(json.dumps(rep, indent=1) + "\n")
    print({k: v["status"] for k, v in rep["gifs"].items()})


if __name__ == "__main__":
    main()
