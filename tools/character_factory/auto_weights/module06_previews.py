#!/usr/bin/env python3
"""Module 06 review images + GIFs. Character pictures are Godot renders (tests/auto_weights/results/render);
Python only crops, labels, lays out, and draws the weight heat maps from the real skin_weights_definition_v1.json
data (debug overlays). Outputs -> tests/auto_weights/results/review_images/ and GIFs + module06_motion.zip."""
from __future__ import annotations

import colorsys
import hashlib
import json
import sys
import zipfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
ROOT = HERE.parents[2]
MD = ROOT / "assets/characters/base/metadata"
RES = ROOT / "tests/auto_weights/results"
REN = RES / "render"
OUT = RES / "review_images"

BONE_COLORS = {
    "pelvis": (230, 190, 40), "spine": (240, 120, 30), "chest": (220, 60, 60), "neck": (200, 60, 160), "head": (150, 70, 200),
    "shoulder_near": (60, 110, 230), "upper_arm_near": (40, 170, 230), "forearm_near": (40, 200, 160), "hand_near": (120, 220, 80),
    "shoulder_far": (40, 70, 150), "upper_arm_far": (30, 110, 150), "forearm_far": (30, 130, 105), "hand_far": (80, 145, 55),
    "thigh_near": (235, 80, 140), "shin_near": (160, 90, 230), "foot_near": (90, 60, 160),
    "thigh_far": (150, 50, 90), "shin_far": (100, 60, 150), "foot_far": (60, 40, 105)}
VARIANT_LABEL = {"single": "05 single-bone", "temporary": "05.1 temporary", "initial": "06 initial", "optimized": "06 optimized"}


def rgba(p):
    return np.asarray(Image.open(p).convert("RGBA")).astype(np.float64)


def over(im, bg=(205, 205, 205)):
    a = im[..., 3:4] / 255
    return im[..., :3] * a + np.array(bg, float) * (1 - a)


def label(img, text, y=3, x=3, fill=(0, 0, 0), bgc=(255, 255, 255)):
    d = ImageDraw.Draw(img)
    for i, line in enumerate(text.split("\n")):
        w = 6 * len(line) + 6
        d.rectangle((x - 1, y + i * 13 - 1, x + w, y + i * 13 + 11), fill=bgc)
        d.text((x + 2, y + i * 13), line, fill=fill)
    return img


