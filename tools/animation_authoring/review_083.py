#!/usr/bin/env python3
"""Module 08.3 review assets. Character pixels = Godot renders (frame_render.gd: production scene, accepted rig, same camera / scale,
real time, nothing dropped / duplicated). Transition comparisons: the SAME source state switched at the SAME instant - left: Module 08.2
(08.2 clips + 08.2 crossfade profile), right: Module 08.3 (FootballAnimLibrary.transition = baked contact-aware bridge), runtime AnimPlayer.
Plots = measured data (Godot test outputs / validators).
  python3 review_083.py [--only transitions,golden,sprint,ball,sequence,crowd,images,rest,scale]"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import anim_core as A  # noqa: E402
import ball_targets as BT  # noqa: E402
import render08 as R  # noqa: E402
import review_08 as RV  # noqa: E402
import review_081 as R81  # noqa: E402
import review_081 as RP  # noqa: E402  (plot_series)

OUT = ROOT / "review/module08_3"
IMG, GIF = OUT / "images", OUT / "gifs"
TMP = Path("/tmp/m83/review")
HANDOVER_082 = "4db95fa52e1cf084baf37eecb5e9b90143b8e59f"
ENT = {}
_r3 = json.loads((ROOT / "assets/animations/registry/football_animation_registry_v3.json").read_text())
for e in _r3["animations"]:
    ENT[f"v3:{e['animation_id']}"] = e
_r82 = json.loads(subprocess.run(["git", "show", f"{HANDOVER_082}:assets/animations/registry/football_animation_registry_v3.json"], cwd=ROOT,
                                 capture_output=True).stdout)
for e in _r82["animations"]:
    ENT[f"v82:{e['animation_id']}"] = e
RV.OUT, RV.IMG, RV.GIF, RV.TMP, RV.ENT = OUT, IMG, GIF, TMP, ENT
RIG = A.Rig()
GOLDEN = ["idle", "walk", "run", "sprint", "short_pass", "normal_shot"]
TP3 = json.loads((ROOT / "assets/animations/registry/animation_transition_profiles_v3.json").read_text())["profiles"]
MATRIX = [("idle", "walk"), ("walk", "idle"), ("walk", "run"), ("run", "walk"), ("run", "sprint"), ("sprint", "run"), ("run", "idle"),
          ("idle", "short_pass"), ("run", "short_pass"), ("short_pass", "idle"), ("short_pass", "run"), ("idle", "normal_shot"),
          ("run", "normal_shot"), ("normal_shot", "idle"), ("normal_shot", "run")]
CRITICAL_GIFS = ["idle->walk", "walk->run", "run->sprint", "sprint->run", "run->idle", "run->short_pass", "run->normal_shot", "short_pass->run",
                 "normal_shot->run"]
FPS = 50


def clip(aid):
    return A.load(ROOT / ENT[aid]["source_clip"])


PAL = [(110, 210, 120), (240, 90, 90), (120, 170, 255), (240, 190, 70), (200, 120, 230), (90, 220, 220), (230, 230, 230), (160, 160, 170)]


def _plot(path, title, series, ylab="px"):
    """series = [(label, [(x, y), ...])] -> review_081.plot_series format, fixed palette"""
    RP.plot_series(path, title, [(lab, [x for x, _ in pts], [y for _, y in pts], PAL[i % len(PAL)]) for i, (lab, pts) in enumerate(series)], ylab=ylab,
                   w=1500, h=560)


def _tok(tok, e):
    return tok == "*" or any(t in (e["animation_id"], e.get("transition_profile")) for t in tok.split("|"))


def profile82(a, b):
    ea, eb = ENT[f"v82:{a}"], ENT[f"v82:{b}"]
    for p in TP3:
        if _tok(p["from"], ea) and _tok(p["to"], eb):
            return p
    return {"blend_seconds": 0.15, "ground_policy": "ground_aware"}


def t_switch(a, ph):
    c = clip(f"v3:{a}")
    d = c["duration_seconds"]
    return d * ph if c["loop_mode"] == "loop" else d * (0.55 + 0.45 * ph)


def transition_views(name, a, b, ts, pre=0.3, post=1.2, w=300, h=340, sc=0.24):
    k_sw = int(round(pre * FPS))
    n = int(round((pre + post) * FPS))
    v82 = {"name": f"{name}__082", "w": w, "h": h, "bg": R.DARK, "frames": n, "dt": 1.0 / FPS,
           "chars": [{"x": w // 2 + 6, "y": h - 26, "scale": sc, "actions": [
               {"frame": 0, "play": R.res(ENT[f"v82:{a}"]["source_clip"]), "seek": max(ts - pre, 0.0)},
               {"frame": k_sw, "play": R.res(ENT[f"v82:{b}"]["source_clip"]), "profile": profile82(a, b)}]}]}
    v83 = {"name": f"{name}__083", "w": w, "h": h, "bg": R.DARK, "frames": n, "dt": 1.0 / FPS,
           "chars": [{"x": w // 2 + 6, "y": h - 26, "scale": sc, "actions": [
               {"frame": 0, "play": R.res(ENT[f"v3:{a}"]["source_clip"]), "seek": max(ts - pre, 0.0)},
               {"frame": k_sw, "play": R.res(ENT[f"v3:{b}"]["source_clip"]), "transition": True}]}]}
    return [v82, v83], n, k_sw


def transitions_all():
    """one Godot batch with all 15 comparisons (phase 0.37 for loops, 0.52 for actions - the 08.2 GIF phases)"""
    views, info = [], {}
    for a, b in MATRIX:
        key = f"{a}->{b}"
        ph = 0.52 if b in ("short_pass", "normal_shot") or a in ("short_pass", "normal_shot") else 0.37
        ts = t_switch(a, ph)
        name = key.replace("->", "_to_")
        vv, n, k_sw = transition_views(name, a, b, ts)
        views += vv
        info[key] = (name, n, k_sw, ts, ph)
    meta = R.run(views, TMP / "transitions", TMP / "transitions.log")
    return meta, info


def _cell(meta, vdir, vname, k, title, tag):
    im = Image.open(vdir / vname / f"{k:03d}.png").convert("RGB")
    raw = im.copy()
    st = meta["views"][vname]["frames"][k][0]
    R.label(im, title, (4, 4), size=10)
    R.label(im, f"{st.get('clip', '')} t={float(st.get('t', 0)):.2f} w={float(st.get('w', 1)):.2f}" + (" BRIDGE" if st.get("bridge") else "")
            + (" wait" if st.get("pending") else ""), (4, 20), size=10, color=R.WARN if (st.get("from") or st.get("pending")) else R.FG)
    R.label(im, tag, (4, 36), size=10, color=R.MUTED)
    return im, raw, st


def transition_gifs(meta, info, gt83, gt82):
    rep = []
    vdir = TMP / "transitions"
    for key, (name, n, k_sw, ts, ph) in info.items():
        if key not in CRITICAL_GIFS:
            continue
        frames, src = [], []
        for k in range(n):
            tt = (k - k_sw) / FPS
            c1, r1, _ = _cell(meta, vdir, f"{name}__082", k, f"08.2 profile  excess {gt82[key]['max_excess_step_px']:.2f}px", f"t={tt:+.2f}s from request")
            c2, r2, _ = _cell(meta, vdir, f"{name}__083", k, f"08.3 bridge  excess {gt83[key]['max_excess_step_px']:.2f}px", f"t={tt:+.2f}s from request")
            frames.append(R.row([c1, c2]))
            src.append(R.row([r1, r2]))
        p = RV.save_gif(frames, GIF / f"{name}.gif", int(1000 / FPS))
        rep.append(RV.gif_check(p, src, f"{key}: 08.2 (left) vs 08.3 (right), same source state, request at frame {k_sw}, {FPS} fps real time, phase {ph}"))
    # the six other required transitions, grouped (2 rows x 3 pairs)
    others = [k for k in info if k not in CRITICAL_GIFS]
    n = max(info[k][1] for k in others)
    frames, src = [], []
    for k in range(n):
        rows, raws = [], []
        for i in range(0, len(others), 3):
            cells, rr = [], []
            for key in others[i:i + 3]:
                name, nn, k_sw, ts, ph = info[key]
                kk = min(k, nn - 1)
                c1, r1, _ = _cell(meta, vdir, f"{name}__082", kk, f"{key} 08.2", f"{(kk - k_sw) / FPS:+.2f}s")
                c2, r2, _ = _cell(meta, vdir, f"{name}__083", kk, f"{key} 08.3", f"{(kk - k_sw) / FPS:+.2f}s")
                cells += [c1, c2]
                rr += [r1, r2]
            rows.append(R.row(cells))
            raws.append(R.row(rr))
        frames.append(R.stack(rows))
        src.append(R.stack(raws))
    small = [f.resize((f.width // 2, f.height // 2)) for f in frames]
    p = RV.save_gif(small, GIF / "other_six_transitions.gif", int(1000 / FPS))
    rep.append(RV.gif_check(p, src, "idle->short_pass, idle->normal_shot, walk->idle, run->walk, short_pass->idle, normal_shot->idle: 08.2 | 08.3 pairs (half size)"))
    # before / after strips (PNG)
    for key in ("idle->walk", "run->idle", "run->short_pass", "run->normal_shot", "run->sprint", "sprint->run"):
        name, n, k_sw, ts, ph = info[key]
        ks = [k_sw - 5] + [k_sw + int(x * FPS) for x in (0.04, 0.1, 0.2, 0.3, 0.45, 0.6, 0.8)]
        ks = [min(max(0, k), n - 1) for k in ks]
        r82 = R.row([_cell(meta, vdir, f"{name}__082", k, f"08.2 {(k - k_sw) / FPS:+.2f}s", "")[0] for k in ks])
        r83 = R.row([_cell(meta, vdir, f"{name}__083", k, f"08.3 {(k - k_sw) / FPS:+.2f}s", "")[0] for k in ks])
        R.stack([R.header(r82.width, f"{key}: Module 08.2 profile (top) vs Module 08.3 bridge (bottom)",
                          f"V2 excess {gt82[key]['max_excess_step_px']:.2f} -> {gt83[key]['max_excess_step_px']:.2f} px; root pop {gt82[key]['max_root_pop_px']:.2f} -> "
                          f"{gt83[key]['max_root_pop_px']:.2f} px; same source state, request at 0.00 s"), r82, r83]).save(IMG / f"{name}_before_after.png")
    # phase sheet of the run -> normal_shot bridge (08.3 only, every 0.06 s)
    name, n, k_sw, ts, ph = info["run->normal_shot"]
    ks = [k_sw + i * 3 for i in range(14) if k_sw + i * 3 < n]
    R.stack([R.header(300 * 7, "run -> normal_shot: bridge phases (08.3, every 0.06 s from the request)", "BRIDGE = crossfade weight w from the baked table; wait = source still playing"),
             R.row([_cell(meta, vdir, f"{name}__083", k, f"{(k - k_sw) / FPS:+.2f}s", "")[0] for k in ks[:7]]),
             R.row([_cell(meta, vdir, f"{name}__083", k, f"{(k - k_sw) / FPS:+.2f}s", "")[0] for k in ks[7:14]])]).save(IMG / "transition_bridge_phase_sheet.png")
    return rep


def golden_finals():
    rep = []
    for a in GOLDEN:
        c = clip(f"v3:{a}")
        rep.append(RV.group_gif(f"{a}_golden_final", [f"v3:{a}"], f"{a}: Module 08.3 final Golden clip, real time" +
                                (" (refined sprint v4)" if a == "sprint" else " (bytes unchanged since 08.2)" if a != "idle" else " (bytes unchanged since 08)"),
                                seconds=max(2.0, 2 * c["duration_seconds"]) if c["loop_mode"] == "loop" else c["duration_seconds"] + 0.4))
    d = clip("v3:sprint")["duration_seconds"]
    rep.append(RV.group_gif("sprint_5_cycles", ["v3:sprint"], f"08.3 sprint (v4): 5 consecutive cycles (seam every {d:.2f} s)", seconds=round(5 * d, 4)))
    rep.append(RV.group_gif("sprint_geometry_before_after", ["v82:sprint", "v3:sprint"],
                            "sprint: 08.2 (left, shin_far peak 100 deg, triangle 221 ratio 0.019) vs 08.3 (right, peak 97.35 deg, ratio 0.042)", seconds=round(3 * d, 4)))
    return rep


def sprint_moving():
    fps, total, sc = FPS, 3.0, 0.2
    n = int(total * fps)
    w, h = 1500, 300
    views = [{"name": "mv_sprint", "w": 300, "h": h, "bg": None, "frames": n, "dt": 1.0 / fps,
              "chars": [{"x": 150, "y": h - 24, "scale": sc, "clip": R.res(ENT["v3:sprint"]["source_clip"]), "t0": 0.0, "loop_override": 1}]}]
    R.run(views, TMP / "moving", TMP / "moving.log")
    frames = []
    v = clip("v3:sprint")["metadata"]["locomotion"]["virtual_speed_px_s"] * sc
    for k in range(n):
        im = Image.new("RGB", (w, h), (52, 107, 56))
        d = ImageDraw.Draw(im)
        x = int((k / fps) * v) % (w + 300) - 300
        gy = h - 24
        d.line([0, gy, w, gy], fill=(230, 230, 230), width=1)
        for tx in range(0, w, 40):
            d.line([tx, gy, tx, gy + 8], fill=(230, 230, 230), width=1)
        fr = Image.open(TMP / "moving" / "mv_sprint" / f"{k:03d}.png").convert("RGBA")
        im.paste(fr, (x, 0), fr)
        R.label(im, f"08.3 sprint v4, translated by its virtual speed {v / sc:.0f} px/s (authoring metadata) over ground ticks", (6, 4), size=11)
        frames.append(im)
    p = RV.save_gif(frames, GIF / "sprint_moving_preview.gif", int(1000 / fps))
    return [RV.gif_check(p, frames, "sprint moving preview (a planted foot must stay still against the ticks)")]


def ball_gifs():
    rep = []
    for a, b in (("run", "short_pass"), ("run", "normal_shot")):
        name = f"{a}_to_{b}_ball_contact"
        ts = t_switch(a, 0.52)
        pre, post = 0.2, 1.3
        k_sw = int(round(pre * FPS))
        n = int(round((pre + post) * FPS))
        w, h, sc = 360, 360, 0.26
        views = [{"name": name, "w": w, "h": h, "bg": R.DARK, "frames": n, "dt": 1.0 / FPS,
                  "chars": [{"x": w // 2 - 20, "y": h - 26, "scale": sc, "actions": [
                      {"frame": 0, "play": R.res(ENT[f"v3:{a}"]["source_clip"]), "seek": max(ts - pre, 0.0)},
                      {"frame": k_sw, "play": R.res(ENT[f"v3:{b}"]["source_clip"]), "transition": True}]}]}]
        meta = R.run(views, TMP / name, TMP / f"{name}.log")
        xf = meta["views"][name]["chars"][0]["xf"]
        spec = {m["motion_id"]: m for m in json.loads((ROOT / "assets/animations/football_v3/motion_specifications_v3.json").read_text())["motions"]}[b]
        tgt = BT.target_for(spec, RIG)
        bc = clip(f"v3:{b}")["metadata"]["ball_contact"]["time_seconds"]
        frames, src, hit = [], [], None
        for k in range(n):
            st = meta["views"][name]["frames"][k][0]
            im = Image.open(TMP / name / name / f"{k:03d}.png").convert("RGB")
            src.append(im.copy())
            d = ImageDraw.Draw(im)
            cx, cy = R.to_screen(xf, tgt["center"])
            rr = tgt["radius_px"] * sc
            col = (240, 240, 240)
            if st.get("clip") == b and abs(float(st.get("t", 0)) - bc) <= 0.5 / FPS + 1e-6:
                col, hit = (240, 90, 90), k
            d.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], outline=col, width=2)
            R.label(im, f"{a} -> {b} (08.3 bridge)  {(k - k_sw) / FPS:+.2f}s from request", (4, 4), size=10)
            R.label(im, f"{st.get('clip')} t={float(st.get('t', 0)):.3f} w={float(st.get('w', 1)):.2f}" + (" BRIDGE" if st.get("bridge") else ""),
                    (4, 20), size=10, color=R.WARN if st.get("from") else R.FG)
            R.label(im, "independent ball target (red at the ball_contact instant)", (4, 36), size=10, color=R.MUTED)
            frames.append(im)
        p = RV.save_gif(frames, GIF / f"{name}.gif", int(1000 / FPS))
        rep.append(RV.gif_check(p, src, f"{a} -> {b}: ball contact on the transition-plus-action timeline (contact frame {hit})"))
        if hit is not None:
            frames[hit].save(TMP / f"{name}_contact.png")
    tiles = [Image.open(TMP / f"{a}_to_{b}_ball_contact_contact.png") for a, b in (("run", "short_pass"), ("run", "normal_shot"))
             if (TMP / f"{a}_to_{b}_ball_contact_contact.png").exists()]
    if tiles:
        R.stack([R.header(sum(t.width for t in tiles), "Ball contact after a bridged transition (08.3)", "pose at the ball_contact event vs the independent target (red)"),
                 R.row(tiles)]).save(IMG / "ball_contact_after_transition.png")
    return rep


def sequence_gif():
    seq = [("idle", 0.0), ("walk", 1.0), ("run", 2.6), ("sprint", 4.0), ("run", 5.2), ("short_pass", 6.2), ("run", 6.95), ("normal_shot", 8.05), ("idle", 8.9)]
    total = 10.2
    n = int(total * FPS)
    acts = [{"frame": 0, "play": R.res(ENT["v3:idle"]["source_clip"]), "seek": 0.0}]
    for aid, t in seq[1:]:
        acts.append({"frame": int(round(t * FPS)), "play": R.res(ENT[f"v3:{aid}"]["source_clip"]), "transition": True})
    views = [{"name": "sequence", "w": 300, "h": 340, "bg": R.DARK, "frames": n, "dt": 1.0 / FPS,
              "chars": [{"x": 156, "y": 314, "scale": 0.24, "actions": acts}]}]
    meta = R.run(views, TMP / "sequence", TMP / "sequence.log")
    frames, src = [], []
    for k in range(n):
        im = Image.open(TMP / "sequence" / "sequence" / f"{k:03d}.png").convert("RGB")
        src.append(im.copy())
        st = meta["views"]["sequence"]["frames"][k][0]
        R.label(im, f"{k / FPS:5.2f}s  {st.get('clip')}  t={float(st.get('t', 0)):.2f}", (4, 4), size=10)
        R.label(im, ("BRIDGE w=%.2f from %s" % (float(st.get("w", 1)), st.get("from"))) if st.get("bridge") else ("wait (source)" if st.get("pending") else ""),
                (4, 20), size=10, color=R.WARN)
        frames.append(im)
    p = RV.save_gif(frames, GIF / "golden_transition_sequence.gif", int(1000 / FPS))
    return [RV.gif_check(p, src, "Idle -> Walk -> Run -> Sprint -> Run -> Short Pass -> Run -> Normal Shot -> Idle, one character, never reset, real time")]


def crowd_gif():
    rnd = np.random.default_rng(8306)
    ids = GOLDEN
    total = 4.0
    n = int(total * FPS)
    chars = []
    for i in range(8):
        a = ids[int(rnd.integers(0, 4))]
        b = ids[int(rnd.integers(0, 6))]
        c2 = ids[int(rnd.integers(0, 4))]
        acts = [{"frame": 0, "play": R.res(ENT[f"v3:{a}"]["source_clip"]), "seek": float(rnd.uniform(0, 0.5))},
                {"frame": int(rnd.integers(20, 80)), "play": R.res(ENT[f"v3:{b}"]["source_clip"]), "transition": True},
                {"frame": int(rnd.integers(110, 170)), "play": R.res(ENT[f"v3:{c2}"]["source_clip"]), "transition": True}]
        chars.append({"x": 90 + 150 * i, "y": 300, "scale": 0.2, "actions": acts})
    views = [{"name": "crowd", "w": 1290, "h": 330, "bg": R.PITCH, "frames": n, "dt": 1.0 / FPS, "chars": chars}]
    meta = R.run(views, TMP / "crowd", TMP / "crowd.log")
    frames = []
    for k in range(n):
        im = Image.open(TMP / "crowd" / "crowd" / f"{k:03d}.png").convert("RGB")
        R.label(im, f"8 characters, independent sources / phases / requests (seed 8306), {k / FPS:.2f}s", (6, 4), size=11)
        frames.append(im)
    frames[n // 2].save(IMG / "multi_instance_preview.png")
    p = RV.save_gif(frames, GIF / "multi_character_transition_preview.gif", int(1000 / FPS))
    return [RV.gif_check(p, frames, "multi-character transitions (8 characters, every request through FootballAnimLibrary.transition)")]


def data_images():
    g83 = json.loads((ROOT / "tests/animation/results/m083/golden_transitions_v083.json").read_text())["transitions"]
    g82 = json.loads((ROOT / "tests/animation/results/m082/golden_transitions_v3.json").read_text())["transitions"]
    keys = [f"{a}->{b}" for a, b in MATRIX]
    W, H = 1500, 620
    im = Image.new("RGB", (W, H), R.BG)
    d = ImageDraw.Draw(im)
    R.label(im, "Transition metric V2 (max excess step, px) - Module 08.2 (grey) vs 08.3 (green / red), 6 source phases, 1x; dashed = 3 px", (10, 8), size=14)
    x0, y0, y1 = 60, 50, H - 110
    vmax = 24.0
    bw = (W - x0 - 20) / len(keys)
    for i, k in enumerate(keys):
        for j, (v, col) in enumerate(((g82[k]["max_excess_step_px"], (120, 120, 130)), (g83[k]["max_excess_step_px"], R.OK if g83[k]["max_excess_step_px"] <= 3 else R.BAD))):
            hgt = (y1 - y0) * min(v, vmax) / vmax
            xx = x0 + i * bw + 6 + j * (bw / 2 - 4)
            d.rectangle([xx, y1 - hgt, xx + bw / 2 - 8, y1], fill=col)
            R.label(im, f"{v:.1f}", (int(xx), int(y1 - hgt - 14)), size=9)
        R.label(im, k.replace("->", ">\n"), (int(x0 + i * bw + 4), y1 + 6), size=9)
    yy = y1 - (y1 - y0) * 3 / vmax
    for xx in range(x0, W - 20, 12):
        d.line([xx, yy, xx + 6, yy], fill=R.WARN)
    im.save(IMG / "transition_overview.png")
    # root (visual lift) trajectories and foot trajectories of the traced phase (0.37) from the Godot test pose traces
    series_r, series_f = [], []
    for k in ("run->normal_shot", "run->short_pass", "run->idle", "walk->idle"):
        for tag, g in (("08.2", g82), ("08.3", g83)):
            tr = g[k].get("pose_trace") or []
            if tr:
                series_r.append((f"{k} {tag}", [(p["t"], p["dy"]) for p in tr]))
    if series_r:
        _plot(IMG / "transition_root_trajectory.png", "Visual root correction (ground_dy, px) during the transition, source phase 0.37 (Godot)", series_r)
    for k in ("run->normal_shot", "run->idle"):
        for tag, g in (("08.2", g82), ("08.3", g83)):
            tr = g[k].get("pose_trace") or []
            pts = []
            for p in tr:
                rot = {b: float(v) for b, v in p["rot"].items()}
                pos = {b: tuple(v) for b, v in p["pos"].items()}
                jp = RIG.joint_positions(rot, pos)
                pts.append((p["t"], jp["foot_near"]["start"][1] + p["dy"]))
            if pts:
                series_f.append((f"{k} {tag} ankle_near y", pts))
    if series_f:
        _plot(IMG / "transition_foot_trajectory.png", "Near ankle height (character y, px, up = negative) during the transition (Godot pose trace)", series_f)
    tabs = json.loads((ROOT / "assets/animations/registry/transition_bridges_v1.json").read_text())["transitions"]
    ser = []
    for k in ("run->normal_shot", "run->short_pass", "run->idle", "idle->walk"):
        e = tabs[k]["entries"][len(tabs[k]["entries"]) // 3]
        hz = tabs[k]["planner"]["tick_hz"]
        ser.append((f"{k} w (entry {e['source_time']:.3f}s, {e['dest_mode']})", [(i / hz, v) for i, v in enumerate(e["w"])]))
    _plot(IMG / "transition_endpoint_comparison.png", "Baked bridge weight w(t): 0 at the actual source pose, 1 at the destination pose (endpoints exact)", ser, ylab="w")


def sprint_images():
    v2 = json.loads((ROOT / "tests/animation/results/m083/sprint_geometry_v082.json").read_text())
    v3 = json.loads((ROOT / "tests/animation/results/m083/sprint_geometry_v083.json").read_text())
    _plot(IMG / "sprint_geometry_before_after.png", "Sprint: worst triangle area ratio over the cycle (Godot skinning, 240 Hz); dashed = 0.03 production, 0.01 degeneracy",
                   [("08.2 sprint", [(s["t"], s["min_area_ratio"]) for s in v2["samples"]]), ("08.3 sprint (v4)", [(s["t"], s["min_area_ratio"]) for s in v3["samples"]]),
                    ("0.03", [(0, 0.03), (0.52, 0.03)]), ("0.01", [(0, 0.01), (0.52, 0.01)])], ylab="ratio")
    w = v2["worst"]
    t = w["t"]
    views = [{"name": f"sp_{tag}", "w": 1254, "h": 1254, "bg": None,
              "chars": [{"x": 662.78, "y": 1217, "scale": 1.0, "clip": R.res(ENT[f"{tag}:sprint"]["source_clip"]), "t0": t}]} for tag in ("v82", "v3")]
    for hgt in (64, 96, 128, 192, 256):
        for tag in ("v82", "v3"):
            s = hgt / 1170
            views.append({"name": f"gs_{tag}_{hgt}", "w": int(hgt * 1.2), "h": int(hgt * 1.15), "bg": R.PITCH,
                          "chars": [{"x": hgt * 0.6, "y": hgt * 1.08, "scale": s, "clip": R.res(ENT[f"{tag}:sprint"]["source_clip"]), "t0": t}]})
    meta = R.run(views, TMP / "sprint_geo", TMP / "sprint_geo.log")
    tiles = []
    for tag, lab in (("v82", "08.2 (ratio 0.019)"), ("v3", "08.3 v4 (ratio 0.042)")):
        im = Image.open(TMP / "sprint_geo" / f"sp_{tag}.png").convert("RGBA")
        bg = Image.new("RGBA", im.size, (40, 42, 46, 255))
        bg.alpha_composite(im)
        xf = meta["views"][f"sp_{tag}"]["chars"][0]["xf"]
        if tag == "v82":
            d = ImageDraw.Draw(bg)
            pts = [R.to_screen(xf, tuple(v["deformed"])) for v in w["vertices"]]
            d.polygon(pts, outline=(255, 0, 255))
            cx, cy = np.mean([p[0] for p in pts]), np.mean([p[1] for p in pts])
        else:
            cx, cy = cx, cy
        crop = bg.crop((int(cx - 110), int(cy - 110), int(cx + 110), int(cy + 110))).resize((440, 440), Image.NEAREST)
        R.label(crop, f"{lab}  t={t:.4f}s  leg_far #221", (4, 4), size=11)
        tiles.append(crop.convert("RGB"))
    R.stack([R.header(880, "Sprint worst triangle (leg_far #221, back of the far knee) - source scale x2 crop", "magenta = triangle 221 on the 08.2 pose"),
             R.row(tiles)]).save(IMG / "sprint_worst_triangle_overlay.png")
    rows = []
    for tag in ("v82", "v3"):
        rows.append(R.row([Image.open(TMP / "sprint_geo" / f"gs_{tag}_{hgt}.png").convert("RGB") for hgt in (64, 96, 128, 192, 256)]))
    R.stack([R.header(sum(int(h * 1.2) for h in (64, 96, 128, 192, 256)), "Sprint at t=0.4625 s at gameplay heights 64 / 96 / 128 / 192 / 256 px",
                      "top 08.2, bottom 08.3 (same frame)"), rows[0], rows[1]]).save(IMG / "sprint_gameplay_scale.png")


def visual_images():
    vis = json.loads((ROOT / "tests/animation/results/visual_v3_3/visual_validation_v3.json").read_text())
    gt = vis["ground_truth"]
    fdirs = {cid: ROOT / r["frames_dir"] for cid, r in vis["clips"].items()}
    # missing line art: the 08.2 FN fixture vs its control, uncovered boundary pixels in magenta
    import lineart_v1 as LA
    tiles = []
    for cid, ctrl in (("GT_missing_lineart_test_asset", "CTRL_test_asset_path_copy"), ("GT_lineart_segment_missing", "COPY_leg_near_v3")):
        for c_ in (ctrl, cid):
            fd = fdirs[c_]
            name = vis["clips"][c_]["frames"][0]["frame_png"][:-6]
            full = Image.open(fd / f"{name}__full.png").convert("RGBA")
            bg = Image.new("RGBA", full.size, (40, 42, 46, 255))
            bg.alpha_composite(full)
            arr = np.array(bg)
            import visual_validator_083 as VV
            for g in LA.GROUPS:
                gp = fd / f"{name}__{g}.png"
                if gp.exists():
                    u = VV._uncovered_mask(gp, fd / f"{name}__full.png")
                    arr[u] = (255, 0, 255, 255)
            im = Image.fromarray(arr).convert("RGB").crop((850, 450, 1350, 1330)).resize((250, 440))
            R.label(im, ("control" if c_ == ctrl else cid)[:30], (4, 4), size=10)
            tiles.append(im)
    R.stack([R.header(1000, "lineart_v1: uncovered visible part boundary (magenta)", "08.2 FN fixture (whole near-arm outline erased) and the 08.3 segment fixture, each next to its byte-copy control"),
             R.row(tiles)]).save(IMG / "missing_lineart_before_after.png")
    tiles = []
    for cid, v in gt.items():
        if not v["set"].startswith("08.3 holdout"):
            continue
        fd = fdirs[cid]
        name = vis["clips"][cid]["frames"][0]["frame_png"][:-6]
        full = Image.open(fd / f"{name}__full.png").convert("RGBA")
        bg = Image.new("RGBA", full.size, (40, 42, 46, 255))
        bg.alpha_composite(full)
        im = bg.convert("RGB").crop((850, 450, 1350, 1330)).resize((200, 352))
        R.label(im, cid[:26], (4, 4), size=9)
        R.label(im, f"exp {v['expected']} -> {v['outcome']}", (4, 18), size=9, color=R.OK if v["outcome"] in ("TP", "TN") else R.BAD)
        tiles.append(im)
    R.stack([R.header(200 * len(tiles), "Fresh holdout fixtures (seeds 8302 / 8305, never used for tuning)", "ground truth by construction + visibility"),
             R.row(tiles)]).save(IMG / "visual_validator_holdout_fixtures.png")


def gameplay_and_idle():
    ga = json.loads((OUT / "golden_visual_acceptance.json").read_text())
    rows = []
    for a in GOLDEN:
        r = ga["clips"][a]
        worst_t = None
        for g in r["groups"]:
            if g["class"] in ("V1", "V4", "V3"):
                worst_t = g["worst"]["t"]
                break
        rows.append((a, worst_t if worst_t is not None else 0.0))
    views = []
    for a, t in rows:
        for hgt in (64, 96, 128):
            views.append({"name": f"gp_{a}_{hgt}", "w": int(hgt * 1.25), "h": int(hgt * 1.15), "bg": R.PITCH,
                          "chars": [{"x": hgt * 0.62, "y": hgt * 1.08, "scale": hgt / 1170, "clip": R.res(ENT[f"v3:{a}"]["source_clip"]), "t0": t}]})
    R.run(views, TMP / "gp", TMP / "gp.log")
    cells = []
    for a, t in rows:
        cells.append(R.stack([R.row([Image.open(TMP / "gp" / f"gp_{a}_{hgt}.png").convert("RGB") for hgt in (64, 96, 128)]),
                              _txt(f"{a} t={t:.3f}s ({ga['clips'][a]['recommended_status'].split('/')[-1].strip()})", 300)]))
    R.stack([R.header(sum(c.width for c in cells), "Golden Six at gameplay heights 64 / 96 / 128 px - worst warning frame of each clip", "Godot renders, linear filtering"),
             R.row(cells)]).save(IMG / "golden_six_gameplay_scale.png")
    # overview of the warning classes
    W = 1300
    im = Image.new("RGB", (W, 80 + 46 * 6), R.BG)
    R.label(im, "Golden visual warnings by class (V1 new defect / V2 accepted rig limitation / V3 measurement artifact / V4 minor, owner acceptance)", (10, 8), size=13)
    for i, a in enumerate(GOLDEN):
        r = ga["clips"][a]
        c = r["class_counts"]
        R.label(im, f"{a:12s} technical {r['technical_validation']:5s}  V1 {c['V1']}  V2 {c['V2']}  V3 {c['V3']}  V4 {c['V4']}  -> {r['recommended_status']}",
                (10, 46 + 46 * i), size=13, color=R.BAD if c["V1"] else R.OK)
        R.label(im, ("V4: " + ", ".join(r["minor_issues_V4"]))[:150], (30, 64 + 46 * i), size=10, color=R.MUTED)
    im.save(IMG / "golden_visual_warning_overview.png")
    # idle wrist warning
    vis = json.loads((ROOT / "tests/animation/results/visual_v3_3/visual_validation_v3.json").read_text())
    f = [x for x in vis["clips"]["idle"]["frames"] if x["status"] == "NEEDS_REVIEW"]
    if f:
        fr = f[0]
        meta_t = fr["t"]
        views = [{"name": "iw_src", "w": 1254, "h": 1254, "bg": [1.0, 1.0, 1.0],
                  "chars": [{"x": 662.78, "y": 1217, "scale": 1.0, "clip": R.res(ENT["v3:idle"]["source_clip"]), "t0": meta_t}]}]
        views += [{"name": f"iw_{hgt}", "w": int(hgt * 1.25), "h": int(hgt * 1.15), "bg": R.PITCH,
                   "chars": [{"x": hgt * 0.62, "y": hgt * 1.08, "scale": hgt / 1170, "clip": R.res(ENT["v3:idle"]["source_clip"]), "t0": meta_t}]}
                  for hgt in (64, 96, 128, 192, 256)]
        meta = R.run(views, TMP / "iw", TMP / "iw.log")
        z = Image.open(TMP / "iw" / "iw_src.png").convert("RGB")
        xf = meta["views"]["iw_src"]["chars"][0]["xf"]
        ev = A.evaluate(clip("v3:idle"), meta_t)
        jp = RIG.joint_positions(ev["rotation_delta_degrees"], {k: tuple(v) for k, v in ev["position_delta_px"].items()})
        sx, sy = R.to_screen(xf, jp["hand_far"]["start"])
        crop = z.crop((int(sx - 50), int(sy - 50), int(sx + 50), int(sy + 50))).resize((400, 400), Image.NEAREST)
        R.label(crop, "far wrist, x4 NEAREST (source scale)", (4, 4), size=11, color=(0, 0, 0))
        small = [Image.open(TMP / "iw" / f"iw_{h_}.png").convert("RGB") for h_ in (64, 96, 128, 192, 256)]
        fullv = z.crop((330, 20, 1000, 1240)).resize((300, 546))
        R.stack([R.header(1100, f"Idle far-wrist warning (t={meta_t:.4f}s): excess {fr['joints']['wrist_far']['excess_px']} px, largest component "
                                f"{fr['joints']['wrist_far']['largest_component_px']} px", "idle clip bytes unchanged since Module 08 (v1); full / x4 zoom / gameplay heights 64-256 px"),
                 R.row([fullv, crop] + small)]).save(IMG / "idle_wrist_warning.png")


def _txt(s, w):
    im = Image.new("RGB", (w, 20), R.BG)
    R.label(im, s, (4, 2), size=10)
    return im


def rest():
    R81.TMP, R81.OUT, R81.IMG = TMP, OUT, IMG
    R81.rest_regression()
    rr = json.loads((OUT / "rest_pose_regression.json").read_text())
    rr["module"] = "08.3"
    rr["compared"] = {"accepted_06_2": rr["reference"], "08.2": "same rig + same AnimPlayer path (review/module08_2/rest_pose_regression.json: 0 px)",
                      "08.3": "this render"}
    (OUT / "rest_pose_regression.json").write_text(json.dumps(rr, indent=1) + "\n")
    lossless = ROOT / "tests/animation/results/m083/lossless"
    lossless.mkdir(parents=True, exist_ok=True)
    for n in ("rest_static", "rest_idle_t0"):
        Image.open(TMP / "rest" / f"{n}.png").save(lossless / f"{n}_083.png")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="")
    a = ap.parse_args()
    only = set(x for x in a.only.split(",") if x)
    for d in (IMG, GIF, TMP):
        d.mkdir(parents=True, exist_ok=True)
    rep = []
    gv = OUT / "gif_validation.json"
    old = json.loads(gv.read_text()).get("gifs", []) if gv.exists() else []
    if not only or "transitions" in only:
        meta, info = transitions_all()
        g83 = json.loads((ROOT / "tests/animation/results/m083/golden_transitions_v083.json").read_text())["transitions"]
        g82 = json.loads((ROOT / "tests/animation/results/m082/golden_transitions_v3.json").read_text())["transitions"]
        rep += transition_gifs(meta, info, g83, g82)
    if not only or "golden" in only:
        rep += golden_finals()
    if not only or "sprint" in only:
        rep += sprint_moving()
        sprint_images()
    if not only or "ball" in only:
        rep += ball_gifs()
    if not only or "sequence" in only:
        rep += sequence_gif()
    if not only or "crowd" in only:
        rep += crowd_gif()
    if not only or "images" in only:
        data_images()
        visual_images()
    if not only or "scale" in only:
        gameplay_and_idle()
    if not only or "rest" in only:
        rest()
    names = {r["file"] for r in rep}
    allg = [r for r in old if r["file"] not in names] + rep
    gv.write_text(json.dumps({"fps": FPS, "frame_duration_ms": int(1000 / FPS), "rule": "real time, no frame dropped / duplicated, no motion blur, "
                              "08.2 vs 08.3 comparisons: same camera / scale / playback speed / source state", "gifs": allg}, indent=1) + "\n")
    print(json.dumps([(r["file"].split("/")[-1], r["status"], r["stored_frames"]) for r in rep]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
