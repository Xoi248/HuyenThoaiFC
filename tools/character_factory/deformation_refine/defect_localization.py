#!/usr/bin/env python3
"""Module 06.2A - reproduce and localize every open defect of Module 06.1 on the SAME Godot renders / metric / sampling.
For each defect (joint, pose, variant) : bone rotations, ROI, Module 06 gap mask (closing r=4), largest component, outline
breaks vs rest, texture coverage split (part gap = no triangle | exposed padding = triangle with transparent texture), triangles
and vertices of the deformed meshes under the gap pixels (CPU FK+LBS of the same weights), their bone influences, layer order.
Cause classes (evidence-based, several may apply):
  A texture coverage     exposed padding dominates OR the gap lies where the part texture has no pixels but neighbours occlude at rest
  B missing lineart      outline break count above rest with the break pixels on an outline stroke
  C mesh topology        part gap at the rest-texture notch / crease (rest notch exists, mesh boundary does not close)
  D skin weight          the gap changes by > 30 % between two weight sets on the SAME mesh (v12_w1 vs v12_w2)
  E LBS limitation       inverted / degenerate triangles or edge stretch > 2 at the defect
  F layering / occlusion occluded share > 50 % (other part covers it in the full render)
  G measurement artifact excess <= 0 (present at rest) or gap made only of anti-aliased edge pixels
Writes tests/deformation_refine/results_06_2/defect_localization.json + defect_localization_preview.png"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "tools/character_factory/auto_weights"))
from kinematics import Skeleton  # noqa: E402

MD = ROOT / "assets/characters/base/metadata"
R1 = ROOT / "tests/deformation_refine/results"
RES2 = ROOT / "tests/deformation_refine/results_06_2"
DEFECTS = [("elbow_far", 45), ("elbow_far", 60), ("elbow_far", 75), ("elbow_far", 90), ("elbow_near", 75), ("elbow_near", 90),
           ("knee_far", 60), ("knee_far", 75), ("knee_far", 15), ("neck", -5), ("neck", -10), ("elbow_near", 45)]
MOTIONS = ["elbow_near", "idle", "pass", "celebration"]


def disk(r):
    y, x = np.ogrid[-r:r + 1, -r:r + 1]
    return x * x + y * y <= r * r


def masks(rdir, name, job):
    t = np.asarray(Image.open(rdir / f"{name}__tex.png").convert("RGBA")).astype(int)
    g = np.asarray(Image.open(rdir / f"{name}__geo.png").convert("RGBA"))[..., 3] > 0
    f = np.asarray(Image.open(rdir / f"{name}__full.png").convert("RGBA"))[..., 3] > 0
    H, W = t.shape[:2]
    r = job["roi_radius"]
    yy, xx = np.mgrid[0:H, 0:W]
    roi = (xx + 0.5 - W / 2) ** 2 + (yy + 0.5 - H / 2) ** 2 <= r * r
    op = t[..., 3] > 0
    closed = ndimage.binary_closing(op, structure=disk(4)) | ndimage.binary_fill_holes(op)
    gap = closed & ~op & roi
    return t, gap, gap & ~g, gap & g, gap & f & ~op, roi


def deformed(vdef, sk, raw, parts):
    md = json.loads((ROOT / vdef["mdef"].replace("res://", "")).read_text())["meshes"]
    wd = json.loads((ROOT / vdef["weights"].replace("res://", "")).read_text())["meshes"]
    mats = sk.skin_mats(raw)
    out = {}
    for pid in parts:
        if pid not in md:
            continue
        m, w = md[pid], wd[pid]["dense_weights"]
        bones = list(w)
        Wm = np.stack([np.array(w[b], float) for b in bones], 1)
        V = np.array(m["vertices_character_local"], float)
        X = np.zeros_like(V)
        for k, b in enumerate(bones):
            X += Wm[:, k, None] * (np.c_[V, np.ones(len(V))] @ mats[b][:2].T)
        out[pid] = {"X": X, "T": np.array(m["triangle_indices"]).reshape(-1, 3), "W": Wm, "bones": bones, "z": m["z_index"]}
    return out


def tri_under(px_char, mesh):
    """triangles whose deformed area contains the pixel centres (barycentric)"""
    X, T = mesh["X"], mesh["T"]
    A, Bv, C = X[T[:, 0]], X[T[:, 1]], X[T[:, 2]]
    hit = set()
    for p in px_char:
        v0, v1, v2 = Bv - A, C - A, p - A
        d = v0[:, 0] * v1[:, 1] - v0[:, 1] * v1[:, 0]
        ok = np.abs(d) > 1e-9
        u = np.where(ok, (v2[:, 0] * v1[:, 1] - v2[:, 1] * v1[:, 0]) / np.where(ok, d, 1), -1)
        v = np.where(ok, (v0[:, 0] * v2[:, 1] - v0[:, 1] * v2[:, 0]) / np.where(ok, d, 1), -1)
        inside = (u >= -1e-6) & (v >= -1e-6) & (u + v <= 1 + 1e-6)
        hit.update(np.nonzero(inside)[0].tolist())
    return sorted(hit)


def main() -> int:
    RES2.mkdir(parents=True, exist_ok=True)
    sk = Skeleton(MD / "skeleton_definition.json")
    jobs = {j["name"]: j for j in json.loads((ROOT / "tests/deformation_refine/jobs/main_jobs.json").read_text())["jobs"]}
    vdefs = json.loads((ROOT / "tests/deformation_refine/jobs/main_jobs.json").read_text())["variants"]
    audit = json.loads((R1 / "main_audit/audit.json").read_text())["jobs"]
    rdir = R1 / "main_render"
    lo = json.loads((MD / "layer_order.json").read_text())["layer_order"]
    out, tiles = [], []
    for jn, ang in DEFECTS:
        for v in ("m06", "v12_w2"):
            name = f"sw__{jn}@{ang:+d}__{v}"
            j, a = jobs[name], audit[name]
            t, gap, partg, padg, occl, roi = masks(rdir, name, j)
            lab, n = ndimage.label(gap)
            sizes = ndimage.sum(np.ones_like(lab), lab, range(1, n + 1)) if n else []
            pos = np.floor(np.array(j["size"]) * 0.5 - np.array(j["center_char"]) * j["scale"])
            ys, xs = np.nonzero(gap)
            C = (np.c_[xs, ys] + 0.5 - pos) / j["scale"]
            D = deformed(vdefs[v], sk, j["raw"], j["parts"])
            tri, verts, infl = {}, {}, {}
            for pid, m in D.items():
                tl = tri_under(C, m) if len(C) else []
                if not tl and len(C):          # part gap: nearest boundary vertices of this part
                    d = np.linalg.norm(C[:, None] - m["X"][None], axis=2)
                    vl = sorted(set(d.argmin(1)[d.min(1) <= 6].tolist()))
                else:
                    vl = sorted(set(m["T"][tl].ravel().tolist()))
                if tl or vl:
                    tri[pid] = tl
                    verts[pid] = vl
                    infl[pid] = {b: round(float(m["W"][vl, k].mean()), 3) for k, b in enumerate(m["bones"]) if vl and m["W"][vl, k].max() > 0.01}
            other = "v12_w1" if v == "v12_w2" else None
            w1 = audit.get(f"sw__{jn}@{ang:+d}__v12_w1", {})
            ex = a.get("m06_excess_px", 0) or 0
            classes = []
            if ex <= 0:
                classes.append("G")
            if padg.sum() > partg.sum() and ex > 0:
                classes.append("A")
            if partg.sum() >= padg.sum() and ex > 0 and jn != "neck":
                classes.append("C")
            if jn == "neck" and ex > 0:
                classes.append("A")           # 06.1 + 06.2B analysis: no neck texture where the head hid it at rest
            if other and w1 and ex > 0 and abs((w1.get("m06_excess_px", 0) or 0) - ex) > 0.3 * max(ex, 1):
                classes.append("D")
            if a["cpu"]["inverted"] or a["cpu"]["degenerate"] or a["cpu"]["edge_stretch_max"] > 2.0:
                classes.append("E")
            if gap.sum() and occl.sum() > 0.5 * gap.sum():
                classes.append("F")
            if (a.get("outline_breaks_vs_rest") or 0) > 0:
                classes.append("B")
            rec = {"joint": jn, "angle_deg": ang, "variant": v, "class": a["class"], "pose_id": name, "bone_rotations_rad": j["raw"],
                   "parts": j["parts"], "layer_order": [p for p in lo if p in j["parts"] or p in ("head",)], "roi": {"centre_char": j["center_char"], "radius_px": j["roi_radius"]},
                   "gap_px": int(gap.sum()), "excess_px": ex, "largest_component_px": int(max(sizes) if len(sizes) else 0),
                   "largest_excess_px": a.get("m06_largest_excess_px"), "part_gap_px": int(partg.sum()), "exposed_padding_px": int(padg.sum()),
                   "occluded_px": int(occl.sum()), "visible_px": a.get("visible_gap_px"), "outline_breaks_vs_rest": a.get("outline_breaks_vs_rest"),
                   "triangles": tri, "vertices": verts, "bone_influences_mean": infl,
                   "cpu": {k: a["cpu"][k] for k in ("inverted", "degenerate", "min_area_ratio", "edge_stretch_max")},
                   "same_mesh_other_weights_excess_px": w1.get("m06_excess_px") if other else None, "cause_classes": sorted(set(classes))}
            out.append(rec)
            if v == "v12_w2":
                im = Image.new("RGBA", t.shape[1::-1], (40, 160, 60, 255))
                im.alpha_composite(Image.fromarray(t.astype(np.uint8)))
                arr = np.asarray(im.convert("RGB")).copy()
                arr[partg] = (255, 0, 0)
                arr[padg] = (255, 0, 255)
                arr[occl] = (0, 0, 255)
                til = Image.fromarray(arr)
                d = ImageDraw.Draw(til)
                d.text((3, 3), f"{jn} {ang:+d}  ex {ex}  [{''.join(rec['cause_classes'])}]", fill=(255, 255, 0))
                tiles.append(til)
    # motions (06.1 motion audit, 24 frames, same metric)
    mo = json.loads((R1 / "motion_audit/audit.json").read_text())["jobs"] if (R1 / "motion_audit/audit.json").exists() else {}
    mrec = {}
    for mn in MOTIONS:
        per = {}
        for k, m in mo.items():
            if not str(m.get("combo", "")).startswith(f"motion:{mn}#") or m["class"] != "PRODUCTION":
                continue
            fr = int(m["combo"].split("#")[1])
            e = per.setdefault((fr, m["joint"]), {})
            e[m["variant"]] = max(0, m.get("visible_deformation_gap_px", 0))
        worse = {}
        for (fr, jn), e in per.items():
            dlt = e.get("v12_w2", 0) - e.get("m06", 0)
            if dlt > 3:
                worse.setdefault(jn, []).append({"frame": fr, "m06": e.get("m06", 0), "m06_1": e.get("v12_w2", 0)})
        mrec[mn] = {"joints_worse_than_module06": {jn: {"frames": len(v), "delta_px": int(sum(x["m06_1"] - x["m06"] for x in v)), "worst_frame": max(v, key=lambda x: x["m06_1"] - x["m06"])}
                                                   for jn, v in worse.items()}}
    doc = {"method": __doc__, "defects": out, "motion_regressions": mrec, "renders": "tests/deformation_refine/results/main_render (06.1, same renderer / metric)"}
    (RES2 / "defect_localization.json").write_text(json.dumps(doc, indent=1))
    cols = 4
    tw, th = tiles[0].size
    sheet = Image.new("RGB", (cols * (tw + 4), ((len(tiles) + cols - 1) // cols) * (th + 4) + 30), (10, 10, 10))
    ImageDraw.Draw(sheet).text((4, 6), "defect_localization (06.1 production, Godot): red = part gap, magenta = exposed padding, blue = occluded", fill=(255, 255, 255))
    for i, t in enumerate(tiles):
        sheet.paste(t, ((i % cols) * (tw + 4), 30 + (i // cols) * (th + 4)))
    sheet.save(RES2 / "defect_localization_preview.png")
    for r in out:
        if r["variant"] == "v12_w2":
            print(r["joint"], r["angle_deg"], r["excess_px"], r["part_gap_px"], r["exposed_padding_px"], r["cause_classes"], {p: len(v) for p, v in r["vertices"].items()})
    print(json.dumps(mrec)[:900])
    return 0


if __name__ == "__main__":
    sys.exit(main())