def grid(tiles, cols, gap=6, bg=(255, 255, 255)):
    w, h = tiles[0].size
    rows = (len(tiles) + cols - 1) // cols
    o = Image.new("RGB", (cols * w + (cols - 1) * gap, rows * h + (rows - 1) * gap), bg)
    for i, t in enumerate(tiles):
        o.paste(t, ((i % cols) * (w + gap), (i // cols) * (h + gap)))
    return o


def titled(img, title, sub=""):
    o = Image.new("RGB", (img.width, img.height + (44 if sub else 28)), (255, 255, 255))
    d = ImageDraw.Draw(o)
    d.text((8, 8), title, fill=(0, 0, 0))
    if sub:
        d.text((8, 24), sub, fill=(70, 70, 70))
    o.paste(img, (0, o.height - img.height))
    return o


def vstack(ims, gap=10):
    W = max(i.width for i in ims)
    o = Image.new("RGB", (W, sum(i.height for i in ims) + gap * (len(ims) - 1)), (255, 255, 255))
    y = 0
    for i in ims:
        o.paste(i, (0, y))
        y += i.height + gap
    return o


def crop_joint(name, view, jc, half, scale_out):
    im = rgba(REN / f"{name}.png")
    c = np.array(view["origin_at"]) + view["scale"] * np.array(jc)
    x, y = int(c[0]), int(c[1])
    H, W = im.shape[:2]
    pad = np.zeros((H + 2 * half, W + 2 * half, 4))
    pad[half:half + H, half:half + W] = im
    sub = pad[y:y + 2 * half, x:x + 2 * half]
    t = Image.fromarray(over(sub).astype(np.uint8))
    return t.resize((int(2 * half * scale_out), int(2 * half * scale_out)), Image.LANCZOS)


def raster_weights(V, T, colors, size, offset, scale=1.0):
    """barycentric (Gouraud) raster of per-vertex colours; returns rgb, mask"""
    H, W = size
    img = np.zeros((H, W, 3))
    msk = np.zeros((H, W), bool)
    P = (V + offset) * scale
    for t in T:
        a, b, c = P[t]
        x0, x1 = int(max(min(a[0], b[0], c[0]) - 1, 0)), int(min(max(a[0], b[0], c[0]) + 1, W - 1))
        y0, y1 = int(max(min(a[1], b[1], c[1]) - 1, 0)), int(min(max(a[1], b[1], c[1]) + 1, H - 1))
        if x1 < x0 or y1 < y0:
            continue
        yy, xx = np.mgrid[y0:y1 + 1, x0:x1 + 1] + 0.5
        den = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
        if abs(den) < 1e-9:
            continue
        l1 = ((b[1] - c[1]) * (xx - c[0]) + (c[0] - b[0]) * (yy - c[1])) / den
        l2 = ((c[1] - a[1]) * (xx - c[0]) + (a[0] - c[0]) * (yy - c[1])) / den
        l3 = 1 - l1 - l2
        inside = (l1 >= -1e-6) & (l2 >= -1e-6) & (l3 >= -1e-6)
        col = l1[..., None] * colors[t[0]] + l2[..., None] * colors[t[1]] + l3[..., None] * colors[t[2]]
        sub = img[y0:y1 + 1, x0:x1 + 1]
        sub[inside] = col[inside]
        msk[y0:y1 + 1, x0:x1 + 1] |= inside
    return img, msk


def weight_colors(m):
    bones = list(m["dense_weights"])
    W = np.stack([np.array(m["dense_weights"][b]) for b in bones], 1)
    C = np.array([BONE_COLORS[b] for b in bones], float)
    return W @ C, W, bones


def legend(bones):
    o = Image.new("RGB", (220, 16 * len(bones) + 10), (255, 255, 255))
    d = ImageDraw.Draw(o)
    for i, b in enumerate(bones):
        d.rectangle((6, 6 + 16 * i, 20, 18 + 16 * i), fill=BONE_COLORS[b], outline=(0, 0, 0))
        d.text((26, 6 + 16 * i), b, fill=(0, 0, 0))
    return o


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    jobs = json.loads((ROOT / "tests/auto_weights/render_jobs.json").read_text())
    view = jobs["views"]["full"]
    by = {j["name"]: j for j in jobs["jobs"]}
    sw = json.loads((MD / "skin_weights_definition_v1.json").read_text())
    mdef = json.loads((MD / "mesh_definition_v1_1.json").read_text())
    pv = json.loads((MD / "weights_python_validation.json").read_text())
    rm = json.loads((RES / "render_metrics.json").read_text())
    lms = json.loads((MD / "anatomical_landmarks.json").read_text())["landmarks"]
    met = pv["metrics"]

    # ---------------- heat maps (data -> raster)
    tiles = []
    allb = []
    for pid in ("neck", "torso", "arm_near", "arm_far", "pelvis", "leg_near", "leg_far"):
        m, g = sw["meshes"][pid], mdef["meshes"][pid]
        V = np.array(g["vertices_character_local"])
        T = np.array(g["triangle_indices"]).reshape(-1, 3)
        cols, W, bones = weight_colors(m)
        allb += [b for b in bones if b not in allb]
        lo = V.min(0) - 12
        size = (int(V[:, 1].max() - lo[1] + 12), int(V[:, 0].max() - lo[0] + 12))
        img, msk = raster_weights(V, T, cols, size, -lo)
        rgb = np.where(msk[..., None], img, 235.0)
        t = Image.fromarray(rgb.astype(np.uint8))
        d = ImageDraw.Draw(t)
        dom = W.argmax(1)
        blended = W.max(1) < 0.98
        for e in T:
            for a_, b_ in ((e[0], e[1]), (e[1], e[2]), (e[2], e[0])):
                if dom[a_] != dom[b_]:
                    d.line([tuple(V[a_] - lo), tuple(V[b_] - lo)], fill=(255, 255, 255), width=1)
        for i in m["anchor_vertex_ids"]:
            x, y = V[i] - lo
            d.rectangle((x - 1, y - 1, x + 1, y + 1), fill=(0, 0, 0))
        for i in np.nonzero(blended)[0]:
            x, y = V[i] - lo
            d.ellipse((x - 1.5, y - 1.5, x + 1.5, y + 1.5), outline=(255, 255, 255))
        unused = [b for b in m["candidate_bone_ids"] if b not in bones]
        v = pv["validity"][pid]
        label(t, f"{pid}: {', '.join(bones)}\nanchors {len(m['anchor_vertex_ids'])}  blended {int(blended.sum())}  max infl {v['max_influences']}\n"
                 f"zero-influence candidates: {unused or '-'}\ncross-side bones: {v['cross_side_bones_used'] or 'none'}")
        tiles.append(t)
    H = max(t.height for t in tiles)
    row = Image.new("RGB", (sum(t.width for t in tiles) + 8 * len(tiles) + 230, H + 4), (255, 255, 255))
    x = 0
    for t in tiles:
        row.paste(t, (x, 0))
        x += t.width + 8
    row.paste(legend(allb), (x, 0))
    titled(row, "Module 06 - production weight heat map per mesh (colour = weighted mix of bone colours, from skin_weights_definition_v1.json)",
           "white lines = dominant-bone boundary, white rings = blended vertices (max weight < 0.98), black squares = hard anchors (100 %)").save(OUT / "weight_heatmap_sheet.png")

    # full character overlay: Godot rest render + heat map in mesh z order
    rest = rgba(REN / "rest_optimized_1254.png")
    origin = np.array(mdef["character_origin"]["source"] if isinstance(mdef["character_origin"], dict) else mdef["character_origin"], float)
    heat = np.zeros(rest.shape[:2] + (3,))
    hm = np.zeros(rest.shape[:2], bool)
    for pid in sorted(sw["meshes"], key=lambda p: mdef["meshes"][p]["z_index"]):
        g = mdef["meshes"][pid]
        V = np.array(g["vertices_character_local"])
        T = np.array(g["triangle_indices"]).reshape(-1, 3)
        cols, _, _ = weight_colors(sw["meshes"][pid])
        img, msk = raster_weights(V, T, cols, rest.shape[:2], origin)
        heat[msk] = img[msk]
        hm |= msk
    base = over(rest, (245, 245, 245))
    mix = np.where(hm[..., None], 0.35 * base + 0.65 * heat, base)
    ys, xs = np.nonzero(rest[..., 3] > 0)
    box = (xs.min() - 20, ys.min() - 20, xs.max() + 20, ys.max() + 20)
    o = Image.fromarray(mix.astype(np.uint8)).crop(box)
    full = Image.new("RGB", (o.width + 230, max(o.height, 16 * len(allb) + 10)), (255, 255, 255))
    full.paste(o, (0, 0))
    full.paste(legend(allb), (o.width + 4, 10))
    titled(full, "Module 06 - full character weight overlay (Godot rest render 65 % covered by the production weight colours; head/boots rigid)").save(OUT / "full_character_weight_overlay.png")

    # pelvis regions
    g = mdef["meshes"]["pelvis"]
    m = sw["meshes"]["pelvis"]
    V = np.array(g["vertices_character_local"])
    T = np.array(g["triangle_indices"]).reshape(-1, 3)
    lo = V.min(0) - 15
    size = (int(V[:, 1].max() - lo[1] + 15), int(V[:, 0].max() - lo[0] + 15))
    S = 2
    panels = []
    _, W, bones = weight_colors(m)
    for title, func in (("dominant bone + inseam + seam samples", None), ("thigh_near weight", "thigh_near"), ("thigh_far weight", "thigh_far"), ("pelvis + spine weight", "pelvis+spine")):
        if func is None:
            cols, _, _ = weight_colors(m)
        else:
            w = sum(W[:, bones.index(b)] for b in func.split("+") if b in bones)
            cols = np.stack([255 * w, 255 * w, 255 * (1 - w)], 1) * 0.85 + 20
        img, msk = raster_weights(V, T, cols, (size[0] * S, size[1] * S), -lo, S)
        t = Image.fromarray(np.where(msk[..., None], img, 240.0).astype(np.uint8))
        d = ImageDraw.Draw(t)
        for e in T:
            d.polygon([tuple((V[i] - lo) * S) for i in e], outline=(90, 90, 90))
        gate = m["inseam_gate"]
        sp = np.array(gate["seam_points_character"])
        d.line([tuple((p - lo) * S) for p in sp], fill=(0, 255, 0), width=3)
        if func is None:
            for s in m["seam_coordination"]:
                if s["vertex_ids"]:
                    for i in s["vertex_ids"]:
                        x, y = (V[i] - lo) * S
                        d.ellipse((x - 3, y - 3, x + 3, y + 3), outline=(0, 0, 0), width=2)
        for lid in ("hip_near", "hip_far", "crotch", "spine_base"):
            x, y = (np.array(lms[lid]["character"]) - lo) * S
            d.line((x - 8, y, x + 8, y), fill=(255, 0, 0), width=2)
            d.line((x, y - 8, x, y + 8), fill=(255, 0, 0), width=2)
        label(t, title)
        panels.append(t)
    leak = pv["leakage"]["module06_optimized"]
    ind = pv["pelvis_independence"]["module06_optimized"]
    txt = Image.new("RGB", (panels[0].width * 2 + 6, 120), (255, 255, 255))
    d = ImageDraw.Draw(txt)
    d.text((8, 6), f"leakage: near shorts max thigh_far weight {leak['pelvis_near_shorts_max_thigh_far_weight']}, far shorts max thigh_near weight {leak['pelvis_far_shorts_max_thigh_near_weight']}", fill=(0, 0, 0))
    for i, (k, v) in enumerate(ind.items()):
        d.text((8, 24 + 16 * i), f"{k}: other shorts leg max {v['other_shorts_leg_max_disp_px']} px, own leg mean {v['own_shorts_leg_mean_disp_px']} px, waist max {v['waist_max_disp_px']} px, other leg mesh {v['other_leg_mesh_max_disp_px']} px", fill=(0, 0, 0))
    titled(vstack([grid(panels, 2), txt]), "Module 06 - pelvis weight regions (green = inseam from the Module 05 seam polyline, red + = hip_near / hip_far / crotch / spine_base)",
           "near shorts leg -> thigh_near, far -> thigh_far, waist -> pelvis/spine; the inseam gate keeps each thigh on its own side").save(OUT / "pelvis_weight_regions.png")

    # ---------------- comparisons (Godot renders)
    def compare(group, joints, half, sc, fname, title):
        rows = []
        for jn in joints:
            keys = [k for k, j in by.items() if j["group"] == f"cmp_{group}" and j["joint"] == jn and k.endswith("__optimized")]
            keys.sort(key=lambda k: list(by[k]["anat_deg"].values())[0])
            for k in keys:
                pose = k.split("__")[1]
                j = by[k]
                ang = list(j["anat_deg"].values())[0]
                cells = []
                for v in ("temporary", "initial", "optimized"):
                    t = crop_joint(f"cmp__{pose}__{v}", view, j["joint_char"], half, sc)
                    sname = {"temporary": "module05_1_temporary", "initial": "module06_initial", "optimized": "module06_optimized"}[v]
                    mm = met[sname]["sweeps"][pose]["total"]
                    sg = rm["seam"].get(f"{jn}|{v}", {}).get(f"{ang:+d}")
                    sgt = f" seam+{sg['excess_over_rest_px']}" if sg else ""
                    label(t, f"{VARIANT_LABEL[v]}\n{jn} {ang:+d} {j['class']}\ninv {mm['inverted']} minA {mm['min_area_ratio']:.2f}{sgt}")
                    cells.append(t)
                rows.append(cells)
        tiles = [c for r in rows for c in r]
        img = grid(tiles, 3)
        titled(img, title, "same pose / scale for every column (Godot 4.7.2 renders); inv = inverted triangles (CPU LBS, whole body), minA = min area ratio, seam+ = Godot seam-gap px over rest").save(OUT / fname)
    compare("elbow", ["elbow_near", "elbow_far"], 115, 1.0, "elbow_deformation_comparison.png", "Module 06 - elbow: 05.1 temporary | 06 initial | 06 optimized (production <= 90 deg, stress 105/120)")
    compare("knee", ["knee_near", "knee_far"], 135, 0.85, "knee_deformation_comparison.png", "Module 06 - knee: 05.1 temporary | 06 initial | 06 optimized (production <= 100 deg, stress 105/120)")
    compare("hip", ["hip_near", "hip_far"], 150, 0.75, "hip_deformation_comparison.png", "Module 06 - hip: 05.1 temporary | 06 initial | 06 optimized (production +-30, stress +-45/60)")
    compare("shoulder", ["shoulder_near", "shoulder_far"], 150, 0.75, "shoulder_deformation_comparison.png", "Module 06 - shoulder: 05.1 temporary | 06 initial | 06 optimized (production +-30, stress +-45)")
    compare("torso", ["waist", "spine", "chest", "neck", "head"], 230, 0.5, "torso_deformation_comparison.png", "Module 06 - torso / waist / neck / head: 05.1 temporary | 06 initial | 06 optimized")

    # ---------------- production poses (temporary vs optimized), holdout worst
    def body(name, sc=0.3):
        im = rgba(REN / f"{name}.png")
        t = Image.fromarray(over(im).astype(np.uint8))
        return t.resize((int(t.width * sc), int(t.height * sc)), Image.LANCZOS)
    tiles = []
    for k in [n.split("__")[1] for n, j in by.items() if j["group"] == "production" and n.endswith("__optimized")]:
        a = body(f"prod__{k}__temporary")
        b = body(f"prod__{k}__optimized")
        mt = met["module05_1_temporary"]["production"][k]["total"]
        mo = met["module06_optimized"]["production"][k]["total"]
        label(a, f"{k}\n05.1 temporary\ninv {mt['inverted']} minA {mt['min_area_ratio']:.2f}")
        label(b, f"{by[f'prod__{k}__optimized']['class']}\n06 optimized\ninv {mo['inverted']} minA {mo['min_area_ratio']:.2f} e{mo['edge_stretch_max']:.2f}")
        pair = Image.new("RGB", (a.width * 2 + 4, a.height), (255, 255, 255))
        pair.paste(a, (0, 0))
        pair.paste(b, (a.width + 4, 0))
        tiles.append(pair)
    titled(grid(tiles, 5, 10), "Module 06 - production poses (left 05.1 temporary weights, right 06 optimized production weights; Godot renders, same scale)",
           "inv = inverted triangles, minA = smallest triangle area ratio, e = max edge stretch (CPU LBS on the same weights Godot binds)").save(OUT / "production_pose_sheet.png")
    tiles = []
    for n, j in by.items():
        if j["group"] == "holdout_worst" and n.endswith("__optimized"):
            k = n.split("__")[1]
            a, b = body(f"hold__{k}__temporary"), body(n)
            mt = met["module05_1_temporary"]["holdout"][k]["total"]
            mo = met["module06_optimized"]["holdout"][k]["total"]
            label(a, f"{k}\n05.1 temporary\ninv {mt['inverted']} minA {mt['min_area_ratio']:.2f}")
            label(b, f"06 optimized\ninv {mo['inverted']} minA {mo['min_area_ratio']:.2f}\nedge {mo['edge_stretch_max']:.2f}")
            pair = Image.new("RGB", (a.width * 2 + 4, a.height), (255, 255, 255))
            pair.paste(a, (0, 0))
            pair.paste(b, (a.width + 4, 0))
            tiles.append(pair)
    titled(grid(tiles, 4, 10), "Module 06 - holdout: 8 worst of 120 seeded random production poses for the optimized weights (never used in training)",
           "worst = smallest triangle area ratio; left 05.1 temporary, right 06 optimized (Godot renders)").save(OUT / "holdout_pose_worst_cases.png")

    # ---------------- rest render / difference / previews
    Image.open(REN / "rest_optimized_1254.png").save(OUT / "weighted_rest_render.png")
    a = rgba(ROOT / "tests/auto_weights/baseline_module05_1/mesh_rest_render.png")
    b = rgba(REN / "rest_optimized_1254.png")
    dd = np.abs(a - b).max(axis=2)
    vis = over(b, (245, 245, 245)) * 0.35 + 255 * 0.65
    vis[dd > 0] = [255, 0, 0]
    p1 = label(Image.fromarray(over(a).astype(np.uint8)).resize((627, 627)), "Module 05.1 rest (baseline)")
    p2 = label(Image.fromarray(over(b).astype(np.uint8)).resize((627, 627)), "Module 06 production rest")
    p3 = label(Image.fromarray(vis.astype(np.uint8)).resize((627, 627), Image.NEAREST), f"difference: {int((dd > 0).sum())} px, max {int(dd.max())}")
    titled(grid([p1, p2, p3], 3), f"Module 06 - rest pose regression vs Module 05.1 (same Godot backend / viewport / filtering): pixel-identical = {bool((dd == 0).all())}",
           "weights exported Godot-exact (k/65535, sum 65535, float32 encoding checked against Polygon2D normalisation + truncating uint16); plain floats changed 4841 px (max 4/255)").save(OUT / "weighted_rest_difference.png")
    Image.open(REN / "weighted_gameplay_scale_preview.png").save(OUT / "weighted_gameplay_scale_preview.png")
    Image.open(REN / "weighted_multi_instance_preview.png").save(OUT / "weighted_multi_instance_preview.png")

    # ---------------- GIFs
    gifs = {"weighted_elbow_test.gif": "elbow_bend_near", "weighted_knee_test.gif": "knee_bend_near", "weighted_hip_test.gif": "hip_swing_near",
            "weighted_shoulder_test.gif": "shoulder_swing", "weighted_torso_test.gif": "spine_lean", "weighted_run_probe.gif": "run", "weighted_shoot_probe.gif": "shoot"}
    gval = {"criterion": ">= 48 frames, >= 24 distinct, duration > 0, reopened with Pillow", "source": "Godot renders (tests/auto_weights/weighted_render.gd)", "files": {}}
    for gname, mo in gifs.items():
        frames = []
        for i in range(48):
            a = Image.open(REN / f"mot__{mo}__{i:02d}__temporary.png").convert("RGB")
            b = Image.open(REN / f"mot__{mo}__{i:02d}__optimized.png").convert("RGB")
            label(a, "05.1 temporary weights")
            label(b, "06 production weights")
            fr = Image.new("RGB", (a.width * 2 + 6, a.height), (255, 255, 255))
            fr.paste(a, (0, 0))
            fr.paste(b, (a.width + 6, 0))
            frames.append(fr)
        pal = frames[12].quantize(255)
        q = [f.quantize(palette=pal, dither=Image.Dither.NONE) for f in frames]
        q[0].save(RES / gname, save_all=True, append_images=q[1:], duration=70, loop=0, optimize=False, disposal=2)
        gi = Image.open(RES / gname)
        hs, durs = set(), []
        for i in range(gi.n_frames):
            gi.seek(i)
            hs.add(hashlib.md5(gi.convert("RGB").tobytes()).hexdigest())
            durs.append(gi.info.get("duration", 0))
        gval["files"][gname] = {"motion": mo, "n_frames": gi.n_frames, "distinct_frames": len(hs), "frame_duration_ms": durs[0], "total_ms": int(sum(durs)),
                                "size": list(gi.size), "passed": gi.n_frames >= 48 and len(hs) >= 24 and min(durs) > 0,
                                "sha256": hashlib.sha256((RES / gname).read_bytes()).hexdigest()}
    gval["status"] = "PASS" if all(v["passed"] for v in gval["files"].values()) else "FAIL"
    (RES / "module06_gif_validation.json").write_text(json.dumps(gval, indent=1))
    with zipfile.ZipFile(RES / "module06_motion.zip", "w", compression=zipfile.ZIP_STORED) as z:
        for gname in gifs:
            z.write(RES / gname, gname)
        z.write(RES / "module06_gif_validation.json", "module06_gif_validation.json")
    with zipfile.ZipFile(RES / "module06_motion.zip") as z:
        for gname, v in gval["files"].items():
            assert hashlib.sha256(z.read(gname)).hexdigest() == v["sha256"]
    print("images", sorted(p.name for p in OUT.iterdir()))
    print("gifs", gval["status"], {k: (v["n_frames"], v["distinct_frames"]) for k, v in gval["files"].items()})
    return 0


if __name__ == "__main__":
    sys.exit(main())
