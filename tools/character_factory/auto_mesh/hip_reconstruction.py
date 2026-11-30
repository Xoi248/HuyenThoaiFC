#!/usr/bin/env python3
"""Module 05.1 — procedural hidden-thigh reconstruction for leg_near (TD-12). V2 is never modified.

Shape: thigh tube along the anatomical thigh axis (knee -> hip_near), its two side edges continuing the measured
edges of the existing full-width thigh rows (tangent continuation), closed by a rounded cap (circle of radius w/2)
centred on the anatomical hip. The shape is clipped to the pelvis interior (pelvis alpha>0 eroded 3 px) so that at
rest every added pixel is under the shorts. Colour: flat skin sampled from the existing Module 02.1 hidden cap
(the same style: flat skin, no lineart inside the shorts). Edge: 1 px analytic anti-aliasing on the outer boundary only.

Only alpha==0 pixels are added. Transition pixels: V2 pixels with alpha<128 that belong to the Module 02.1
reconstruction mask (never original-visible pixels) and touch the new region are replaced so no internal alpha seam
remains; they are counted and reported.

Outputs: parts_completed_v3/leg_near_v3.png (+ .import preset), reconstruction_masks_v3/leg_near/*,
metadata/character_definition_v3.json (only leg_near changed), metadata/leg_near_v3_provenance.json.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

GEN = "05.1.0"


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def canvas(base: Path, part: dict, size, tex_path: Path | None = None) -> np.ndarray:
    a = np.asarray(Image.open(tex_path or (base / "parts_completed_v2" / f"{part['id']}.png")).convert("RGBA"))
    c = np.zeros((size[1], size[0], 4), np.uint8)
    x, y = int(part["source_offset"][0]), int(part["source_offset"][1])
    c[y:y + a.shape[0], x:x + a.shape[1]] = a
    return c


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", type=Path, default=Path("assets/characters/base"))
    ap.add_argument("--project", type=Path, default=Path("."))
    a = ap.parse_args()
    base, project = a.base.resolve(), a.project.resolve()
    md = base / "metadata"
    cdef_p = md / "character_definition.json"
    cdef = json.loads(cdef_p.read_text())
    lms = json.loads((md / "anatomical_landmarks.json").read_text())["landmarks"]
    size = tuple(cdef["source_image_size"])
    parts = {p["id"]: p for p in cdef["parts"]}
    leg = parts["leg_near"]
    v2_path = base / "parts_completed_v2/leg_near.png"
    v2_sha = sha(v2_path)
    guard = {p: sha(p) for p in sorted((base / "parts_completed_v2").glob("*.png")) + [cdef_p, base / "source/base_idle_34.png"]}

    L = canvas(base, leg, size)                     # V2 leg_near in source space
    alpha = L[..., 3]
    vis = alpha > 0
    rec2 = np.zeros(vis.shape, bool)
    ov2 = np.zeros(vis.shape, bool)
    ox, oy = int(leg["source_offset"][0]), int(leg["source_offset"][1])
    w2, h2 = leg["texture_size"]
    rec2[oy:oy + h2, ox:ox + w2] = np.asarray(Image.open(base / "reconstruction_masks_v2/leg_near/reconstruction_mask.png").convert("L")) > 127
    ov2[oy:oy + h2, ox:ox + w2] = np.asarray(Image.open(base / "reconstruction_masks_v2/leg_near/original_visible_mask.png").convert("L")) > 127
    pel = canvas(base, parts["pelvis"], size)[..., 3] > 0
    pel_in = ndimage.binary_erosion(pel, iterations=3)

    hip = np.array(lms["hip_near"]["source"], float)
    knee = np.array(lms["knee_near"]["source"], float)
    ax = (hip - knee) / np.linalg.norm(hip - knee)          # points UP the thigh (toward the hip)
    nrm = np.array([-ax[1], ax[0]])
    # measured thigh edges on full-width rows of the existing texture: cross-sections perpendicular to the axis
    leg_top_y = int(np.nonzero(vis.any(axis=1))[0].min())
    # sections perpendicular to the axis, from 22 px below the existing top edge, 60 px down the thigh
    t_start = (leg_top_y + 22.0 - hip[1]) / (-ax[1])         # y = hip_y - ax_y * t  (ax_y < 0)
    samples = []
    for t in np.arange(t_start, t_start + 60.0, 2.0):
        p = hip - ax * t
        line = p[None] + np.arange(-120, 120.5, 0.5)[:, None] * nrm[None]
        xi, yi = np.floor(line[:, 0]).astype(int), np.floor(line[:, 1]).astype(int)
        on = vis[yi, xi]
        if not on.any():
            continue
        idx = np.nonzero(on)[0]
        samples.append((t, line[idx[0]], line[idx[-1]]))
    lefts = np.array([s[1] for s in samples])
    rights = np.array([s[2] for s in samples])
    # tangent continuation: fit each edge as a line in (axis, normal) coordinates and extrapolate up to the hip
    def fit(pts):
        u = (pts - hip) @ ax
        v = (pts - hip) @ nrm
        k = np.polyfit(u, v, 1)
        return k
    kl, kr = fit(lefts), fit(rights)
    v_l_hip, v_r_hip = float(np.polyval(kl, 0.0)), float(np.polyval(kr, 0.0))
    width_hip = abs(v_r_hip - v_l_hip)
    mid_hip = hip + nrm * (v_l_hip + v_r_hip) / 2.0
    radius = width_hip / 2.0
    # shape = tube (between the fitted edges, from the existing rows up to the hip) U cap (disk r=w/2 at the hip)
    yy, xx = np.mgrid[0:size[1], 0:size[0]]
    P = np.stack([xx + 0.5, yy + 0.5], -1)
    U = (P - hip) @ ax
    V = (P - hip) @ nrm
    u_low = -t_start - 10.0                                   # tube overlaps the measured rows by 10 px
    vl, vr = np.polyval(kl, U), np.polyval(kr, U)
    lo, hi = np.minimum(vl, vr), np.maximum(vl, vr)
    tube = (U >= u_low) & (U <= 0.0) & (V >= lo) & (V <= hi)
    cap_d = np.hypot(*(P - mid_hip).transpose(2, 0, 1))
    cap = cap_d <= radius
    shape = (tube | cap) & pel_in
    # keep only the component connected to the existing leg (no floating islands)
    lab, n = ndimage.label(shape | vis)
    keep = lab == lab[int(lefts[0][1]), int(lefts[0][0])] if n else shape
    shape &= keep
    add = shape & ~vis                                       # new pixels: only where V2 is transparent
    transition = shape & vis & (alpha < 128) & rec2 & ~ov2 & ndimage.binary_dilation(add, iterations=2)
    # colour: flat skin sampled from the Module 02.1 hidden cap (reconstructed, opaque, not rim)
    cap_ref = rec2 & (alpha == 255) & ~ndimage.binary_dilation(~vis, iterations=3) & (yy < leg_top_y + 30)
    skin = np.median(L[cap_ref][:, :3], axis=0).astype(np.uint8)
    white = (L[cap_ref][:, :3].min(axis=1) > 225).mean()
    # 1-px analytic AA on the OUTER boundary of the merged region (distance to outside, sub-pixel by supersampling)
    merged = vis | shape
    ss = 4
    edge_zone = add & ~ndimage.binary_erosion(merged, iterations=1)
    cov = np.ones(vis.shape, float)
    for y, x in zip(*np.nonzero(edge_zone)):
        sub = (np.arange(ss) + 0.5) / ss
        pts = np.array([[x + sx, y + sy] for sy in sub for sx in sub])
        u = (pts - hip) @ ax
        v = (pts - hip) @ nrm
        inside_t = (u >= u_low) & (u <= 0) & (v >= np.minimum(np.polyval(kl, u), np.polyval(kr, u))) & (v <= np.maximum(np.polyval(kl, u), np.polyval(kr, u)))
        inside_c = np.hypot(*(pts - mid_hip).T) <= radius
        inside_p = pel_in[np.clip(pts[:, 1].astype(int), 0, size[1] - 1), np.clip(pts[:, 0].astype(int), 0, size[0] - 1)]
        cov[y, x] = float(((inside_t | inside_c) & inside_p).mean())
    out = L.copy()
    newpix = add | transition
    out[newpix, :3] = skin
    out[add, 3] = np.clip(np.round(255 * cov[add]), 1, 255).astype(np.uint8)
    out[transition, 3] = 255
    # new canvas = union bbox (V2 pixel positions preserved exactly, no resampling)
    ys, xs = np.nonzero(out[..., 3] > 0)
    nx0, ny0 = min(xs.min(), ox), min(ys.min(), oy)
    nx1, ny1 = max(xs.max() + 1, ox + w2), max(ys.max() + 1, oy + h2)
    tex = out[ny0:ny1, nx0:nx1]
    # outputs
    d3 = base / "parts_completed_v3"
    d3.mkdir(exist_ok=True)
    tex_p = d3 / "leg_near_v3.png"
    Image.fromarray(tex, "RGBA").save(tex_p)
    md3 = base / "reconstruction_masks_v3/leg_near"
    md3.mkdir(parents=True, exist_ok=True)
    (md3.parent / ".gdignore").write_text("")  # masks are tool data, not Godot resources (same as reconstruction_masks_v2)
    crop = (slice(ny0, ny1), slice(nx0, nx1))
    rec3 = (rec2 | newpix)[crop]
    Image.fromarray((rec3 * 255).astype(np.uint8)).save(md3 / "reconstruction_mask.png")
    Image.fromarray((ov2[crop] * 255).astype(np.uint8)).save(md3 / "original_visible_mask.png")
    Image.fromarray((add[crop] * 255).astype(np.uint8)).save(md3 / "hip_extension_mask.png")
    Image.fromarray((transition[crop] * 255).astype(np.uint8)).save(md3 / "transition_mask.png")
    # import preset identical to the V2 textures (lossless, mipmaps, fix_alpha_border, no resize)
    imp = (base / "parts_completed_v2/leg_near.png.import").read_text()
    res_old = "res://" + v2_path.relative_to(project).as_posix()
    res_new = "res://" + tex_p.relative_to(project).as_posix()
    lines = [l for l in imp.splitlines() if not l.startswith(("uid=", "path=", "dest_files=", "source_file="))]
    imp_new = "\n".join(lines).replace(res_old, res_new)
    md5 = hashlib.md5(res_new.encode()).hexdigest()
    dest = f"res://.godot/imported/{tex_p.name}-{md5}.ctex"
    imp_new = imp_new.replace('type="CompressedTexture2D"', f'type="CompressedTexture2D"\npath="{dest}"')
    imp_new = imp_new.replace("[deps]", f'[deps]\n\nsource_file="{res_new}"\ndest_files=["{dest}"]')
    (d3 / "leg_near_v3.png.import").write_text(imp_new + "\n")
    # character definition v3: identical except leg_near
    c3 = copy.deepcopy(cdef)
    origin = np.array(cdef["character_origin"]["source"], float)
    for p in c3["parts"]:
        if p["id"] != "leg_near":
            continue
        p["texture_path"] = res_new
        p["texture_sha256"] = sha(tex_p)
        p["texture_size"] = [int(nx1 - nx0), int(ny1 - ny0)]
        p["source_offset"] = [float(nx0), float(ny0)]
        p["source_bounds"] = [float(nx0), float(ny0), float(nx1), float(ny1)]
        p["character_bounds"] = [float(nx0 - origin[0]), float(ny0 - origin[1]), float(nx1 - origin[0]), float(ny1 - origin[1])]
        p["transform"]["position"] = [float(nx0 - origin[0]), float(ny0 - origin[1])]
        p["reconstruction_mask_path"] = "res://" + (md3 / "reconstruction_mask.png").relative_to(project).as_posix()
        p["original_visible_mask_path"] = "res://" + (md3 / "original_visible_mask.png").relative_to(project).as_posix()
        p["reconstructed_pixel_count"] = int(rec3.sum())
        p["texture_version"] = "v3 (Module 05.1 hip extension)"
    c3["definition_version"] = "v3 (Module 05.1: leg_near_v3 only)"
    c3["parent_definition"] = {"path": "res://" + cdef_p.relative_to(project).as_posix(), "sha256": sha(cdef_p)}
    (md / "character_definition_v3.json").write_text(json.dumps(c3, indent=2, ensure_ascii=False))
    prov = {
        "generator": "tools/character_factory/auto_mesh/hip_reconstruction.py", "generator_version": GEN, "modified_part_id": "leg_near",
        "parent_texture_path": res_old, "parent_texture_sha256": v2_sha, "new_texture_path": res_new, "new_texture_sha256": sha(tex_p),
        "old_texture_size": [w2, h2], "new_texture_size": [int(nx1 - nx0), int(ny1 - ny0)],
        "old_source_offset": [float(ox), float(oy)], "new_source_offset": [float(nx0), float(ny0)],
        "v2_pixel_shift_in_new_texture": [int(ox - nx0), int(oy - ny0)],
        "added_pixels": int(add.sum()), "transition_pixels_replaced": int(transition.sum()),
        "transition_rule": "V2 pixels with alpha<128 inside the Module 02.1 reconstruction mask (not original-visible) within 2 px of the new region",
        "reconstruction_mask": "res://" + (md3 / "reconstruction_mask.png").relative_to(project).as_posix(),
        "hip_extension_mask": "res://" + (md3 / "hip_extension_mask.png").relative_to(project).as_posix(),
        "parameters": {"thigh_axis": "knee_near -> hip_near (anatomical, Module 04, unchanged)", "edge_fit_sections": len(samples),
                       "left_edge_fit_v_of_u": kl.tolist(), "right_edge_fit_v_of_u": kr.tolist(), "width_at_hip_px": width_hip,
                       "cap_centre_source": mid_hip.tolist(), "cap_radius_px": radius, "tube_start_u": u_low,
                       "clip": "pelvis alpha>0 eroded 3 px (added pixels stay under the shorts at rest)", "aa_supersampling": ss,
                       "skin_rgb": skin.tolist(), "skin_reference": "median of the opaque Module 02.1 hidden cap pixels", "white_reference_fraction": float(white)},
        "hip_near_source": hip.tolist(), "hip_inside_new_alpha": bool(out[int(hip[1]), int(hip[0]), 3] > 0),
    }
    (md / "leg_near_v3_provenance.json").write_text(json.dumps(prov, indent=2))
    for p, h in guard.items():
        assert sha(p) == h, f"{p} modified"
    print(json.dumps({k: prov[k] for k in ("old_texture_size", "new_texture_size", "old_source_offset", "new_source_offset", "added_pixels",
                                            "transition_pixels_replaced", "hip_inside_new_alpha")}), "width", round(width_hip, 1), "skin", skin.tolist())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
