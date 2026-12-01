#!/usr/bin/env python3
"""Module 06.2B - pose-aware neck texture reconstruction (TD-24).

1. Godot renders (refine_render.gd) of the current production variant at a neck/head pose set: neck +-5/+-10 (and +-2.5/7.5
   samples), head tilts +-5..+-15, neck+head, neck+spine, neck+chest, neck+shoulder (production limits only).
2. Gap pixels = the Module 06 metric mask (transparent px inside closing(r=4) | holes) around the neck and head joints (ROI x 1.5).
3. Each gap pixel is mapped into NECK TEXTURE SPACE through the inverse of the skinning transform of the nearest deformed neck
   vertex (CPU LBS with the production weights, character space): t = M_v^-1 c - polygon_position. Pixels farther than
   max_attach_px from the deformed neck mesh are not attributed to the neck (reported, never filled).
4. Fill = (needed, dilated) & (rest-hidden: head alpha == 255 or torso alpha == 255 at the same source pixel; both are drawn
   above the neck) & (neck currently transparent). Original neck pixels are never modified (protection mask).
   The fill is smoothed (closing / hole fill) INSIDE the hidden mask only and must touch the existing neck alpha.
5. Colours: nearest original SKIN pixel of the neck (alpha 255, not outline: lum >= 110) via the distance-transform index
   (contour / cel-shading continuation, no new outline), then a 3x3 mean restricted to the new pixels.
Outputs: parts_completed_v3/neck_v3.png (+ masks in reconstruction_masks_v4/neck/), metadata/character_definition_v4.json,
tests/deformation_refine/results_06_2/neck_reconstruction_report.json
  python3 neck_reconstruction.py analyse --variant v12_w2 [--extra jobs.json] [--tag iter0]
  python3 neck_reconstruction.py build --from-analysis iter0[,iter1]"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "tools/character_factory/auto_weights"))
from compare_variants import render  # noqa: E402
from jobs_06_1 import JOINTS, MD, joint_char, widths, write  # noqa: E402
from kinematics import Skeleton, skin  # noqa: E402

B = ROOT / "assets/characters/base"
RES2 = ROOT / "tests/deformation_refine/results_06_2"
MAX_ATTACH_PX = 22.0


def sha(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def disk(r):
    y, x = np.ogrid[-r:r + 1, -r:r + 1]
    return x * x + y * y <= r * r


def pose_set() -> dict:
    P = {}
    for a in (-10, -7.5, -5, -2.5, 2.5, 5, 7.5, 10):
        P[f"neck{a:+g}"] = {"neck": a}
    for a in (-15, -10, -5, 5, 10, 15):
        P[f"head{a:+g}"] = {"head": a}
    for n in (-10, -5, 5, 10):
        for h in (-15, -8, 8, 15):
            P[f"neck{n:+g}_head{h:+g}"] = {"neck": n, "head": h}
        for s in (-15, 15):
            P[f"neck{n:+g}_spine{s:+g}"] = {"neck": n, "spine": s}
        for c in (-20, 20):
            P[f"neck{n:+g}_chest{c:+g}"] = {"neck": n, "chest": c}
        for u in (-30, 30):
            P[f"neck{n:+g}_shoulder{u:+g}"] = {"neck": n, "upper_arm_near": u, "upper_arm_far": -u}
    P["neck-10_head+15_spine+15"] = {"neck": -10, "head": 15, "spine": 15}
    P["neck-10_head-15_spine-15"] = {"neck": -10, "head": -15, "spine": -15}
    return P


def jobs_for(sk, variants: list, tag: str) -> tuple:
    W = widths()
    jobs = []
    for jn in ("neck", "head"):          # rest references (sweep @0) needed by the audit
        for v in variants:
            jobs.append({"name": f"sw__{jn}@+0__{v}", "group": "sweep", "joint": jn, "angle": 0, "class": "PRODUCTION", "variant": v, "raw": {},
                         "parts": JOINTS[jn][1], "size": [JOINTS[jn][2]] * 2, "scale": 1.0, "center_char": joint_char(sk, {}, jn),
                         "roi_radius": round(0.6 * W[jn], 1), "passes": ["tex", "geo", "full"]})
    P = pose_set()
    for pn, deg in P.items():
        raw = {b: float(r) for b, r in sk.anat(deg).items()}
        for jn in ("neck", "head"):
            for v in variants:
                jobs.append({"name": f"{tag}__{pn}__{jn}__{v}", "group": "combo", "combo": f"{tag}:{pn}", "joint": jn, "class": "PRODUCTION",
                             "variant": v, "raw": raw, "deg": deg, "parts": JOINTS[jn][1], "size": [JOINTS[jn][2]] * 2, "scale": 1.0,
                             "center_char": joint_char(sk, raw, jn), "roi_radius": round(0.6 * W[jn], 1), "passes": ["tex", "geo", "full"]})
    return jobs, P


def gap_mask(rdir: Path, name: str, job: dict, roi_k: float = 1.5) -> np.ndarray:
    a = np.asarray(Image.open(rdir / f"{name}__tex.png").convert("RGBA"))[..., 3]
    H, W = a.shape
    r = job["roi_radius"] * roi_k
    yy, xx = np.mgrid[0:H, 0:W]
    roi = (xx + 0.5 - W / 2) ** 2 + (yy + 0.5 - H / 2) ** 2 <= r * r
    op = a > 0
    closed = ndimage.binary_closing(op, structure=disk(4)) | ndimage.binary_fill_holes(op)
    return (closed & ~op) & roi


def neck_field(variant_def: dict, sk, raw: dict):
    md = json.loads((ROOT / variant_def["mdef"].replace("res://", "")).read_text())["meshes"]["neck"]
    w = json.loads((ROOT / variant_def["weights"].replace("res://", "")).read_text())["meshes"]["neck"]["dense_weights"]
    bones = list(w)
    Wm = np.stack([np.array(w[b], float) for b in bones], 1)
    V = np.array(md["vertices_character_local"], float)
    mats = sk.skin_mats(raw)
    M = np.zeros((len(V), 3, 3))
    for k, b in enumerate(bones):
        M += Wm[:, k, None, None] * mats[b][None]
    X = np.einsum("nij,nj->ni", M, np.c_[V, np.ones(len(V))])[:, :2]
    return V, X, M, np.array(md["polygon_position_character"], float)


def analyse(a) -> int:
    sk = Skeleton(MD / "skeleton_definition.json")
    extra = json.loads(a.extra.read_text()) if a.extra else {}
    jobs, P = jobs_for(sk, [a.variant], a.tag)
    jp = ROOT / f"tests/deformation_refine/jobs/neck_{a.tag}_jobs.json"
    write(jp, [a.variant] if a.variant not in extra else [], jobs, extra_variants=extra)
    vdefs = json.loads(jp.read_text())["variants"]
    rdir = RES2 / f"neck_{a.tag}_render"
    secs, cache = render(jp, rdir, RES2 / f"godot_neck_{a.tag}.log")
    subprocess.run([sys.executable, str(HERE / "deformation_audit.py"), "--jobs", str(jp), "--render", str(rdir), "--out", str(RES2 / f"neck_{a.tag}_audit")], check=True)
    vdef = vdefs[a.variant]
    md0 = json.loads((ROOT / vdef["mdef"].replace("res://", "")).read_text())["meshes"]["neck"]
    tex_w, tex_h = int(md0["texture_width"]), int(md0["texture_height"])
    PADC = 60
    acc = np.zeros((tex_h + 2 * PADC, tex_w + 2 * PADC), np.int32)
    per_pose, unattributed = {}, 0
    for j in jobs:
        if j["group"] != "combo":
            continue
        g = gap_mask(rdir, j["name"], j)
        ys, xs = np.nonzero(g)
        if not len(xs):
            per_pose[j["name"]] = {"gap_px": 0}
            continue
        sz = np.array(j["size"], float)
        pos = np.floor(sz * 0.5 - np.array(j["center_char"]) * j["scale"])
        C = (np.c_[xs, ys] + 0.5 - pos) / j["scale"]
        V, X, M, ppos = neck_field(vdef, sk, j["raw"])
        d = np.linalg.norm(C[:, None] - X[None], axis=2)
        nn = d.argmin(1)
        dmin = d[np.arange(len(C)), nn]
        ok = dmin <= MAX_ATTACH_PX
        unattributed += int((~ok).sum())
        Minv = np.linalg.inv(M[nn[ok]])
        R = np.einsum("nij,nj->ni", Minv, np.c_[C[ok], np.ones(ok.sum())])[:, :2]
        T = np.floor(R - ppos).astype(int) + PADC
        inb = (T[:, 0] >= 0) & (T[:, 1] >= 0) & (T[:, 0] < acc.shape[1]) & (T[:, 1] < acc.shape[0])
        np.add.at(acc, (T[inb, 1], T[inb, 0]), 1)
        per_pose[j["name"]] = {"gap_px": int(g.sum()), "attributed_to_neck": int(ok.sum()), "unattributed": int((~ok).sum())}
    np.save(RES2 / f"neck_needed_{a.tag}.npy", acc)
    doc = {"tag": a.tag, "variant": a.variant, "poses": len(P), "canvas_source_origin": [float(md0["source_offset"][0]) - PADC, float(md0["source_offset"][1]) - PADC], "render_seconds": round(secs, 1), "render_cache": cache, "canvas_pad": PADC,
           "texture_size": [tex_w, tex_h], "needed_texture_px": int((acc > 0).sum()), "unattributed_gap_px": unattributed, "per_job": per_pose,
           "pose_set_deg": P}
    (RES2 / f"neck_analysis_{a.tag}.json").write_text(json.dumps(doc, indent=1))
    print("needed texture px", doc["needed_texture_px"], "unattributed", unattributed)
    return 0


def build(a) -> int:
    cdef3 = json.loads((MD / "character_definition_v3.json").read_text())
    P = {p["id"]: p for p in cdef3["parts"]}
    W, H = cdef3["source_image_size"]

    def place(pid):
        p = P[pid]
        im = np.asarray(Image.open(ROOT / p["texture_path"].replace("res://", "")).convert("RGBA"))
        can = np.zeros((H, W, 4), np.uint8)
        x, y = map(int, p["source_offset"])
        can[y:y + im.shape[0], x:x + im.shape[1]] = im
        return can, (x, y), im
    neck_can, (nx, ny), neck = place("neck")
    head_can, _, _ = place("head")
    torso_can, _, _ = place("torso")
    tags = a.from_analysis.split(",")
    docs = [json.loads((RES2 / f"neck_analysis_{t}.json").read_text()) for t in tags]
    PADC = 80
    # every analysis is stored in its own texture frame -> align all of them in source coordinates on one canvas
    acc = np.zeros((neck.shape[0] + 2 * PADC, neck.shape[1] + 2 * PADC), np.int32) if False else None
    h0, w0 = Image.open(ROOT / P["neck"]["texture_path"].replace("res://", "")).size[::-1]
    acc = np.zeros((h0 + 2 * PADC, w0 + 2 * PADC), np.int32)
    for t, d in zip(tags, docs):
        ai = np.load(RES2 / f"neck_needed_{t}.npy")
        org = d.get("canvas_source_origin") or [nx - d["canvas_pad"], ny - d["canvas_pad"]]
        dx, dy = int(org[0] - (nx - PADC)), int(org[1] - (ny - PADC))
        ys_, xs_ = np.nonzero(ai)
        ys_, xs_ = ys_ + dy, xs_ + dx
        ok_ = (ys_ >= 0) & (xs_ >= 0) & (ys_ < acc.shape[0]) & (xs_ < acc.shape[1])
        np.add.at(acc, (ys_[ok_], xs_[ok_]), ai[np.nonzero(ai)][ok_])
    h, w = neck.shape[:2]
    # work on the padded canvas in source coordinates: canvas (0,0) == source (nx - PADC, ny - PADC)
    sx0, sy0 = nx - PADC, ny - PADC
    ch, cw = acc.shape
    sl = (slice(max(sy0, 0), sy0 + ch), slice(max(sx0, 0), sx0 + cw))
    def crop(can):
        out = np.zeros((ch, cw, 4), np.uint8)
        out[: can[sl].shape[0], : can[sl].shape[1]] = can[sl]
        return out
    nk, hd, ts = crop(neck_can), crop(head_can), crop(torso_can)
    neck_op = nk[..., 3] > 0
    # TD-08: head / torso interiors are alpha 252-254 (not 255), so nothing can be hidden bit-exactly under them; a fill under
    # alpha >= hide_alpha shows through by at most (255 - hide_alpha)/255 -> measured in Godot and reported separately (NEEDS_REVIEW)
    hidden = (hd[..., 3] >= a.hide_alpha) | (ts[..., 3] >= a.hide_alpha)
    needed = acc > 0
    grow = ndimage.binary_dilation(needed, structure=disk(a.dilate))
    allowed_area = hidden | (grow & a.allow_visible_at_rest)   # EXPERIMENTAL (--allow-visible-at-rest): also fill needed px that are visible at rest
    fill = grow & allowed_area & ~neck_op
    # smooth inside the hidden area only, keep the parts touching the existing neck
    fill = (ndimage.binary_closing(fill, structure=disk(3)) | ndimage.binary_fill_holes(fill)) & allowed_area & ~neck_op
    lab, n = ndimage.label(fill)
    touch = ndimage.binary_dilation(neck_op, structure=np.ones((3, 3)))
    keep = [i for i in range(1, n + 1) if (touch & (lab == i)).any()]
    fill = np.isin(lab, keep)
    blocked = grow & ~hidden & ~neck_op           # needed but would be visible at rest -> cannot be added
    # colours: nearest original skin pixel
    rgb = nk[..., :3].astype(float)
    lum = rgb @ np.array([0.299, 0.587, 0.114])
    skin_px = (nk[..., 3] == 255) & (lum >= 110)
    _, (iy, ix) = ndimage.distance_transform_edt(~skin_px, return_indices=True)
    new = nk.copy()
    new[fill, :3] = rgb[iy[fill], ix[fill]].round().astype(np.uint8)
    new[fill, 3] = 255
    sm = ndimage.uniform_filter(new[..., :3].astype(float), size=(3, 3, 1))
    new[fill, :3] = sm[fill].round().astype(np.uint8)
    # tight canvas: union of old alpha + fill, never cutting the old texture
    alpha_union = (new[..., 3] > 0)
    ys, xs = np.nonzero(alpha_union)
    y0, y1 = min(ys.min(), PADC), max(ys.max() + 1, PADC + h)
    x0, x1 = min(xs.min(), PADC), max(xs.max() + 1, PADC + w)
    out = new[y0:y1, x0:x1]
    new_offset = [float(sx0 + x0), float(sy0 + y0)]
    # protection check: old pixels unchanged at the same source position
    ox, oy = PADC - x0, PADC - y0
    assert np.array_equal(out[oy:oy + h, ox:ox + w][neck[..., 3] > 0], neck[neck[..., 3] > 0]), "original neck pixel changed"
    assert not (out[oy:oy + h, ox:ox + w][..., 3][neck[..., 3] > 0] != neck[..., 3][neck[..., 3] > 0]).any()
    tdir = B / "parts_completed_v3"
    mdir = B / ("reconstruction_masks_v4/neck" if a.name == "neck_v3" else f"reconstruction_masks_v4/{a.name}")
    mdir.mkdir(parents=True, exist_ok=True)
    tp = tdir / f"{a.name}.png"
    Image.fromarray(out).save(tp)
    def save_mask(m, name):
        Image.fromarray((m[y0:y1, x0:x1] * 255).astype(np.uint8)).save(mdir / name)
    save_mask(fill, "reconstruction_mask.png")
    save_mask(neck_op, "original_pixel_protection_mask.png")
    save_mask(hidden & ~neck_op, "rest_hidden_region_mask.png")
    save_mask(needed, "pose_needed_mask.png")
    save_mask(blocked, "needed_but_visible_at_rest_mask.png")
    # character definition v4 (only the neck entry changes)
    cdef4 = json.loads(json.dumps(cdef3))
    origin = np.array(cdef3["character_origin"]["source"] if isinstance(cdef3["character_origin"], dict) and "source" in cdef3["character_origin"]
                      else [662.78158687646464, 1217.0], float)
    for p in cdef4["parts"]:
        if p["id"] == "neck":
            old = dict(p)
            p["texture_path"] = "res://" + str(tp.relative_to(ROOT))
            p["texture_sha256"] = sha(tp)
            p["source_offset"] = new_offset
            p["texture_size"] = [int(out.shape[1]), int(out.shape[0])]
            p["source_bounds"] = [new_offset[0], new_offset[1], new_offset[0] + out.shape[1], new_offset[1] + out.shape[0]]
            cb = [new_offset[0] - origin[0], new_offset[1] - origin[1]]
            p["character_bounds"] = [cb[0], cb[1], cb[0] + out.shape[1], cb[1] + out.shape[0]]
            if "transform" in p and "position" in p["transform"]:
                p["transform"]["position"] = cb
            p["reconstruction"] = {"module": "06.2B", "parent_texture": old["texture_path"], "parent_texture_sha256": old["texture_sha256"],
                                   "parent_source_offset": old["source_offset"], "added_px": int(fill.sum()),
                                   "masks": "res://" + str(mdir.relative_to(ROOT))}
    cdef4["definition_version"] = "4.0.0"
    cdef4["parent_definition"] = "character_definition_v3.json"
    cdef4.setdefault("generated_from", {})
    if isinstance(cdef4["generated_from"], dict):
        cdef4["generated_from"]["module06_2"] = "neck_v3 texture (pose-aware hidden coverage reconstruction, TD-24)"
    (MD / a.cdef_out).write_text(json.dumps(cdef4, indent=1, ensure_ascii=False))
    rep = {"module": "06.2B", "analyses": tags, "pose_count": sum(d["poses"] for d in docs),
           "original_texture": {"path": P["neck"]["texture_path"], "sha256": P["neck"]["texture_sha256"], "source_offset": P["neck"]["source_offset"], "size": [w, h]},
           "new_texture": {"path": "res://" + str(tp.relative_to(ROOT)), "sha256": sha(tp), "source_offset": new_offset, "size": [int(out.shape[1]), int(out.shape[0])]},
           "added_px": int(fill.sum()), "needed_px": int(needed.sum()), "needed_but_visible_at_rest_px": int((blocked & ~fill).sum()),
           "unattributed_gap_px": [d["unattributed_gap_px"] for d in docs],
           "original_pixels_preserved": True, "canvas_expanded": [int(out.shape[1]) != w or int(out.shape[0]) != h],
           "algorithm": {"mapping": "inverse LBS of the nearest deformed neck vertex (character space)", "max_attach_px": MAX_ATTACH_PX, "dilate_px": a.dilate,
                         "hidden_rule": f"head alpha >= {a.hide_alpha} or torso alpha >= {a.hide_alpha} (both drawn above the neck, z 8 / 7 vs 6); interiors are 252-254 (TD-08) -> not bit-exact",
                         "smoothing": "binary closing r=3 + hole fill inside the hidden mask; components touching the original neck only",
                         "colour": "nearest original skin pixel (alpha 255, lum >= 110) + 3x3 mean on new pixels", "outline_added": False},
           "masks": {k: "res://" + str((mdir / k).relative_to(ROOT)) for k in ("reconstruction_mask.png", "original_pixel_protection_mask.png",
                                                                               "rest_hidden_region_mask.png", "pose_needed_mask.png", "needed_but_visible_at_rest_mask.png")}}
    rep["experimental_visible_at_rest_fill"] = bool(a.allow_visible_at_rest)
    (RES2 / ("neck_reconstruction_report.json" if a.name == "neck_v3" else f"neck_reconstruction_report_{a.name}.json")).write_text(json.dumps(rep, indent=1))
    print(json.dumps({k: rep[k] for k in ("added_px", "needed_px", "needed_but_visible_at_rest_px", "new_texture")}))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    s1 = sub.add_parser("analyse")
    s1.add_argument("--variant", default="v12_w2")
    s1.add_argument("--extra", type=Path)
    s1.add_argument("--tag", default="iter0")
    s2 = sub.add_parser("build")
    s2.add_argument("--from-analysis", default="iter0")
    s2.add_argument("--dilate", type=int, default=2)
    s2.add_argument("--hide-alpha", type=int, default=252)
    s2.add_argument("--name", default="neck_v3")
    s2.add_argument("--cdef-out", default="character_definition_v4.json")
    s2.add_argument("--allow-visible-at-rest", action="store_true", help="EXPERIMENTAL: changes the rest pose")
    a = ap.parse_args()
    RES2.mkdir(parents=True, exist_ok=True)
    return analyse(a) if a.cmd == "analyse" else build(a)


if __name__ == "__main__":
    sys.exit(main())
