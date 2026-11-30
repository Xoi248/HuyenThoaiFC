#!/usr/bin/env python3
"""Module 06 - measurements on the Godot renders (tests/auto_weights/results/render) and on the Godot vertex dump.
Python measures only; every image comes from Godot.
  seam gap      : on renders with ONLY the two joined parts visible, transparent px within R = 0.6 x joint width of the joint that are
                  enclosed holes or thin cracks (morphological closing r=4); reported as excess over the same
                  variant/parts at rest (the art has a few cracks of its own)
  recon / td21  : |render(rawn) - render(tinted)| > 8 -> visible reconstructed hip skin / visible old V2 cap outline
  geo           : Godot GPU silhouette (flat shader, meshes only) vs Python raster of the CPU-skinned triangles
  W21           : Godot bone transforms x bound weights (MeshDebugRenderer) vs Python FK + LBS
Writes tests/auto_weights/results/render_metrics.json"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from kinematics import Skeleton, skin  # noqa: E402

ROOT = HERE.parents[2]
MD = ROOT / "assets/characters/base/metadata"
RES = ROOT / "tests/auto_weights/results"
REN = RES / "render"
R_DISK = 75


def rgba(p):
    return np.asarray(Image.open(p).convert("RGBA")).astype(np.int32)


def disk(r):
    y, x = np.ogrid[-r:r + 1, -r:r + 1]
    return x * x + y * y <= r * r


def to_vp(view, pc):
    return np.array(view["origin_at"], float) + view["scale"] * np.array(pc, float)


def seam_gap(img, centre, r=R_DISK):
    r = int(round(r))
    op = img[..., 3] > 0
    H, W = op.shape
    yy, xx = np.mgrid[0:H, 0:W]
    roi = (xx + 0.5 - centre[0]) ** 2 + (yy + 0.5 - centre[1]) ** 2 <= r * r
    crack = ndimage.binary_closing(op, structure=disk(4)) & ~op
    holes = ndimage.binary_fill_holes(op) & ~op
    seam = (crack | holes) & roi
    lab, n = ndimage.label(seam)
    largest = int(ndimage.sum(np.ones_like(lab), lab, range(1, n + 1)).max()) if n else 0
    return {"gap_px": int(seam.sum()), "largest_gap_px": largest, "components": int(n)}, seam


def main() -> int:
    jobs = json.loads((ROOT / "tests/auto_weights/render_jobs.json").read_text())
    view = jobs["views"]["full"]
    by = {j["name"]: j for j in jobs["jobs"]}
    out = {"method": __doc__, "disk_radius_px": R_DISK, "seam": {}, "production_seam": {}, "tint": {}, "geo": {}, "w21": {}}
    # ---- seams in sweeps
    rest_cache = {}
    for name, j in by.items():
        if j["group"].startswith("seam_"):
            jn, var = j["joint"], j["variant"]
            c = to_vp(view, j["joint_char"])
            m, _ = seam_gap(rgba(REN / f"{name}.png"), c, j.get("seam_radius", R_DISK))
            key = f"{jn}|{var}"
            out["seam"].setdefault(key, {})[f"{j['anat_deg'][list(j['anat_deg'])[0]]:+d}"] = {**m, "class": j["class"]}
    for key, d in out["seam"].items():
        rest = d.get("+0") or d.get("0")
        for a, m in d.items():
            m["excess_over_rest_px"] = m["gap_px"] - rest["gap_px"]
            m["largest_excess_px"] = m["largest_gap_px"] - rest["largest_gap_px"]
    # ---- seams in production poses (reference = the same parts/variant in the 'rest' production pose)
    for name, j in by.items():
        if j["group"] == "production_seam":
            pose, jn, var = name.split("__")[1:4]
            c = to_vp(view, j["joint_char"])
            m, _ = seam_gap(rgba(REN / f"{name}.png"), c, j.get("seam_radius", R_DISK))
            out["production_seam"].setdefault(f"{jn}|{var}", {})[pose] = {**m, "class": j["class"]}
    for key, d in out["production_seam"].items():
        rest = d["rest"]
        for pose, m in d.items():
            m["excess_over_rest_px"] = m["gap_px"] - rest["gap_px"]
            m["largest_excess_px"] = m["largest_gap_px"] - rest["largest_gap_px"]
    # ---- tints
    for grp, pref in (("tint_hip", "tint"), ("tint_production", "ptint")):
        poses = sorted({n.split("__")[1] for n, j in by.items() if j["group"] == grp})
        for p in poses:
            rn = rgba(REN / f"{pref}__{p}__rawn.png")
            rec = {}
            for t in ("recon", "td21"):
                tt = rgba(REN / f"{pref}__{p}__{t}.png")
                d = np.abs(rn - tt)[..., :3].max(axis=2)
                rec[f"{t}_visible_px"] = int((d > 8).sum())
                rec[f"{t}_max_diff"] = int(d.max())
            rec["raw_vs_imported_texture_max_diff"] = int(np.abs(rn - rgba(REN / f"{('cmp' if pref == 'tint' else 'prod')}__{p}__optimized.png")).max()) if (REN / f"{('cmp' if pref == 'tint' else 'prod')}__{p}__optimized.png").exists() else None
            out["tint"][f"{grp}|{p}"] = {**rec, "class": by[f"{pref}__{p}__rawn"]["class"]}
    # ---- GPU vs CPU silhouette + W21
    sk = Skeleton(MD / "skeleton_definition.json")
    sw = json.loads((MD / "skin_weights_definition_v1.json").read_text())
    mdef = json.loads((MD / "mesh_definition_v1_1.json").read_text())
    geoms = {}
    for pid, m in mdef["meshes"].items():
        bones = list(sw["meshes"][pid]["dense_weights"])
        W = np.stack([np.array(sw["meshes"][pid]["dense_weights"][b]) for b in bones], 1)
        geoms[pid] = (np.array(m["vertices_character_local"], float), np.array(m["triangle_indices"], int).reshape(-1, 3), bones, W)
    for name, j in by.items():
        if j["group"] != "geo":
            continue
        mats = sk.skin_mats(j["raw"])
        H, Wd = view["size"][1], view["size"][0]
        cpu = Image.new("L", (Wd, H), 0)
        dr = ImageDraw.Draw(cpu)
        for pid, (V, T, bones, W) in geoms.items():
            X = to_vp(view, skin(V, bones, W, mats))
            for t in T:
                dr.polygon([tuple(X[i]) for i in t], fill=255)
        cm = np.asarray(cpu) > 127
        gm = rgba(REN / f"{name}.png")[..., 3] > 127
        inter, uni = (cm & gm).sum(), (cm | gm).sum()
        out["geo"][name] = {"iou": round(float(inter / uni), 6), "xor_px": int((cm ^ gm).sum()), "gpu_px": int(gm.sum()), "cpu_px": int(cm.sum()),
                            "note": "xor = anti-aliasing / rasterisation-rule differences along the outline (1 px band)"}
    dump_p = RES / "w21_godot_vertices.json"
    if dump_p.exists():
        dump = json.loads(dump_p.read_text())
        worst = 0.0
        per = {}
        for k, raw in jobs["w21_poses"].items():
            mats = sk.skin_mats(raw)
            e = 0.0
            for pid, (V, T, bones, W) in geoms.items():
                X = skin(V, bones, W, mats)
                G = np.array(dump[k][pid])
                e = max(e, float(np.abs(X - G).max()))
            per[k] = round(e, 6)
            worst = max(worst, e)
        out["w21"] = {"poses": len(per), "max_vertex_error_px": round(worst, 6), "per_pose": per,
                      "note": "Godot: Bone2D global transforms x rest^-1 x bound Polygon2D weights (float32); Python: own FK from skeleton_definition + LBS (float64)"}
    (RES / "render_metrics.json").write_text(json.dumps(out, indent=1))
    # console summary
    def worst_excess(d, cls="PRODUCTION"):
        return max((m["excess_over_rest_px"] for m in d.values() if m["class"] == cls), default=0)
    for key in sorted(out["seam"]):
        print("seam", key, "prod max excess", worst_excess(out["seam"][key]), "stress", worst_excess(out["seam"][key], "STRESS"))
    print("production seam", {k: max(m["excess_over_rest_px"] for m in d.values()) for k, d in out["production_seam"].items()})
    print("tint", {k: (v["recon_visible_px"], v["td21_visible_px"]) for k, v in out["tint"].items() if v["recon_visible_px"] or v["td21_visible_px"]})
    print("geo", out["geo"], "w21", out["w21"].get("max_vertex_error_px"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
