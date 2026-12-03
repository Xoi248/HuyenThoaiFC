#!/usr/bin/env python3
"""Module 08.1 review assets: Godot renders (same camera, scale, real time, no motion blur, no frame removed) of the Module 08 baseline (v1)
and the 08.1 candidate (v2) side by side, plus plots of MEASURED data (audit_081 / Godot 08.1 tests / kick regression / visual validator v2).
Reuses the Module 08 render helpers (review_08.py) with versioned ids "v1:<id>" / "v2:<id>".
  python3 review_081.py [--only images,gifs,clips]"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import anim_core as A  # noqa: E402
import audit_081 as AU  # noqa: E402
import render08 as R  # noqa: E402
import review_08 as RV  # noqa: E402

OUT = ROOT / "review/module08_1"
IMG, GIF = OUT / "images", OUT / "gifs"
TMP = Path("/tmp/m81/review")
R1 = json.loads((ROOT / "assets/animations/registry/football_animation_registry.json").read_text())
R2 = json.loads((ROOT / "assets/animations/registry/football_animation_registry_v2.json").read_text())
ENT = {}
for e in R1["animations"]:
    ENT["v1:" + e["animation_id"]] = e
for e in R2["animations"] + R2.get("supporting", []):
    ENT["v2:" + e["animation_id"]] = e
RV.OUT, RV.IMG, RV.GIF, RV.TMP, RV.ENT = OUT, IMG, GIF, TMP, ENT
RIG = A.Rig()
GOLDEN = ["idle", "walk", "run", "sprint", "short_pass", "normal_shot"]
MAIN = [e["animation_id"] for e in R2["animations"]]


def pair(ids):
    return [x for a in ids for x in ("v1:" + a, "v2:" + a)]


def plot_series(path, title, series, marks=None, ylab="px", w=1400, h=520):
    """minimal line plot (PIL) of measured series: series = [(label, xs, ys, (r,g,b))]; marks = [(x, label)]"""
    im = Image.new("RGB", (w, h), (24, 26, 30))
    d = ImageDraw.Draw(im)
    f = RV.R.font(15, True) if hasattr(RV.R, "font") else None
    d.text((14, 8), title, fill=(235, 235, 235), font=f)
    xs_all = [x for _, xs, _, _ in series for x in xs]
    ys_all = [y for _, _, ys, _ in series for y in ys]
    if not xs_all:
        im.save(path)
        return
    x0, x1 = min(xs_all), max(xs_all)
    y0, y1 = min(ys_all), max(ys_all)
    y1 = y1 if y1 > y0 else y0 + 1
    L, T, Rr, B = 70, 40, w - 20, h - 50

    def P(x, y):
        return (L + (x - x0) / max(x1 - x0, 1e-9) * (Rr - L), B - (y - y0) / (y1 - y0) * (B - T))
    d.rectangle([L, T, Rr, B], outline=(90, 90, 96))
    for k in range(5):
        yv = y0 + (y1 - y0) * k / 4
        d.text((6, P(x0, yv)[1] - 7), f"{yv:.1f}", fill=(170, 170, 170), font=RV.R.font(11))
    for (x, lab) in (marks or []):
        px = P(x, y0)[0]
        d.line([px, T, px, B], fill=(200, 160, 60), width=1)
        d.text((px + 3, T + 2), lab, fill=(220, 180, 80), font=RV.R.font(11))
    for i, (lab, xs, ys, col) in enumerate(series):
        pts = [P(x, y) for x, y in zip(xs, ys)]
        if len(pts) > 1:
            d.line(pts, fill=col, width=2)
        d.text((L + 10 + 260 * i, B + 16), lab, fill=col, font=RV.R.font(12))
    d.text((Rr - 260, B + 30), f"x: time (s)   y: {ylab}", fill=(150, 150, 150), font=RV.R.font(11))
    im.save(path)


def ankle_series(cl, side, tb, d, loop, span=0.06, n=240):
    xs, step = [], []
    prev = None
    for k in range(-int(span * n), int(span * n) + 1):
        t = AU.wrapt(tb + k / n, d, loop)
        p = AU.ankle(RIG, cl, t, side)[0]
        if prev is not None:
            xs.append(k / n)
            step.append(float(np.hypot(p[0] - prev[0], p[1] - prev[1])))
        prev = p
    return xs, step


def data_images(meta):
    c1 = json.loads((OUT / "audit/contact_module08_baseline.json").read_text())["boundaries"]
    c2 = {(r["animation_id"], r["edge"], r["side"], r["boundary_s"]): r for r in json.loads((OUT / "audit/contact_candidate_v2.json").read_text())["boundaries"]}
    for edge, name in (("acquire", "contact_acquisition_before_after.png"), ("release", "contact_release_before_after.png")):
        worst = sorted([r for r in c1 if r["edge"] == edge], key=lambda r: -r["f11_snap_px"])[:3]
        tiles = []
        for r in worst:
            a = r["animation_id"]
            d1 = A.load(ROOT / ENT["v1:" + a]["source_clip"])
            d2 = A.load(ROOT / ENT["v2:" + a]["source_clip"])
            # the 08.1 clip may have the boundary at the same normalized time (same spec contacts)
            r2 = c2.get((a, edge, r["side"], r["boundary_s"])) or min([v for k, v in c2.items() if k[0] == a and k[1] == edge and k[2] == r["side"]],
                                                                    key=lambda v: abs(v["boundary_s"] - r["boundary_s"]), default=None)
            x1, s1 = ankle_series(d1, r["side"], r["boundary_s"], d1["duration_seconds"], d1["loop_mode"] == "loop")
            x2, s2 = ankle_series(d2, r["side"], r2["boundary_s"] if r2 else r["boundary_s"], d2["duration_seconds"], d2["loop_mode"] == "loop")
            p = TMP / f"plot_{edge}_{a}_{r['side']}.png"
            p.parent.mkdir(parents=True, exist_ok=True)
            plot_series(p, f"{a} {r['side']} {edge} at t={r['boundary_s']}s - ankle step per 1/240 s (F11 point)   Module 08 snap {r['f11_snap_px']} px -> "
                        f"08.1 {r2['f11_snap_px'] if r2 else 'n/a'} px (threshold {r2['f11_threshold_px'] if r2 else ''})",
                        [("Module 08 (baseline)", x1, s1, (230, 90, 90)), ("Module 08.1 (candidate)", x2, s2, (90, 200, 120))], [(0.0, "contact boundary")], "px / step")
            tiles.append(Image.open(p))
        RV.R.stack(tiles).save(IMG / name)
    # loop velocity comparison
    l1 = json.loads((OUT / "audit/loop_module08_baseline.json").read_text())
    l2 = json.loads((OUT / "audit/loop_candidate_v2.json").read_text())
    tiles = []
    for a in ("sprint", "dribble_run", "run", "walk"):
        ser = []
        for lab, L_, col, key in (("Module 08", l1, (230, 90, 90), "v1:"), ("Module 08.1", l2, (90, 200, 120), "v2:")):
            cl = A.load(ROOT / ENT[key + a]["source_clip"])
            d = cl["duration_seconds"]
            b = L_[a]["seam"]["1/30"]["bone"]
            xs, ys = [], []
            for k in range(-60, 61):
                t = k / 240.0
                v = (A.evaluate(cl, (t + 1 / 240) % d)["rotation_delta_degrees"].get(b, 0) - A.evaluate(cl, t % d)["rotation_delta_degrees"].get(b, 0)) * 240
                xs.append(t)
                ys.append(v)
            ser.append((f"{lab} {b} angular velocity (F27 {L_[a]['seam']['1/30']['seam_max_velocity_jump_deg_s']} deg/s)", xs, ys, col))
        p = TMP / f"loop_{a}.png"
        plot_series(p, f"{a}: angular velocity around the loop seam (t=0), measured on the canonical clip", ser, [(0.0, "loop seam")], "deg/s")
        tiles.append(Image.open(p))
    RV.R.stack(tiles).save(IMG / "loop_velocity_comparison.png")
    # contact trajectory comparison (world-space foot path of the planted foot, run near stance)
    tiles = []
    for a, side in (("run", "near"), ("sprint", "far"), ("walk", "near")):
        ser = []
        for lab, key, col in (("Module 08", "v1:", (230, 90, 90)), ("Module 08.1", "v2:", (90, 200, 120))):
            cl = A.load(ROOT / ENT[key + a]["source_clip"])
            d = cl["duration_seconds"]
            xs = [k / 240 for k in range(int(d * 240))]
            ser.append((f"{lab} ankle y", xs, [AU.ankle(RIG, cl, t, side)[0][1] for t in xs], col))
        cons = [c for c in A.load(ROOT / ENT["v2:" + a]["source_clip"])["metadata"]["contacts"] if c["side"] == side]
        p = TMP / f"traj_{a}.png"
        plot_series(p, f"{a} {side}: ankle height over one cycle (source px, y down) - contact intervals marked", ser,
                    [(c["from"], "contact") for c in cons] + [(c["to"], "release") for c in cons], "px")
        tiles.append(Image.open(p))
    RV.R.stack(tiles).save(IMG / "contact_trajectory_comparison.png")
    # transitions / kick bars
    t1 = json.loads((ROOT / "tests/animation/results/m081/godot_081_v1.json").read_text())["extra"]["transitions_v2"]
    t2 = json.loads((ROOT / "tests/animation/results/m081/godot_081_v2.json").read_text())["extra"]["transitions_v2"]
    keys = [k for k in t2 if not t2[k].get("missing")]
    im = Image.new("RGB", (1500, 60 + 30 * len(keys)), (24, 26, 30))
    dr = ImageDraw.Draw(im)
    dr.text((10, 8), "Transitions (1x, 6 source phases): max EXCESS step px (blend step minus max(source alone, destination alone)) - red Module 08, green 08.1; "
            "grey = raw max step", fill=(230, 230, 230), font=RV.R.font(13))
    mx = max([float(t2[k]["max_step_px"]) for k in keys] + [float(t1.get(k, {}).get("max_step_px", 0) or 0) for k in keys] + [1.0])
    for i, k in enumerate(keys):
        y = 40 + 30 * i
        dr.text((10, y), k, fill=(220, 220, 220), font=RV.R.font(12))
        for j, (tr, col) in enumerate(((t1, (230, 90, 90)), (t2, (90, 200, 120)))):
            r = tr.get(k)
            if not r or r.get("missing"):
                continue
            ex = max(0.0, float(r["by_speed"]["1.0"]["max_excess_step_px"]))
            raw = float(r["max_step_px"])
            yy = y + 4 + 11 * j
            dr.rectangle([260, yy, 260 + raw / mx * 900, yy + 8], fill=(80, 80, 86))
            dr.rectangle([260, yy, 260 + ex / mx * 900, yy + 8], fill=col)
            dr.text((1180, yy - 3), f"excess {ex:.2f}  raw {raw:.1f}  pen {float(r['by_speed']['1.0']['max_pen']):.2f}", fill=col, font=RV.R.font(10))
    im.save(IMG / "transition_discontinuity_comparison.png")
    kr = json.loads((ROOT / "tests/animation/results/football_v2/kick_regression.json").read_text())["summary"]
    im = Image.new("RGB", (1200, 260), (24, 26, 30))
    dr = ImageDraw.Draw(im)
    dr.text((10, 8), "Kick support-foot regression (same Module 07 keys, same contact intervals, boot-outline measurement)", fill=(230, 230, 230), font=RV.R.font(13))
    for i, (k, lab) in enumerate((("module07_kick_probe", "Module 07 kick_probe"), ("module08_baseline_kick_probe_v2", "Module 08 kick_probe_v2"),
                                  ("module08_kick_probe_v2", "Module 08.1 kick_probe_v3"))):
        s = kr[k]
        dr.text((10, 50 + 60 * i), f"{lab:28s} support lock error {s['support_lock_error_px']:6.2f} px   world slide {s['world_slide_px']:5.2f} px   "
                f"penetration {s['penetration_px']:5.2f} px   LIMIT {s['limit_reached']}  UNREACHABLE {s['unreachable']}", fill=(220, 220, 220), font=RV.R.font(13))
        dr.rectangle([10, 72 + 60 * i, 10 + s["support_lock_error_px"] * 25, 82 + 60 * i], fill=(90, 200, 120) if s["support_lock_error_px"] <= 5 else (230, 90, 90))
    im.save(IMG / "kick_foot_lock_regression.png")
    # ground contact before / after (per clip penetration + lock error from the per-clip reports)
    rows = []
    for a in MAIN:
        p1 = ROOT / f"tests/animation/results/football/{a}.python.json"
        p2 = ROOT / (f"tests/animation/results/football_v2/{a}.python.json" if not ENT["v2:" + a].get("carried_over_from") else f"tests/animation/results/football/{a}.python.json")
        g1 = json.loads(p1.read_text())["ground"] if p1.exists() else {}
        g2 = json.loads(p2.read_text())["ground"] if p2.exists() else {}
        lk = lambda g: max([s["foot_lock_error_px"] for s in g.get("sides", {}).values() if s.get("declared_planted_intervals")] or [0])
        rows.append((a, g1.get("max_penetration_px", 0), g2.get("max_penetration_px", 0), lk(g1), lk(g2)))
    im = Image.new("RGB", (1300, 50 + 22 * len(rows)), (24, 26, 30))
    dr = ImageDraw.Draw(im)
    dr.text((10, 8), "Ground contact per clip (authoring, 4 subframes, boot outline): penetration and planted-foot lock error, Module 08 -> 08.1", fill=(230, 230, 230), font=RV.R.font(13))
    for i, (a, p1, p2, l1_, l2_) in enumerate(rows):
        y = 36 + 22 * i
        dr.text((10, y), f"{a:16s} penetration {p1:6.2f} -> {p2:6.2f} px     lock error {l1_:6.2f} -> {l2_:6.2f} px",
                fill=(90, 200, 120) if (p2 <= 2 and l2_ <= 5) else (230, 180, 90), font=RV.R.font(12))
    im.save(IMG / "ground_contact_before_after.png")


def validator_images():
    vd = ROOT / "tests/animation/results/visual_v2"
    fx = json.loads((vd / "visual_fixtures_v2.json").read_text())

    def cell(path, label, w=330, h=300):
        im = Image.open(path).convert("RGBA")
        bb = im.getbbox() or (0, 0, im.width, im.height)
        im = im.crop(bb)
        im.thumbnail((w, h - 40))
        bg = Image.new("RGB", (w, h), (24, 26, 30))
        bg.paste(im, ((w - im.width) // 2, 36), im)
        RV.R.label(bg, label[:44], (4, 4), size=11)
        return bg
    tiles = []
    for k, v in fx["clips"].items():
        tiles.append(cell(vd / f"frames/{k}__000__full.png", f"{k}"))
        tiles.append(cell(vd / f"frames/{k}__000__diag.png", f"diag: {v['status']} ({'ok' if v['detected_as_expected'] else 'MISSED'})"))
    rows = [RV.R.row(tiles[i:i + 6]) for i in range(0, len(tiles), 6)]
    RV.R.stack([RV.R.header(rows[0].width, "Visual validator v2 negative fixtures + controls (production render | diagnostic pass: white fill, green line art, "
                                          "blue expected reconstruction, magenta unexpected reconstruction)")] + rows).save(IMG / "visual_validator_negative_fixtures.png")
    vv = json.loads((vd / "visual_validation_v2.json").read_text())["clips"]
    worst_rec = sorted(vv.items(), key=lambda kv: -kv[1]["max"]["rec_unexpected_excess"])[:6]
    worst_bf = sorted(vv.items(), key=lambda kv: -kv[1]["max"]["boundary_fill_excess"])[:6]
    worst_gap = sorted(vv.items(), key=lambda kv: -kv[1]["max"]["largest_component_px"])[:6]

    def fr(kv, key):
        a, r = kv
        f = max(r["frames"], key=lambda f: f["diag_excess"][key] if key in f["diag_excess"] else max([j["largest_component_px"] for j in f["joints"].values()] or [0]))
        sd = vd / ("s0" if (vd / "s0/frames" / f"{f['frame_png']}.png").exists() else "s1") / "frames"
        return f, sd
    for name, lst, key in (("reconstruction_visibility_preview.png", worst_rec, "rec_unexpected_excess"), ("texture_exposure_preview.png", worst_bf, "boundary_fill_excess")):
        tiles = []
        for kv in lst:
            f, sd = fr(kv, key)
            tiles.append(cell(sd / f"{f['frame_png']}.png", f"{kv[0]} t={f['t']:.3f} {f['why']}"))
            tiles.append(cell(sd / f"{f['diag_png']}.png", f"{key.split('_excess')[0]} +{f['diag_excess'][key]} px ({f['exposure_status']})"))
        rows = [RV.R.row(tiles[i:i + 6]) for i in range(0, len(tiles), 6)]
        RV.R.stack([RV.R.header(rows[0].width, f"Module 08.1 candidate - worst {key} frames (visual validator v2, excess over the accepted rest render)")] + rows).save(IMG / name)
    tiles = []
    for kv in worst_gap:
        f, sd = fr(kv, "gap")
        tiles.append(cell(sd / f"{f['frame_png']}.png", f"{kv[0]} t={f['t']:.3f} {f['status']}"))
        js = sorted(f["joints"].items(), key=lambda j: -j[1]["largest_component_px"])[:2]
        g = js[0][1].get("group_png") if js else None
        tiles.append(cell(sd / f"{g or f['frame_png']}.png", ", ".join(f"{j} {v['largest_component_px']}px" for j, v in js)))
    rows = [RV.R.row(tiles[i:i + 6]) for i in range(0, len(tiles), 6)]
    RV.R.stack([RV.R.header(rows[0].width, "Module 08.1 candidate - worst visual-gap frames (Module 08 gap metric, part-group renders)")] + rows).save(IMG / "worst_deformation_cases.png")


def render_sheets():
    RV.contact_sheet(pair(GOLDEN), "golden_six_contact_sheet", "Golden six: Module 08 (v1) vs Module 08.1 (v2) rows, same camera / scale")
    RV.contact_sheet(["v2:" + a for a in MAIN] + ["v2:gk_recover"], "all_30_animation_contact_sheet", "Module 08.1 candidate: 30 main clips + gk_recover (supporting)")
    for name, ids in (("locomotion_comparison", ["walk", "run", "sprint", "run_start", "run_stop"]), ("shooting_comparison", ["normal_shot", "power_shot", "volley"]),
                      ("passing_comparison", ["short_pass", "long_pass", "through_pass"]), ("dribble_comparison", ["dribble_walk", "dribble_run", "turn_with_ball"]),
                      ("defending_comparison", ["standing_tackle", "sliding_tackle", "block", "interception"]), ("aerial_comparison", ["jump", "header", "landing"])):
        RV.contact_sheet(pair(ids), name, f"{name.replace('_', ' ')}: Module 08 (v1) vs 08.1 (v2)")
    RV.contact_sheet(["v1:gk_dive", "v2:gk_dive", "v2:gk_recover", "v2:gk_ready"], "goalkeeper_recovery_comparison",
                     "Goalkeeper: Module 08 dive (ends lying, no recovery) vs 08.1 dive -> gk_recover (supporting) -> gk_ready")


def gifs():
    rep = []
    for a in GOLDEN:
        rep.append(RV.group_gif(f"{a}_refinement", ["v1:" + a, "v2:" + a], f"{a}: Module 08 vs 08.1 (same camera, scale, real time)"))
    d_s = A.load(ROOT / ENT["v2:sprint"]["source_clip"])["duration_seconds"]
    rep.append(RV.group_gif("loop_seam_before_after", pair(["sprint", "dribble_run"]), "5 consecutive cycles: Module 08 vs 08.1 sprint / dribble_run (every seam visible)",
                            seconds=round(5 * 0.74 + 0.02, 3)))
    rep.append(RV.group_gif("locomotion_loops_5_cycles", ["v2:walk", "v2:run", "v2:sprint", "v2:dribble_run"], "08.1 walk / run / sprint / dribble run, 5 cycles of the longest",
                            seconds=5.0))
    rep.append(RV.group_gif("contact_acquisition_before_after", pair(["run"]), "run: foot strike + toe-off, Module 08 vs 08.1", seconds=round(3 * 0.7, 3)))
    rep.append(RV.group_gif("contact_release_before_after", pair(["sliding_tackle", "gk_dive"]), "release (body-low / take-off): Module 08 vs 08.1"))
    rep.append(RV.group_gif("foot_lock_before_after", pair(["walk"]), "walk planted foot: Module 08 vs 08.1", seconds=3.0))
    rep.append(RV.group_gif("dribble_refinement", pair(["dribble_walk", "dribble_run"]), "dribble: Module 08 vs 08.1"))
    rep.append(RV.group_gif("passing_comparison", ["v2:short_pass", "v2:long_pass", "v2:through_pass"], "08.1 passing"))
    rep.append(RV.group_gif("normal_shot_vs_power_shot", ["v2:normal_shot", "v2:power_shot"], "08.1 normal vs power shot"))
    rep.append(RV.group_gif("tackle_refinement", pair(["standing_tackle", "sliding_tackle"]), "tackles: Module 08 vs 08.1"))
    rep.append(RV.group_gif("aerial_refinement", pair(["jump", "landing"]), "aerial: Module 08 vs 08.1"))
    rep.append(RV.group_gif("goalkeeper_recovery", ["v2:gk_dive", "v2:gk_recover", "v2:gk_ready"], "08.1 gk_dive | gk_recover (supporting) | gk_ready (each looping)"))
    rep.append(RV.group_gif("football_library_showcase", ["v2:" + a for a in ("run", "dribble_run", "normal_shot", "sliding_tackle", "header", "gk_dive")], "08.1 library showcase"))
    return rep


def clip_gifs():
    rep = []
    for a in MAIN + ["gk_recover"]:
        v, n = RV.clip_gif_views("v2:" + a, prefix="c")
        meta = R.run([v], TMP / f"c_{a}", TMP / f"c_{a}.log")
        frames = RV.annotate_clip_frames("v2:" + a, meta, TMP / f"c_{a}", v["name"], n, 50)
        p = RV.save_gif(frames, GIF / "clips" / f"{a}.gif", 20)
        src = [Image.open(TMP / f"c_{a}" / v["name"] / f"{k:03d}.png").convert("RGB") for k in range(n)]
        cl = A.load(ROOT / ENT["v2:" + a]["source_clip"])
        rep.append(RV.gif_check(p, src, f"v2 {a}", "" if n >= 48 else f"short clip: {cl['duration_seconds']} s at 50 fps = {n} frames"))
    return rep


def rest_regression():
    defn = json.loads((ROOT / "assets/characters/base/metadata/character_definition_v4.json").read_text())
    ox, oy = defn["character_origin"]["source"]
    views = [{"name": "rest_static", "w": 1254, "h": 1254, "bg": None, "chars": [{"x": ox, "y": oy, "scale": 1.0, "pose": {}, "pos": {}}]},
             {"name": "rest_idle_t0", "w": 1254, "h": 1254, "bg": None, "chars": [{"x": ox, "y": oy, "scale": 1.0, "actions": [{"frame": 0, "play": "res://assets/animations/probes/rest_probe.json"}]}]}]
    R.run(views, TMP / "rest", TMP / "rest.log")
    ref = np.asarray(Image.open(ROOT / "tests/deformation_refine/results/rest_render/rest__v13__tex.png").convert("RGBA")).astype(int)
    rr, tiles = {}, []
    for nme in ("rest_static", "rest_idle_t0"):
        im = np.asarray(Image.open(TMP / "rest" / f"{nme}.png").convert("RGBA")).astype(int)
        dm = np.abs(im - ref).max(axis=2)
        rr[nme] = {"changed_px_vs_06_2": int((dm > 0).sum()), "max_channel_diff": int(dm.max())}
        vis = np.where((dm > 0)[..., None], np.array([255, 0, 255]), ref[..., :3] // 3).astype(np.uint8)
        t_ = Image.fromarray(vis).crop((330, 20, 1000, 1240)).resize((335, 610))
        R.label(t_, f"{nme}: {rr[nme]['changed_px_vs_06_2']} px differ", (4, 4), size=11, color=R.OK if rr[nme]["changed_px_vs_06_2"] == 0 else R.BAD)
        tiles.append(t_)
    st = "PASS" if all(v["changed_px_vs_06_2"] == 0 for v in rr.values()) else "FAIL"
    out = {"reference": "tests/deformation_refine/results/rest_render/rest__v13__tex.png", "comparisons": rr, "status": st}
    (ROOT / "tests/animation/results/m081").mkdir(parents=True, exist_ok=True)
    (ROOT / "tests/animation/results/m081/rest_pose_regression.json").write_text(json.dumps(out, indent=1) + "\n")
    (OUT / "rest_pose_regression.json").write_text(json.dumps(out, indent=1) + "\n")
    R.stack([R.header(700, f"Rest pose regression vs accepted 06.2 rest render ({st})", "magenta = any channel differs"), R.row(tiles)]).save(IMG / "rest_pose_regression.png")


def scale_and_crowd():
    """gameplay-scale comparison (64..256 px character height) and 22-instance preview of the candidate"""
    H = 1170.0
    ids = ["v2:run", "v2:sprint", "v2:normal_shot", "v2:sliding_tackle", "v2:header", "v2:gk_dive"]
    views = []
    for hpx in (64, 96, 128, 192, 256):
        sc = hpx / H
        for a in ids:
            c = A.load(ROOT / ENT[a]["source_clip"])
            t = c["duration_seconds"] * 0.5
            views.append({"name": f"s{hpx}_{a.split(':')[1]}", "w": int(hpx * 1.4) + 20, "h": int(hpx * 1.25) + 20, "bg": R.DARK,
                          "chars": [{"x": int(hpx * 0.7) + 10, "y": int(hpx * 1.1) + 10, "scale": sc, "clip": R.res(ENT[a]["source_clip"]), "t0": t}]})
    R.run(views, TMP / "scale", TMP / "scale.log")
    rows = []
    for hpx in (64, 96, 128, 192, 256):
        cells = [Image.open(TMP / "scale" / f"s{hpx}_{a.split(':')[1]}.png").convert("RGB") for a in ids]
        r = RV.R.row(cells)
        RV.R.label(r, f"{hpx} px", (2, 2), size=10)
        rows.append(r)
    w = max(r.width for r in rows)
    RV.R.stack([RV.R.header(w, "Gameplay scale (character height 64 / 96 / 128 / 192 / 256 px), 08.1: run, sprint, normal shot, sliding tackle, header, gk dive (mid-clip)")] + rows).save(IMG / "gameplay_scale_comparison.png")
    chars = []
    for i in range(22):
        a = MAIN[i % len(MAIN)]
        c = A.load(ROOT / ENT["v2:" + a]["source_clip"])
        chars.append({"x": 70 + 120 * (i % 11), "y": 230 + 230 * (i // 11), "scale": 0.17, "clip": R.res(ENT["v2:" + a]["source_clip"]), "t0": c["duration_seconds"] * ((i * 0.37) % 1.0),
                      "mirror": i >= 11})
    R.run([{"name": "crowd", "w": 1360, "h": 500, "bg": R.PITCH if hasattr(R, "PITCH") else [0.2, 0.42, 0.22], "chars": chars}], TMP / "crowd", TMP / "crowd.log")
    im = Image.open(TMP / "crowd" / "crowd.png").convert("RGB")
    RV.R.stack([RV.R.header(im.width, "22 independent characters (08.1 library, each its own clip / time; team B mirrored), CharacterDepthSorter unchanged"), im]).save(IMG / "multi_instance_preview.png")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="rest,scale,data,validator,sheets,gifs,clips")
    a = ap.parse_args()
    IMG.mkdir(parents=True, exist_ok=True)
    (GIF / "clips").mkdir(parents=True, exist_ok=True)
    TMP.mkdir(parents=True, exist_ok=True)
    todo = a.only.split(",")
    rep = {}
    if "rest" in todo:
        rest_regression()
    if "scale" in todo:
        scale_and_crowd()
    if "data" in todo:
        data_images({})
    if "validator" in todo:
        validator_images()
    if "sheets" in todo:
        render_sheets()
    gl = OUT / "gif_validation.json"
    old = json.loads(gl.read_text()) if gl.exists() else {"group": [], "clips": []}
    if "gifs" in todo:
        old["group"] = gifs()
    if "clips" in todo:
        old["clips"] = clip_gifs()
    gl.write_text(json.dumps(old, indent=1) + "\n")
    print("review assets done", {k: len(v) for k, v in old.items()})


if __name__ == "__main__":
    main()
