#!/usr/bin/env python3
"""Module 06.1 - the 18 review images. Every character pixel comes from a Godot render (refine_render.gd); this script only
lays tiles out and writes annotations (joint angle, variant, Module 06 baseline metric, 06.1 metric) in header bands.
  python3 images_06_1.py --final v12_w2 --out review/module06_1/images"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "tools/character_factory/auto_weights"))
from compare_variants import RES, render  # noqa: E402
from jobs_06_1 import MD, body_jobs, write  # noqa: E402
from kinematics import Skeleton, skin  # noqa: E402

BG = (52, 120, 62)
VAR_LABEL = {"m06": "Module 06 (mesh v1.1 + skin v1)", "v12_w1": "mesh v1.2 + skin v1 method", "v12_w2": "Module 06.1 (mesh v1.2 + skin v2)"}


def font(sz=12):
    for p in ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/dejavu/DejaVuSans.ttf"):
        if Path(p).exists():
            return ImageFont.truetype(p, sz)
    return ImageFont.load_default()


F12, F11, F15 = font(12), font(11), font(15)


def on_bg(p: Path, bg=BG) -> Image.Image:
    im = Image.open(p).convert("RGBA")
    b = Image.new("RGBA", im.size, bg + (255,))
    b.alpha_composite(im)
    return b.convert("RGB")


def tile(img: Image.Image, lines: list, w=None, colors=None) -> Image.Image:
    w = w or img.width
    hh = 15 * len(lines) + 4
    t = Image.new("RGB", (w, img.height + hh), (24, 24, 24))
    t.paste(img, (0, hh))
    d = ImageDraw.Draw(t)
    for i, ln in enumerate(lines):
        d.text((3, 2 + 15 * i), ln, fill=(colors[i] if colors else (235, 235, 235)), font=F11)
    return t


def grid(tiles: list, cols: int, title: str, subtitle: str = "") -> Image.Image:
    if not tiles:
        tiles = [Image.new("RGB", (200, 60), (24, 24, 24))]
    tw, th = max(t.width for t in tiles), max(t.height for t in tiles)
    rows = (len(tiles) + cols - 1) // cols
    W, H = cols * (tw + 4) + 4, rows * (th + 4) + 44
    c = Image.new("RGB", (W, H), (12, 12, 12))
    d = ImageDraw.Draw(c)
    d.text((6, 4), title, fill=(255, 255, 255), font=F15)
    d.text((6, 24), subtitle, fill=(190, 190, 190), font=F11)
    for i, t in enumerate(tiles):
        c.paste(t, (4 + (i % cols) * (tw + 4), 44 + (i // cols) * (th + 4)))
    return c


def joint_sheet(audit: dict, rdir: Path, joint: str, variants: list, title: str, angles=None) -> Image.Image:
    rows = sorted({m["angle"] for m in audit.values() if m["joint"] == joint and m["group"] == "sweep"})
    if angles:
        rows = [a for a in rows if a in angles]
    tiles = []
    for a in rows:
        base = audit.get(f"sw__{joint}@{a:+d}__m06", {})
        for v in variants:
            m = audit.get(f"sw__{joint}@{a:+d}__{v}")
            if not m:
                continue
            img = on_bg(rdir / f"sw__{joint}@{a:+d}__{v}__tex.png")
            tiles.append(tile(img, [f"{joint} {a:+d} deg [{m['class']}]", VAR_LABEL.get(v, v)[:42],
                                    f"M06 metric: excess {base.get('m06_excess_px', 0)} / largest {base.get('m06_largest_excess_px', 0)} px",
                                    f"this: excess {m.get('m06_excess_px', 0)} / largest {m.get('m06_largest_excess_px', 0)} / visible {m.get('visible_deformation_gap_px', 0)} px, inv {m['cpu']['inverted']}"],
                              colors=[(255, 255, 255), (200, 220, 255), (255, 180, 160), (170, 255, 170) if v != "m06" else (255, 180, 160)]))
    return grid(tiles, len(variants), title, "rows = joint angle (anatomical deg), columns = variant; excess = Module 06 seam metric minus same variant at rest; visible = full-character transparent gap")


def combo_sheet(audit: dict, rdir: Path, joints: list, variants: list, title: str) -> Image.Image:
    tiles = []
    for k, m in sorted(audit.items()):
        if m["group"] != "combo" or m["joint"] not in joints or m["variant"] != variants[0]:
            continue
        base = m
        for v in variants:
            mk = k.rsplit("__", 1)[0] + "__" + v
            mm = audit.get(mk)
            if not mm:
                continue
            tiles.append(tile(on_bg(rdir / f"{mk}__tex.png"), [f"{m['combo']} @ {m['joint']} [{mm['class']}]", VAR_LABEL.get(v, v)[:42],
                                                                f"M06 excess {base.get('m06_excess_px', 0)} px | this {mm.get('m06_excess_px', 0)} px, visible {mm.get('visible_deformation_gap_px', 0)}"]))
    return grid(tiles, len(variants) * 2, title, "multi-joint combinations (anatomical deg in jobs_06_1.COMBOS)")


def wire(img: Image.Image, V: np.ndarray, T: np.ndarray, off, scale, col, nb=None, ring_col=None) -> Image.Image:
    d = ImageDraw.Draw(img, "RGBA")
    P = V * scale + off
    for t in T:
        d.polygon([tuple(P[i]) for i in t], outline=col)
    if nb and ring_col:
        d.line([tuple(P[i]) for i in list(range(nb)) + [0]], fill=ring_col, width=1)
    return img


def mesh_compare(out: Path) -> None:
    tiles = []
    for part in ("arm_far", "arm_near", "leg_far", "leg_near", "neck"):
        row = []
        for mf, lab in (("mesh_definition_v1_1.json", "mesh v1.1 (Module 05.1/06, pad 4 px)"), ("mesh_definition_v1_2.json", "mesh v1.2 (06.1, crease pad 3 px)")):
            m = json.loads((MD / mf).read_text())["meshes"][part]
            tex = Image.open(ROOT / m["texture_path"].replace("res://", "")).convert("RGBA")
            s = 2 if max(tex.size) < 260 else 1
            b = Image.new("RGBA", tex.size, BG + (255,))
            b.alpha_composite(tex)
            b = b.resize((tex.width * s, tex.height * s), Image.NEAREST)
            V = np.array(m["vertices_texture_local"], float)
            T = np.array(m["triangle_indices"]).reshape(-1, 3)
            wire(b, V, T, (0, 0), s, (0, 0, 255, 110), m["boundary_vertex_count"], (255, 0, 255, 255))
            if mf.endswith("v1_2.json"):
                z = json.loads((MD / mf).read_text()).get("adaptive_padding", {}).get("zones", {}).get(part, [])
                dd = ImageDraw.Draw(b)
                for zz in z:
                    if zz.get("inner"):
                        c = np.array(zz["centre"]) * s
                        dd.line([tuple(c), tuple(c + np.array(zz["inner"]) * 30 * s)], fill=(255, 255, 0), width=2)
            row.append(tile(b.convert("RGB"), [f"{part}: {lab}", f"V {m['vertex_count']}  T {m['triangle_count']}  boundary {m['boundary_vertex_count']}"]))
        tiles += row
    grid(tiles, 2, "mesh_v1_1_vs_v1_2", "magenta = boundary ring, blue = triangles, yellow = inner-crease normal of the adaptive padding zone (pad 3 px there, 4 px elsewhere)").save(out / "mesh_v1_1_vs_v1_2.png")


def padding_compare(out: Path) -> None:
    sel = json.loads((RES / "padding_selection.json").read_text())
    tiles = []
    for part, jn in (("arm_far", "elbow_far"), ("leg_far", "knee_far")):
        for p in (1, 2, 3):
            mf = MD / f"mesh_definition_v1_2_p{p}.json"
            m = json.loads(mf.read_text())["meshes"][part]
            tex = Image.open(ROOT / m["texture_path"].replace("res://", "")).convert("RGBA")
            z = [zz for zz in json.loads(mf.read_text())["adaptive_padding"]["zones"][part] if zz["joint"] == jn][0]
            c = np.array(z["centre"])
            r = 70
            x0, y0 = int(max(0, c[0] - r)), int(max(0, c[1] - r))
            b = Image.new("RGBA", tex.size, BG + (255,))
            b.alpha_composite(tex)
            b = b.crop((x0, y0, x0 + 2 * r, y0 + 2 * r)).resize((4 * r, 4 * r), Image.NEAREST)
            V = np.array(m["vertices_texture_local"], float) - [x0, y0]
            T = np.array(m["triangle_indices"]).reshape(-1, 3)
            wire(b, V, T, (0, 0), 2, (0, 0, 255, 90), m["boundary_vertex_count"], (255, 0, 255, 255))
            cand = [cc for cc in sel["candidates"] if cc["pad"] == p][0]
            tiles.append(tile(b.convert("RGB"), [f"{jn} inner crease pad {p} px  V {cand['vertices']}", f"python tests {cand['python_tests']}  {cand['status'][:44]}",
                                                 f"Godot focus score {cand.get('score_focus_visible_deformation_gap_px', '-')} px (M06 {sel['module06_baseline']['score_focus_visible_deformation_gap_px']})"]))
    grid(tiles, 3, "crease_padding_comparison", f"candidates 1/2/3 px chosen by real Godot renders -> chosen {sel['chosen_inner_pad_px']} px (rule: {sel['rule']})").save(out / "crease_padding_comparison.png")


def weight_maps(out: Path, final_w: str) -> None:
    sk = Skeleton(MD / "skeleton_definition.json")
    md = json.loads((MD / "mesh_definition_v1_2.json").read_text())
    w = json.loads((MD / final_w).read_text())
    rng = np.random.default_rng(7)
    cols = {b: tuple(int(x) for x in rng.integers(60, 255, 3)) for b in sk.bones}
    tiles = []
    full = Image.new("RGB", (900, 1300), (30, 30, 30))
    fd = ImageDraw.Draw(full, "RGBA")
    for pid, m in md["meshes"].items():
        dw = w["meshes"][pid]["dense_weights"]
        bones = list(dw)
        W = np.stack([np.array(dw[b]) for b in bones], 1)
        V = np.array(m["vertices_texture_local"], float)
        T = np.array(m["triangle_indices"]).reshape(-1, 3)
        tex = Image.open(ROOT / m["texture_path"].replace("res://", "")).convert("RGBA")
        img = Image.new("RGB", tex.size, (30, 30, 30))
        d = ImageDraw.Draw(img, "RGBA")
        for t in T:
            c = np.zeros(3)
            for i in t:
                c += sum(W[i, k] * np.array(cols[bones[k]]) for k in range(len(bones))) / 3
            d.polygon([tuple(V[i]) for i in t], fill=tuple(int(x) for x in c) + (255,))
        a = np.asarray(tex)[..., 3]
        img = Image.composite(img, Image.new("RGB", tex.size, (60, 60, 60)), Image.fromarray(((a > 0) * 255).astype(np.uint8)).convert("L").point(lambda x: 255))
        leg = ", ".join(b for b in bones if W[:, bones.index(b)].max() > 0)
        tiles.append(tile(img, [f"{pid}: {leg}"[:70]]))
        # full character overlay (character space)
        off = np.array(m["polygon_position_character"]) + [450, 1240]
        P = V * 1.0 + off
        for t in T:
            c = np.zeros(3)
            for i in t:
                c += sum(W[i, k] * np.array(cols[bones[k]]) for k in range(len(bones))) / 3
            fd.polygon([tuple(P[i] * 1.0) for i in t], fill=tuple(int(x) for x in c) + (150,), outline=(0, 0, 0, 60))
    grid(tiles, 4, "weight_heatmap_v2", "skin_weights_definition_v2 - colour = weight-blended bone colour per triangle (quantised Godot weights)").save(out / "weight_heatmap_v2.png")
    lg = Image.new("RGB", (900, 1300 + 18 * 12), (24, 24, 24))
    lg.paste(full, (0, 0))
    d = ImageDraw.Draw(lg)
    for i, b in enumerate(sk.bones):
        d.rectangle([10 + (i % 4) * 220, 1306 + (i // 4) * 18, 22 + (i % 4) * 220, 1318 + (i // 4) * 18], fill=cols[b])
        d.text((28 + (i % 4) * 220, 1304 + (i // 4) * 18), b, fill=(230, 230, 230), font=F11)
    tile(lg, ["full_character_weight_overlay - skin weights v2 on mesh v1.2, all 7 meshes in character space (rest)"]).save(out / "full_character_weight_overlay.png")


def rest_diff(out: Path) -> None:
    rc = json.loads((RES / "rest_check.json").read_text())
    ref = on_bg(ROOT / rc["reference"], (40, 40, 40)).resize((418, 418))
    cur = on_bg(RES / "rest_render/rest__v12_w2__tex.png", (40, 40, 40)).resize((418, 418))
    dif = Image.open(RES / "rest_diff_v12_w2.png").convert("RGB").resize((418, 418), Image.NEAREST)
    v = rc["variants"]["v12_w2"]
    tiles = [tile(ref, ["Module 06 accepted rest (W22)", f"bbox {rc['reference_stats']['bbox']}"]),
             tile(cur, ["Module 06.1 rest (mesh v1.2 + skin v2)", f"bbox {v['bbox']}"]),
             tile(dif, [f"difference: {v['changed_px']} px changed (magenta)", f"ground row {v['ground_row']} centre {v['ground_centre_x']} -> {v['status']}"])]
    grid(tiles, 3, "rest_pose_difference", "1254x1254 Godot renders; 0 changed pixels, identical bbox and ground anchor required (A02)").save(out / "rest_pose_difference.png")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--final", default="v12_w2")
    ap.add_argument("--out", type=Path, default=ROOT / "review/module06_1/images")
    a = ap.parse_args()
    out = a.out
    out.mkdir(parents=True, exist_ok=True)
    fin = a.final
    variants = ["m06", "v12_w1", fin]
    audit = json.loads((RES / "main_audit/audit.json").read_text())["jobs"]
    rdir = RES / "main_render"
    for jn in ("elbow_near", "elbow_far", "knee_near", "knee_far"):
        joint_sheet(audit, rdir, jn, variants, f"{jn}_comparison", [0, 30, 45, 60, 75, 90, 100, 120]).save(out / f"{jn}_comparison.png")
    for jn, name in (("neck", "neck_deformation_comparison"), ("shoulder_far", "shoulder_deformation_comparison"), ("hip_near", "hip_regression_comparison")):
        joint_sheet(audit, rdir, jn, ["m06", fin], name).save(out / f"{name}.png")
    torso = [joint_sheet(audit, rdir, jn, ["m06", fin], jn) for jn in ("spine", "waist", "chest")]
    W = sum(t.width for t in torso) + 8
    H = max(t.height for t in torso)
    c = Image.new("RGB", (W, H + 30), (12, 12, 12))
    ImageDraw.Draw(c).text((6, 6), "torso_deformation_comparison (spine / waist / chest sweeps, Module 06 vs 06.1)", fill=(255, 255, 255), font=F15)
    x = 0
    for t in torso:
        c.paste(t, (x, 30))
        x += t.width + 4
    c.save(out / "torso_deformation_comparison.png")
    mesh_compare(out)
    padding_compare(out)
    weight_maps(out, "skin_weights_definition_v2.json")
    rest_diff(out)
    # Godot body renders: production contact sheet + gameplay scale
    sk = Skeleton(MD / "skeleton_definition.json")
    ps = json.loads((RES / "pose_sets_v2.json").read_text())["production"]
    jobs = body_jobs(sk, ["m06", fin], {k: v["raw"] for k, v in ps.items()}, "prod", scale=0.33, size=(300, 430))
    run_pose = sk.anat({"thigh_near": 25, "shin_near": 60, "thigh_far": -20, "shin_far": 85, "upper_arm_near": -25, "upper_arm_far": 25,
                        "forearm_near": 75, "forearm_far": 75, "spine": 6, "neck": -5})
    bgs = {"grass": (58, 140, 64), "dark": (30, 32, 36), "light": (225, 228, 222), "stadium_blue": (40, 70, 130)}
    for h in (64, 96, 128, 192, 256):
        sc = h / 1180.0
        for bn, bc in bgs.items():
            for v in ("m06", fin):
                jobs.append({"name": f"gs__{h}__{bn}__{v}", "group": "gameplay", "variant": v, "raw": {b: float(r) for b, r in run_pose.items()}, "parts": None,
                             "size": [int(h * 0.75) + 12, h + 12], "scale": sc, "center_char": [0.0, -590.0], "passes": ["tex"], "bg": [c / 255 for c in bc]})
    jp = ROOT / "tests/deformation_refine/jobs/image_jobs.json"
    write(jp, ["m06", fin], jobs)
    brd = RES / "image_render"
    render(jp, brd, RES / "godot_image_render.log")
    mm = json.loads((RES / "holdout_validation.json").read_text()) if (RES / "holdout_validation.json").exists() else {}
    tiles = []
    for k in ps:
        for v in ("m06", fin):
            tiles.append(tile(on_bg(brd / f"prod__{k}__{v}__tex.png"), [k[:30], VAR_LABEL[v][:34]]))
    pm = mm.get("image_metrics", {}).get("production", {})
    sub = f"26 production poses, Godot renders at 1/3 scale; joint visible-gap sum M06 {pm.get('m06', {}).get('visible_deformation_gap_sum_px', '-')} px -> 06.1 {pm.get(fin, {}).get('visible_deformation_gap_sum_px', '-')} px"
    grid(tiles, 8, "production_pose_contact_sheet", sub).save(out / "production_pose_contact_sheet.png")
    rows = []
    for h in (64, 96, 128, 192, 256):
        tiles = []
        for bn in bgs:
            for v in ("m06", fin):
                im = Image.open(brd / f"gs__{h}__{bn}__{v}__tex.png").convert("RGB")
                tiles.append(tile(im, [f"{h}px {bn[:8]}", "M06" if v == "m06" else "06.1"], w=max(im.width, 84)))
        rows.append(grid(tiles, 8, f"{h} px", ""))
    W = max(r.width for r in rows)
    sheet = Image.new("RGB", (W, sum(r.height for r in rows) + 40), (12, 12, 12))
    d = ImageDraw.Draw(sheet)
    d.text((6, 4), "gameplay_scale_comparison", fill=(255, 255, 255), font=F15)
    d.text((6, 24), "run pose (elbows 75, knee_far 85, neck -5) rendered by Godot at 64/96/128/192/256 px character height on 4 backgrounds (no resampling); left = Module 06, right = 06.1", fill=(190, 190, 190), font=F11)
    y = 40
    for r in rows:
        sheet.paste(r, (0, y))
        y += r.height
    sheet.save(out / "gameplay_scale_comparison.png")
    # holdout worst cases
    if mm:
        hd = RES / "holdout_render"
        tiles = []
        for tag in ("holdout_v2", "near_limit", "stress_group"):
            for w in mm["worst8"][tag]["visible_deformation_gap_px"]:
                k = w["job"]
                for v in ("m06", fin):
                    kk = k.rsplit("__", 1)[0] + "__" + v
                    if (hd / f"{kk}__tex.png").exists():
                        tiles.append(tile(on_bg(hd / f"{kk}__tex.png").resize((180, 180)), [f"{tag}:{w['pose']}"[:30], f"{w['joint']} {('M06' if v == 'm06' else '06.1')}",
                                                                                           f"vis gap M06 {w['m06']} / 06.1 {w['final']} px"]))
        grid(tiles, 8, "holdout_worst_cases", "8 worst poses per group (metric: visible deformation gap of the 06.1 variant), Module 06 vs 06.1 side by side").save(out / "holdout_worst_cases.png")
    # multi instance preview (crowd frame from the motion renders)
    md = RES / "motion_render"
    if (md / f"crowd_run__{fin}__f006__tex.png").exists():
        t1 = tile(on_bg(md / "crowd_run__m06__f006__tex.png", (46, 132, 56)), ["Module 06 - 22 instances, run frame 7, CharacterDepthSorter"])
        t2 = tile(on_bg(md / f"crowd_run__{fin}__f006__tex.png", (46, 132, 56)), ["Module 06.1 - 22 instances, run frame 7, CharacterDepthSorter"])
        grid([t1, t2], 1, "multi_instance_preview", "each instance plays the run motion with its own phase (Godot, one SubViewport)").save(out / "multi_instance_preview.png")
    # texture integrity
    ti = json.loads((RES / "texture_integrity.json").read_text()) if (RES / "texture_integrity.json").exists() else {}
    tiles = []
    for h in (128, 256):
        for v in ("m06", fin):
            im = Image.open(brd / f"gs__{h}__light__{v}__tex.png").convert("RGB")
            tiles.append(tile(im.resize((im.width * 2, im.height * 2), Image.NEAREST), [f"{h}px light bg x2 (nearest)", "M06" if v == "m06" else "06.1",
                                                                                         f"textures unchanged: {ti.get('all_unchanged', '?')}"]))
    grid(tiles, 4, "texture_integrity_comparison", "TD-06 far-arm outline and TD-08 alpha untouched: same texture files (sha256) for Module 06 and 06.1; differences can only come from deformation").save(out / "texture_integrity_comparison.png")
    names = sorted(p.name for p in out.glob("*.png"))
    print(len(names), names)
    return 0


if __name__ == "__main__":
    sys.exit(main())
