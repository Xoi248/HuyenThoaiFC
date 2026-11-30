#!/usr/bin/env python3
"""Module 05.1 - measure the Godot hip renders (tests/auto_mesh/hip_deformation_probe.gd). Python only measures + lays out sheets.
Per pose and variant (rigid_v2 | mesh_v1_A (before) | mesh_v11_A | mesh_v11_B):
  seam gap   = measured on the *_seam renders (ONLY pelvis + leg_near visible, so arm/torso and inter-leg gaps cannot
               be counted): transparent px within 80 px of hip_near that are enclosed holes or thin cracks
               (morphological closing r=4); wide open transparent area = natural gap, counted separately
  visible reconstructed skin = |render - tinted render| > 8 (v1.1 only); protrusion = visible recon px outside the shorts
  contour change vs rigid V2 = silhouette XOR in the disk; triangle inversion / stretching from Godot-skinned vertices."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

ROOT = Path(__file__).resolve().parents[3]
H = ROOT / "tests/auto_mesh/results_v1_1/hip"
OUT = ROOT / "tests/auto_mesh/results_v1_1"
MD = ROOT / "assets/characters/base/metadata"
VAR = ["rigid_v2", "mesh_v1_A", "mesh_v1_B", "mesh_v11_A", "mesh_v11_B"]
R_DISK = 80


def rgba(p):
    return np.asarray(Image.open(p).convert("RGBA")).astype(np.int32)


def disk(r):
    y, x = np.ogrid[-r:r + 1, -r:r + 1]
    return x * x + y * y <= r * r


def gap_metrics(a: np.ndarray, roi: np.ndarray) -> dict:
    op = a[..., 3] > 0
    crack = ndimage.binary_closing(op, structure=disk(4)) & ~op
    holes = ndimage.binary_fill_holes(op) & ~op
    seam = (crack | holes) & roi
    lab, n = ndimage.label(seam)
    largest = int(ndimage.sum(np.ones_like(lab), lab, range(1, n + 1)).max()) if n else 0
    natural = roi & ~op & ~seam
    return {"seam_gap_px": int(seam.sum()), "largest_connected_gap_px": largest, "gap_components": int(n), "natural_open_gap_px": int(natural.sum())}, seam


def tri_stats(V, V0, T):
    def sg(Q):
        a, b, c = Q[T[:, 0]], Q[T[:, 1]], Q[T[:, 2]]
        return (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])
    s0, s1 = sg(V0), sg(V)
    e = lambda Q: np.stack([np.hypot(*(Q[T[:, i]] - Q[T[:, (i + 1) % 3]]).T) for i in range(3)], 1)
    r = e(V) / np.maximum(e(V0), 1e-9)
    ar = np.abs(s1) / np.maximum(np.abs(s0), 1e-9)
    return {"inverted_triangles": int((np.sign(s0) != np.sign(s1)).sum()), "edge_stretch_max": round(float(r.max()), 3), "edge_compress_min": round(float(r.min()), 3),
            "area_ratio_min": round(float(ar.min()), 3), "area_ratio_max": round(float(ar.max()), 3), "triangles_area_lt_0_25": int((ar < 0.25).sum())}


def classify(ang: int) -> str:
    return "REST" if ang == 0 else ("SOFT" if abs(ang) <= 30 else ("STRESS" if abs(ang) <= 60 else "OUT_OF_LIMIT"))


def analyse(prefix: str, man: dict, verts: dict, mdef: dict, rest_prefix: str) -> dict:
    hip = np.array(man["viewport"]["hip_near_at"], float)
    W, Hh = man["viewport"]["size"]
    yy, xx = np.mgrid[0:Hh, 0:W]
    roi = (xx + 0.5 - hip[0]) ** 2 + (yy + 0.5 - hip[1]) ** 2 <= R_DISK ** 2
    imgs = {v: rgba(H / f"{prefix}_{v}.png") for v in VAR}
    out = {}
    ref = imgs["rigid_v2"][..., 3] >= 128
    for v in VAR:
        g, seam = gap_metrics(rgba(H / f"{prefix}_{v}_seam.png"), roi)
        sil = imgs[v][..., 3] >= 128
        g["silhouette_xor_vs_rigid_v2_in_disk"] = int(((sil ^ ref) & roi).sum())
        g["silhouette_px_in_disk"] = int((sil & roi).sum())
        if v.startswith("mesh_v11"):
            t = rgba(H / f"{prefix}_{v}_tint.png")
            rn = rgba(H / f"{prefix}_{v}_rawn.png")
            dd = np.abs(rn - t)[..., :3].max(axis=2)
            vis = dd > 8
            g["visible_reconstructed_skin_px"] = int(vis.sum())
            g["visible_reconstructed_skin_max_diff"] = int(dd.max())
            g["reconstructed_skin_bleed_px_diff_1_8"] = int(((dd > 0) & ~vis).sum())
            g["raw_texture_render_vs_imported_texture_max_diff"] = int(np.abs(rn - imgs[v]).max())
            g["unwanted_protrusion_px"] = int(vis.sum())   # any visible magenta = reconstruction showing outside the shorts
            tag = f"{prefix}_{v[-1]}"
            g["mesh"] = {}
            for pid in ("leg_near", "pelvis"):
                T = np.array(mdef["meshes"][pid]["triangle_indices"], int).reshape(-1, 3)
                g["mesh"][pid] = tri_stats(np.array(verts[tag][pid]), np.array(verts[f"{rest_prefix}_{v[-1]}"][pid]), T)
        out[v] = g
    return out


def tile(im: np.ndarray, crop, scale, label, hl=None) -> Image.Image:
    x0, y0, x1, y1 = crop
    bg = np.full(im.shape[:2] + (3,), 205.0)
    ck = ((np.indices(im.shape[:2]).sum(0) // 12) % 2).astype(bool)
    bg[ck] = 228
    a = im[..., 3:4] / 255.0
    rgb = im[..., :3] * a + bg * (1 - a)
    if hl is not None:
        rgb[hl] = [255, 0, 0]
    t = Image.fromarray(rgb[y0:y1, x0:x1].astype(np.uint8)).resize((int((x1 - x0) * scale), int((y1 - y0) * scale)), Image.LANCZOS)
    ImageDraw.Draw(t).text((4, 2), label, fill=(0, 0, 0))
    return t


def sheet(rows: list, cols: list, crop, scale, path: Path, title: str, man: dict):
    hip = np.array(man["viewport"]["hip_near_at"], float)
    W, Hh = man["viewport"]["size"]
    yy, xx = np.mgrid[0:Hh, 0:W]
    roi = (xx + 0.5 - hip[0]) ** 2 + (yy + 0.5 - hip[1]) ** 2 <= R_DISK ** 2
    tiles = []
    for prefix, rlabel in rows:
        row = []
        for v, clabel in cols:
            if v == "tint_vis":
                n, t = rgba(H / f"{prefix}_mesh_v11_B_rawn.png"), rgba(H / f"{prefix}_mesh_v11_B_tint.png")
                vis = np.abs(n - t)[..., :3].max(axis=2) > 8
                row.append(tile(t, crop, scale, f"{rlabel} | {clabel}: {int(vis.sum())} px visible"))
            else:
                im = rgba(H / f"{prefix}_{v}.png")
                _, seam = gap_metrics(rgba(H / f"{prefix}_{v}_seam.png"), roi)
                row.append(tile(im, crop, scale, f"{rlabel} | {clabel} gap {int(seam.sum())}", ndimage.binary_dilation(seam, iterations=1)))
        tiles.append(row)
    tw, th = tiles[0][0].size
    S = Image.new("RGB", (tw * len(cols) + 6 * (len(cols) - 1), th * len(rows) + 6 * (len(rows) - 1) + 28), (255, 255, 255))
    ImageDraw.Draw(S).text((6, 8), title, fill=(0, 0, 0))
    for r, row in enumerate(tiles):
        for c, t in enumerate(row):
            S.paste(t, (c * (tw + 6), 28 + r * (th + 6)))
    S.save(path)


def main():
    man = json.loads((H / "hip_manifest.json").read_text())
    verts = json.loads((H / "hip_vertices.json").read_text())
    mdef = json.loads((MD / "mesh_definition_v1_1.json").read_text())
    rep = {"method": __doc__, "disk_radius_px": R_DISK, "probes": {}, "combined": {}}
    for ang in man["probes"]["angles"]:
        p = "probe_%+03d" % ang
        rep["probes"][str(ang)] = {"class": classify(ang), **analyse(p, man, verts, mdef, "probe_+00")}
    for k in man["combined"]:
        rep["combined"][k] = {"pose_deg": man["combined"][k], **analyse(f"combo_{k}", man, verts, mdef, "probe_+00")}
    # summary + verdicts
    def worst(group, v, key):
        return max(e[v][key] for e in group.values())
    pr = rep["probes"]
    rest_gap = {v: pr["0"][v]["seam_gap_px"] for v in VAR}
    soft = {k: e for k, e in pr.items() if e["class"] in ("REST", "SOFT")}
    summ = {}
    for v in VAR:
        summ[v] = {"rest_seam_gap_px": rest_gap[v], "max_seam_gap_soft_px": worst(soft, v, "seam_gap_px"), "max_seam_gap_all_px": worst(pr, v, "seam_gap_px"),
                   "max_largest_gap_soft_px": worst(soft, v, "largest_connected_gap_px"), "max_largest_gap_all_px": worst(pr, v, "largest_connected_gap_px"),
                   "max_seam_gap_combined_px": worst(rep["combined"], v, "seam_gap_px")}
        if v.startswith("mesh_v11"):
            summ[v]["max_visible_recon_soft_px"] = worst(soft, v, "visible_reconstructed_skin_px")
            summ[v]["max_visible_recon_all_px"] = worst(pr, v, "visible_reconstructed_skin_px")
            summ[v]["max_visible_recon_combined_px"] = worst(rep["combined"], v, "visible_reconstructed_skin_px")
            summ[v]["inversions_all"] = max(e[v]["mesh"][p]["inverted_triangles"] for e in list(pr.values()) + list(rep["combined"].values()) for p in ("leg_near", "pelvis"))
            summ[v]["edge_stretch_max_all"] = max(e[v]["mesh"][p]["edge_stretch_max"] for e in list(pr.values()) + list(rep["combined"].values()) for p in ("leg_near", "pelvis"))
    rep["summary"] = summ
    (OUT / "hip_deformation_metrics.json").write_text(json.dumps(rep, indent=1))
    # sheets
    cols = [("rigid_v2", "rigid V2"), ("mesh_v1_A", "v1 A"), ("mesh_v1_B", "v1 B (before)"), ("mesh_v11_A", "v1.1 A"), ("mesh_v11_B", "v1.1 B"), ("tint_vis", "B recon=magenta")]
    hip = man["viewport"]["hip_near_at"]
    crop = (int(hip[0]) - 190, int(hip[1]) - 130, int(hip[0]) + 210, int(hip[1]) + 250)
    sheet([("probe_%+03d" % a, "thigh %+d %s" % (a, classify(a))) for a in man["probes"]["angles"]], cols, crop, 0.75,
          OUT / "hip_near_deformation_probe_sheet.png",
          "Module 05.1 hip_near probes (Godot 4.7.2 renders). red = seam gap (enclosed hole / crack <8px) within 80px of hip_near; B = TEMPORARY hip-coordinated weights", man)
    sheet([(f"combo_{k}", k) for k in man["combined"]], cols, (0, 0) + tuple(man["viewport"]["size"]), 0.42,
          OUT / "hip_near_combined_pose_sheet.png", "Module 05.1 combined pose smoke (Godot renders): rigid V2 | v1 A | v1 B | v1.1 A | v1.1 B | v1.1 B recon tint; red = seam gap", man)
    for v, s in summ.items():
        print(v, s)


if __name__ == "__main__":
    main()
