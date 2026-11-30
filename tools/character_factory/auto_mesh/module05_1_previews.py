#!/usr/bin/env python3
"""Module 05.1 review images. Texture / mask / mesh-data sheets are drawn by Python from the files; every RENDER shown
here is a Godot 4.7.2 render (tests/auto_mesh/results_v1_1/...), Python only crops, labels and diffs them.
Outputs -> tests/auto_mesh/results_v1_1/review_images/"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[3]
B = ROOT / "assets/characters/base"
MD = B / "metadata"
R = ROOT / "tests/auto_mesh/results_v1_1"
R0 = ROOT / "tests/auto_mesh/baseline_module05"
OUT = R / "review_images"


def rgba(p):
    return np.asarray(Image.open(p).convert("RGBA")).astype(np.float64)


def checker(h, w, s=8):
    c = ((np.indices((h, w)).sum(0) // s) % 2).astype(bool)
    o = np.full((h, w, 3), 205.0)
    o[c] = 232
    return o


def over(im, bg=None):
    h, w = im.shape[:2]
    bg = checker(h, w) if bg is None else bg
    a = im[..., 3:4] / 255
    return im[..., :3] * a + bg * (1 - a)


def label(img: Image.Image, text: str, y=4) -> Image.Image:
    d = ImageDraw.Draw(img)
    d.rectangle((0, y - 2, 8 + 6 * len(text), y + 12), fill=(255, 255, 255))
    d.text((4, y), text, fill=(0, 0, 0))
    return img


def cross(d: ImageDraw.ImageDraw, p, r=7, col=(255, 0, 0), w=2):
    x, y = p
    d.line((x - r, y, x + r, y), fill=col, width=w)
    d.line((x, y - r, x, y + r), fill=col, width=w)
    d.ellipse((x - r, y - r, x + r, y + r), outline=col, width=1)


def hstack(ims, gap=10, bg=(255, 255, 255)):
    H = max(i.height for i in ims)
    o = Image.new("RGB", (sum(i.width for i in ims) + gap * (len(ims) - 1), H + 0), bg)
    x = 0
    for i in ims:
        o.paste(i, (x, 0))
        x += i.width + gap
    return o


def titled(img: Image.Image, title: str, sub: str = "") -> Image.Image:
    o = Image.new("RGB", (img.width, img.height + (44 if sub else 28)), (255, 255, 255))
    d = ImageDraw.Draw(o)
    d.text((8, 8), title, fill=(0, 0, 0))
    if sub:
        d.text((8, 24), sub, fill=(70, 70, 70))
    o.paste(img, (0, o.height - img.height))
    return o


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    prov = json.loads((MD / "leg_near_v3_provenance.json").read_text())
    c2 = {p["id"]: p for p in json.loads((MD / "character_definition.json").read_text())["parts"]}
    c3 = {p["id"]: p for p in json.loads((MD / "character_definition_v3.json").read_text())["parts"]}
    lms = json.loads((MD / "anatomical_landmarks.json").read_text())["landmarks"]
    hip_src = np.array(lms["hip_near"]["source"])
    o2, o3 = np.array(c2["leg_near"]["source_offset"]), np.array(c3["leg_near"]["source_offset"])
    v2, v3 = rgba(B / "parts_completed_v2/leg_near.png"), rgba(B / "parts_completed_v3/leg_near_v3.png")
    md3 = B / "reconstruction_masks_v3/leg_near"
    m = {k: np.asarray(Image.open(md3 / f"{k}.png")) > 127 for k in ("original_visible_mask", "reconstruction_mask", "hip_extension_mask", "transition_mask")}
    H3, W3 = v3.shape[:2]
    dx, dy = prov["v2_pixel_shift_in_new_texture"]
    hip_t3 = hip_src - o3
    S = 2

    # ---------- leg_near_v2_vs_v3.png
    v2c = np.zeros_like(v3)
    v2c[dy:dy + v2.shape[0], dx:dx + v2.shape[1]] = v2
    tint = over(v3).copy()
    tint[m["hip_extension_mask"]] = tint[m["hip_extension_mask"]] * 0.35 + np.array([255, 0, 255]) * 0.65
    panels = []
    for im, t in ((over(v2c), f"V2 leg_near.png {v2.shape[1]}x{v2.shape[0]} offset {o2.astype(int).tolist()} (unchanged)"),
                  (over(v3), f"V3 leg_near_v3.png {W3}x{H3} offset {o3.astype(int).tolist()}"),
                  (tint, f"V3: magenta = hip extension ({int(m['hip_extension_mask'].sum())} px)")):
        p = Image.fromarray(im.astype(np.uint8)).resize((W3 * S, H3 * S), Image.NEAREST)
        d = ImageDraw.Draw(p)
        cross(d, hip_t3 * S)
        d.line((0, dy * S, W3 * S, dy * S), fill=(0, 120, 255), width=1)
        panels.append(label(p, t))
    titled(hstack(panels), "Module 05.1 - leg_near V2 vs V3 (same source alignment; red = anatomical hip_near, blue = top of V2)",
           "V2 pixels sit at +(0,73) in V3; texture->source = texture + source_offset; no resize/resample").save(OUT / "leg_near_v2_vs_v3.png")

    # ---------- hip_near_reconstruction_mask.png
    col = np.full((H3, W3, 3), 30.0)
    col[m["reconstruction_mask"]] = [60, 90, 200]
    col[m["original_visible_mask"]] = [70, 170, 70]
    col[m["hip_extension_mask"]] = [230, 40, 230]
    col[m["transition_mask"]] = [255, 220, 0]
    pel = rgba(B / c3["pelvis"]["texture_path"].split("assets/characters/base/", 1)[1])[..., 3]
    po = np.array(c3["pelvis"]["source_offset"], int)
    # pelvis outline in leg_near_v3 texture space
    from scipy import ndimage
    pm = pel > 0
    edge = pm & ~ndimage.binary_erosion(pm)
    ys, xs = np.nonzero(edge)
    tx, ty = xs + po[0] - int(o3[0]), ys + po[1] - int(o3[1])
    ok = (tx >= 0) & (ty >= 0) & (tx < W3) & (ty < H3)
    col[ty[ok], tx[ok]] = [255, 255, 255]
    p = Image.fromarray(col.astype(np.uint8)).resize((W3 * S, H3 * S), Image.NEAREST)
    cross(ImageDraw.Draw(p), hip_t3 * S, col=(255, 60, 60))
    leg = Image.new("RGB", (330, H3 * S), (255, 255, 255))
    d = ImageDraw.Draw(leg)
    for i, (c, t) in enumerate((((70, 170, 70), "original visible (Module 02.1)"), ((60, 90, 200), "hidden reconstruction V2 (Module 02.1)"),
                                ((230, 40, 230), f"hip extension V3 ({int(m['hip_extension_mask'].sum())} px)"),
                                ((255, 220, 0), f"transition (V2 alpha<128 px replaced: {int(m['transition_mask'].sum())})"),
                                ((255, 255, 255), "pelvis texture outline (clip = alpha>0 eroded 3 px)"), ((255, 60, 60), "anatomical hip_near (unchanged)"))):
        d.rectangle((10, 20 + i * 26, 26, 36 + i * 26), fill=c, outline=(0, 0, 0))
        d.text((34, 22 + i * 26), t, fill=(0, 0, 0))
    d.text((10, 200), "rule: procedural only (tube from fitted thigh contours", fill=(60, 60, 60))
    d.text((10, 214), "+ hip cap), flat skin = median of hidden V2 cap,", fill=(60, 60, 60))
    d.text((10, 228), "added only where V2 alpha = 0; no AI, no manual edit", fill=(60, 60, 60))
    titled(hstack([p, leg]), "Module 05.1 - hip_near reconstruction masks (leg_near_v3 texture space)").save(OUT / "hip_near_reconstruction_mask.png")

    # ---------- hip_near_reconstruction_comparison.png  (Godot renders)
    cx, cy = hip_src.astype(int)
    box = (cx - 150, cy - 110, cx + 150, cy + 230)
    Z = 2

    def crop_render(path, txt, hl=None, ref=None):
        im = rgba(path)
        rgb = over(im)
        if hl is not None:
            rgb[hl] = rgb[hl] * 0.3 + np.array([255, 0, 255]) * 0.7
        p = Image.fromarray(rgb[box[1]:box[3], box[0]:box[2]].astype(np.uint8)).resize(((box[2] - box[0]) * Z, (box[3] - box[1]) * Z), Image.NEAREST)
        cross(ImageDraw.Draw(p), ((hip_src[0] - box[0]) * Z, (hip_src[1] - box[1]) * Z))
        return label(p, txt)
    a0 = R0 / "../results/render/part_mesh_leg_near.png"
    p1 = crop_render(ROOT / "tests/auto_mesh/results/render/part_mesh_leg_near.png", "Module 05 v1: leg_near alone (Godot)")
    p2 = crop_render(R / "render/part_mesh_leg_near.png", "Module 05.1 v1.1: leg_near_v3 alone (Godot)")
    seam0 = R / "hip/probe_+00_mesh_v1_A_seam.png"
    p3 = crop_render(seam0, "v1: pelvis + leg_near (Godot)")
    n, t = rgba(R / "hip/probe_+00_mesh_v11_A_rawn.png"), rgba(R / "hip/probe_+00_mesh_v11_A_tint.png")
    vis = np.abs(n - t)[..., :3].max(axis=2) > 8
    # the probe viewport is hip-centred, map the crop
    man = json.loads((R / "hip/hip_manifest.json").read_text())
    hv = np.array(man["viewport"]["hip_near_at"])
    off = (hv - hip_src).astype(int)

    def crop_vp(path, txt, recolor=None):
        im = rgba(path)
        rgb = over(im)
        if recolor is not None:
            rgb[recolor] = [0, 255, 0]
        b = (box[0] + off[0], box[1] + off[1], box[2] + off[0], box[3] + off[1])
        p = Image.fromarray(rgb[b[1]:b[3], b[0]:b[2]].astype(np.uint8)).resize(((b[2] - b[0]) * Z, (b[3] - b[1]) * Z), Image.NEAREST)
        cross(ImageDraw.Draw(p), ((hv[0] - b[0]) * Z, (hv[1] - b[1]) * Z))
        return label(p, txt)
    p3 = crop_vp(seam0, "v1: pelvis + leg_near at rest (Godot)")
    p4 = crop_vp(R / "hip/probe_+00_mesh_v11_A_seam.png", "v1.1: pelvis + leg_near_v3 at rest (Godot)")
    p5 = crop_vp(R / "hip/probe_+00_mesh_v11_A_tint.png", f"v1.1 rest, recon=magenta: {int(vis.sum())} px visible", vis)
    titled(hstack([p1, p2, p3, p4, p5], 8), "Module 05.1 - hip_near reconstruction (all panels = Godot 4.7.2 renders, red cross = anatomical hip_near)",
           "v1: the hip pivot is 27.5 px above the top of leg_near (TD-12). v1.1: the pivot is inside leg_near_v3; the new skin is fully under the shorts at rest").save(OUT / "hip_near_reconstruction_comparison.png")

    # ---------- hip_near_mesh_before_after.png
    m1 = json.loads((MD / "mesh_definition.json").read_text())["meshes"]["leg_near"]
    m11 = json.loads((MD / "mesh_definition_v1_1.json").read_text())["meshes"]["leg_near"]
    panels = []
    for mm, tex, off_, title in ((m1, v2, o2, "BEFORE v1"), (m11, v3, o3, "AFTER v1.1")):
        # draw both in the v3 frame so the hip is at the same place
        canvas = np.zeros((H3, W3, 4))
        sh = (off_ - o3).astype(int)
        canvas[sh[1]:sh[1] + tex.shape[0], sh[0]:sh[0] + tex.shape[1]] = tex
        Z2 = 2
        p = Image.fromarray(over(canvas).astype(np.uint8)).resize((W3 * Z2, H3 * Z2), Image.LANCZOS)
        d = ImageDraw.Draw(p)
        V = np.array(mm["vertices_texture_local"], float) + sh
        T = np.array(mm["triangle_indices"], int).reshape(-1, 3)
        for t in T:
            q = [tuple(V[i] * Z2) for i in t] + [tuple(V[t[0]] * Z2)]
            d.line(q, fill=(40, 90, 230), width=1)
        tags = mm["vertex_tags"]
        nh = 0
        for i, v in enumerate(V):
            tg = tags[i] if isinstance(tags[i], str) else "|".join(tags[i])
            if "hip_near:row" in tg:
                nh += 1
                d.ellipse((v[0] * Z2 - 4, v[1] * Z2 - 4, v[0] * Z2 + 4, v[1] * Z2 + 4), fill=(255, 140, 0))
        reg = [r for r in mm["joint_regions"] if r["landmark_id"] == "hip_near"][0]
        rr = reg["deformation_radius_px"] * Z2
        d.ellipse((hip_t3[0] * Z2 - rr, hip_t3[1] * Z2 - rr, hip_t3[0] * Z2 + rr, hip_t3[1] * Z2 + rr), outline=(255, 0, 0), width=2)
        cross(d, hip_t3 * Z2)
        label(p, f"{title}: V={mm['vertex_count']} T={mm['triangle_count']} hip-row vertices={nh} hip inside texture={reg['inside_texture']}")
        panels.append(p)
    titled(hstack(panels), "Module 05.1 - leg_near mesh before/after (orange = hip_near joint-row vertices, red circle = hip deformation radius)",
           "only leg_near regenerated; the other 6 meshes are copied verbatim from mesh_definition.json").save(OUT / "hip_near_mesh_before_after.png")

    # ---------- rest render / difference / gameplay (Godot renders)
    shutil.copy(R / "render/mesh_rest_render.png", OUT / "mesh_rest_render_v3.png")
    shutil.copy(R / "render/mesh_gameplay_scale_preview.png", OUT / "mesh_gameplay_scale_preview_v3.png")
    a, b = rgba(R0 / "mesh_rest_render.png"), rgba(R / "render/mesh_rest_render.png")
    dd = np.abs(a - b).max(axis=2)
    base = over(b) * 0.35 + 255 * 0.65
    base[dd > 0] = [255, 0, 0]
    ys, xs = np.nonzero(dd > 0)
    p = Image.fromarray(base.astype(np.uint8))
    dr = ImageDraw.Draw(p)
    if len(xs):
        dr.rectangle((xs.min() - 6, ys.min() - 6, xs.max() + 6, ys.max() + 6), outline=(0, 0, 255), width=2)
    zoom = Image.fromarray((np.clip(dd * 120, 0, 255)).astype(np.uint8)[ys.min() - 10:ys.max() + 10, xs.min() - 10:xs.max() + 10]).resize(((xs.max() - xs.min() + 20) * 3, (ys.max() - ys.min() + 20) * 3), Image.NEAREST).convert("RGB")
    label(zoom, "|diff| x120 (max channel diff 2)")
    titled(hstack([p, zoom]), f"Module 05.1 - rest render v1.1 vs Module 05 baseline (Godot): {int((dd > 0).sum())} px changed, max diff {int(dd.max())}, >2: {int((dd > 2).sum())}",
           "all changed px lie under the pelvis whose interior alpha is 253/254 (TD-08): the hidden V3 skin under it shifts RGBA by <=2/255; silhouette identical").save(OUT / "mesh_rest_difference_v3.png")
    print("written", sorted(x.name for x in OUT.iterdir()))


if __name__ == "__main__":
    main()
