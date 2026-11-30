#!/usr/bin/env python3
"""Module 06.1 - deformation audit on Godot renders (refine_render.gd) + CPU geometry of the same weights.

Per job (joint, pose, variant), inside the ROI disk (0.6 x joint width around the joint, as in Module 06):
  m06_gap_px / m06_largest_px  : Module 06 seam metric (transparent px that are enclosed or in a crack of width <= 8 px,
                                 closing r=4) on the 'tex' pass  -> reproduces render_metrics.json of Module 06
  classification of every transparent pixel (alpha == 0) of the 'tex' pass, using the 'geo' (mesh coverage) and
  'full' (all parts) passes:
    1 part_gap        : not covered by any mesh triangle but inside the closed silhouette -> real gap between parts
    2 inner_pad_gap   : covered by a mesh triangle whose texture is transparent (exposed padding) inside the closed
                        silhouette -> the inner-joint pocket (TD-22)
    3 silhouette      : outside the closed silhouette -> valid transparent area of the silhouette
    5 antialias_px    : 0 < alpha < 255 (counted, not a defect)
    6 occluded        : (1|2) pixels covered by another part in the 'full' pass -> not visible in the game
    7 present_at_rest : the same class area at the joint's rest pose (texture/topology, not deformation)
    8 deformation     : excess of (1|2) over rest -> caused by mesh / weights
  outline_breaks     : extra connected components of the dark outline (lum < 70, alpha > 200) vs rest (4: broken / pointed outline)
  CPU (same weights, Python FK+LBS): inverted, degenerate (< 1 % area), min area ratio, max edge stretch, max texture
  anisotropy (sigma_max / sigma_min), max boundary turning-angle change in the ROI (curvature / kinks), joint row width ratio,
  cross-part overlap (px) of the measured parts vs rest.
Writes <out>/audit.json (per job) and <out>/joint_metrics.json (per joint / angle)."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "tools/character_factory/auto_weights"))
from kinematics import Skeleton, skin  # noqa: E402

MD = ROOT / "assets/characters/base/metadata"
PART_MESHES = {"arm_near", "arm_far", "leg_near", "leg_far", "pelvis", "torso", "neck"}


def rgba(p):
    return np.asarray(Image.open(p).convert("RGBA")).astype(np.int32)


def disk(r):
    y, x = np.ogrid[-r:r + 1, -r:r + 1]
    return x * x + y * y <= r * r


def load_variant(vdef: dict) -> dict:
    """mesh geometry + dense weights (CPU) of a variant"""
    mdef = json.loads((ROOT / vdef["mdef"].replace("res://", "")).read_text())
    out = {"mdef": mdef, "meshes": {}, "corrective": json.loads((ROOT / vdef["corrective"].replace("res://", "")).read_text()) if vdef.get("corrective") else None}
    w = json.loads((ROOT / vdef["weights"].replace("res://", "")).read_text()) if vdef.get("weights") else None
    if w is None and vdef.get("mode") == "mesh_smoke_hip_coordinated":
        sys.path.insert(0, str(ROOT / "tools/character_factory/auto_weights"))
        import baselines
        smoke = json.loads((MD / "mesh_smoke_test_weights_v1_1.json").read_text())
        tmp = baselines.temporary(mdef, smoke)
    for pid, m in mdef["meshes"].items():
        V = np.array(m["vertices_character_local"], float)
        T = np.array(m["triangle_indices"], int).reshape(-1, 3)
        if w is not None:
            bones = list(w["meshes"][pid]["dense_weights"])
            Wm = np.stack([np.array(w["meshes"][pid]["dense_weights"][b], float) for b in bones], 1)
        else:
            bones, Wm = tmp[pid]
        nb = m["boundary_vertex_count"]
        out["meshes"][pid] = {"V": V, "T": T, "bones": bones, "W": Wm, "nb": nb,
                              "tags": [t if isinstance(t, str) else "|".join(t) for t in m["vertex_tags"]]}
    return out


def cpu_metrics(var: dict, sk: Skeleton, raw: dict, parts: list, centre: np.ndarray, r: float, joint: str) -> dict:
    mats = sk.skin_mats(raw)
    res = {"inverted": 0, "degenerate": 0, "min_area_ratio": 9.0, "edge_stretch_max": 0.0, "anisotropy_max": 1.0, "boundary_turn_change_deg": 0.0,
           "joint_width_ratio": None, "overlap_px": 0}
    masks = []
    for pid in parts:
        if pid not in PART_MESHES:
            continue
        g = var["meshes"][pid]
        Vd = g["V"]
        if var.get("corrective") and pid in var["corrective"]["meshes"]:
            import corrective as _corr
            Vd = g["V"] + _corr.offsets({"joints": var["corrective"]["joints"], "meshes": {pid: var["corrective"]["meshes"][pid]}}, {pid: g["V"]}, raw)[pid]
        X = skin(Vd, g["bones"], g["W"], mats)
        V, T = g["V"], g["T"]
        a0 = 0.5 * ((V[T[:, 1]] - V[T[:, 0]])[:, 0] * (V[T[:, 2]] - V[T[:, 0]])[:, 1] - (V[T[:, 1]] - V[T[:, 0]])[:, 1] * (V[T[:, 2]] - V[T[:, 0]])[:, 0])
        a1 = 0.5 * ((X[T[:, 1]] - X[T[:, 0]])[:, 0] * (X[T[:, 2]] - X[T[:, 0]])[:, 1] - (X[T[:, 1]] - X[T[:, 0]])[:, 1] * (X[T[:, 2]] - X[T[:, 0]])[:, 0])
        cen = V[T].mean(1)
        sel = np.linalg.norm(cen - centre_rest(sk, joint), axis=1) <= r * 1.6
        ratio = a1 / a0
        if sel.any():
            res["inverted"] += int((ratio[sel] <= 0).sum())
            res["degenerate"] += int(((ratio[sel] > 0) & (ratio[sel] < 0.01)).sum())
            res["min_area_ratio"] = min(res["min_area_ratio"], float(ratio[sel].min()))
            D0 = np.stack([V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]]], 2)
            D1 = np.stack([X[T[:, 1]] - X[T[:, 0]], X[T[:, 2]] - X[T[:, 0]]], 2)
            F = D1[sel] @ np.linalg.inv(D0[sel])
            s = np.linalg.svd(F, compute_uv=False)
            res["anisotropy_max"] = max(res["anisotropy_max"], float((s[:, 0] / np.maximum(s[:, 1], 1e-9)).max()))
            e = [(0, 1), (1, 2), (2, 0)]
            for i, j in e:
                l0 = np.linalg.norm(V[T[sel, i]] - V[T[sel, j]], axis=1)
                l1 = np.linalg.norm(X[T[sel, i]] - X[T[sel, j]], axis=1)
                res["edge_stretch_max"] = max(res["edge_stretch_max"], float((l1 / l0).max()))
        # boundary turning-angle change (kinks) in the ROI
        nb = g["nb"]
        idx = np.arange(nb)
        def turn(P):
            a = P[np.roll(idx, 1)] - P[idx]
            b = P[np.roll(idx, -1)] - P[idx]
            return np.degrees(np.arctan2(a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0], (a * b).sum(1)))
        tr = np.abs(((turn(X[:nb]) - turn(V[:nb])) + 180) % 360 - 180)
        bsel = np.linalg.norm(V[:nb] - centre_rest(sk, joint), axis=1) <= r * 1.6
        if bsel.any():
            res["boundary_turn_change_deg"] = max(res["boundary_turn_change_deg"], float(tr[bsel].max()))
        rows = {}
        for i, t in enumerate(g["tags"]):
            for tg in t.split("|"):
                if tg.startswith(joint + ":row") or (joint in ("neck",) and tg.startswith("neck_torso:row")):
                    rows.setdefault(tg, []).append(i)
        ratios = []
        for ids in rows.values():
            if len(ids) >= 2:
                d0 = np.max(np.linalg.norm(V[ids][:, None] - V[ids][None], axis=2))
                d1 = np.max(np.linalg.norm(X[ids][:, None] - X[ids][None], axis=2))
                ratios.append(d1 / d0)
        if ratios:
            res["joint_width_ratio"] = [round(min(ratios), 4), round(max(ratios), 4)]
        masks.append((pid, X, T))
    # cross-part overlap (CPU raster, 1 px) inside the ROI
    if len(masks) >= 2:
        size = int(2 * r + 4)
        off = centre - size / 2
        rast = []
        for pid, X, T in masks:
            im = Image.new("L", (size, size), 0)
            d = ImageDraw.Draw(im)
            for t in T:
                d.polygon([tuple(X[i] - off) for i in t], fill=255)
            rast.append(np.asarray(im) > 0)
        ov = np.zeros((size, size), int)
        for m in rast:
            ov += m
        res["overlap_px"] = int((ov >= 2).sum())
    res["min_area_ratio"] = round(res["min_area_ratio"], 4)
    res["edge_stretch_max"] = round(res["edge_stretch_max"], 4)
    res["anisotropy_max"] = round(res["anisotropy_max"], 3)
    res["boundary_turn_change_deg"] = round(res["boundary_turn_change_deg"], 2)
    return res


_REST = {}


def centre_rest(sk, joint):
    if joint not in _REST:
        from jobs_06_1 import JOINTS
        g = sk.globals({})[JOINTS[joint][0]]
        _REST[joint] = np.array([g[0, 2], g[1, 2]])
    return _REST[joint]


def image_metrics(rdir: Path, name: str, job: dict) -> dict:
    tex = rgba(rdir / f"{name}__tex.png")
    geo = rgba(rdir / f"{name}__geo.png")
    full = rgba(rdir / f"{name}__full.png")
    H, W = tex.shape[:2]
    c = np.array([W / 2, H / 2])
    r = int(round(job["roi_radius"]))
    yy, xx = np.mgrid[0:H, 0:W]
    roi = (xx + 0.5 - c[0]) ** 2 + (yy + 0.5 - c[1]) ** 2 <= r * r
    a = tex[..., 3]
    op = a > 0
    closed = ndimage.binary_closing(op, structure=disk(4)) | ndimage.binary_fill_holes(op)
    m06 = (closed & ~op) & roi                                     # == Module 06 seam metric
    lab, n = ndimage.label(m06)
    largest = int(ndimage.sum(np.ones_like(lab), lab, range(1, n + 1)).max()) if n else 0
    cov = geo[..., 3] > 0
    trans = (a == 0) & roi
    inside = closed & trans
    part_gap = inside & ~cov
    pad_gap = inside & cov
    occl = (part_gap | pad_gap) & (full[..., 3] > 0) & ~op
    # in 'full', pixels of the measured parts are identical; other parts covering a transparent pixel -> occluded
    vis_gap = (part_gap | pad_gap) & ~occl
    def comp(mk):
        lb, k = ndimage.label(mk)
        return int(ndimage.sum(np.ones_like(lb), lb, range(1, k + 1)).max()) if k else 0
    lum = tex[..., :3] @ np.array([0.299, 0.587, 0.114])
    outline = (lum < 70) & (a > 200) & roi
    ol, on = ndimage.label(outline, structure=np.ones((3, 3)))
    return {"m06_gap_px": int(m06.sum()), "m06_largest_px": largest, "part_gap_px": int(part_gap.sum()), "part_gap_largest_px": comp(part_gap),
            "inner_pad_gap_px": int(pad_gap.sum()), "inner_pad_gap_largest_px": comp(pad_gap), "silhouette_transparent_px": int((trans & ~closed).sum()),
            "antialias_px": int(((a > 0) & (a < 255) & roi).sum()), "occluded_gap_px": int(occl.sum()), "visible_gap_px": int(vis_gap.sum()),
            "visible_gap_largest_px": comp(vis_gap), "outline_components": int(on)}


def tint_metrics(rdir, name):
    rn = rgba(rdir / f"{name}__rawn.png")
    out = {}
    for t in ("recon", "td21"):
        d = np.abs(rn - rgba(rdir / f"{name}__{t}.png"))[..., :3].max(axis=2)
        out[f"{t}_visible_px"] = int((d > 8).sum())
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--jobs", type=Path, required=True)
    ap.add_argument("--render", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    doc = json.loads(a.jobs.read_text())
    sk = Skeleton(MD / "skeleton_definition.json")
    vars_ = {k: load_variant(v) for k, v in doc["variants"].items()}
    res = {}
    for j in doc["jobs"]:
        if j.get("type") == "rest1254" or j["group"] not in ("sweep", "combo"):
            continue
        m = image_metrics(a.render, j["name"], j)
        if "rawn" in j.get("passes", []):
            m.update(tint_metrics(a.render, j["name"]))
        m["cpu"] = cpu_metrics(vars_[j["variant"]], sk, j["raw"], j["parts"], np.array(j["center_char"]), j["roi_radius"], j["joint"])
        res[j["name"]] = {k: j[k] for k in ("group", "joint", "variant", "class") if k in j} | {"angle": j.get("angle"), "combo": j.get("combo")} | m
    # rest-relative values (rest = sweep @0 of the same joint / variant)
    for k, m in res.items():
        ref = res.get(f"sw__{m['joint']}@+0__{m['variant']}")
        if ref:
            for f in ("m06_gap_px", "m06_largest_px", "part_gap_px", "inner_pad_gap_px", "visible_gap_px", "visible_gap_largest_px", "outline_components"):
                m[f + "_rest"] = ref[f]
            m["m06_excess_px"] = m["m06_gap_px"] - ref["m06_gap_px"]
            m["m06_largest_excess_px"] = m["m06_largest_px"] - ref["m06_largest_px"]
            m["deformation_gap_px"] = (m["part_gap_px"] + m["inner_pad_gap_px"]) - (ref["part_gap_px"] + ref["inner_pad_gap_px"])
            m["visible_deformation_gap_px"] = m["visible_gap_px"] - ref["visible_gap_px"]
            m["outline_breaks_vs_rest"] = m["outline_components"] - ref["outline_components"]
            m["overlap_change_px"] = m["cpu"]["overlap_px"] - ref["cpu"]["overlap_px"]
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "audit.json").write_text(json.dumps({"method": __doc__, "jobs": res}, indent=1))
    jm = {}
    for k, m in res.items():
        if m["group"] != "sweep":
            continue
        jm.setdefault(f"{m['joint']}|{m['variant']}", {})[f"{m['angle']:+d}"] = {kk: m.get(kk) for kk in (
            "class", "m06_excess_px", "m06_largest_excess_px", "m06_gap_px", "m06_largest_px", "part_gap_px", "inner_pad_gap_px", "inner_pad_gap_largest_px",
            "visible_gap_px", "visible_deformation_gap_px", "occluded_gap_px", "outline_breaks_vs_rest", "overlap_change_px", "recon_visible_px", "td21_visible_px")} | {"cpu": m["cpu"]}
    (a.out / "joint_metrics.json").write_text(json.dumps(jm, indent=1))
    print(len(res), "jobs measured")
    return 0


if __name__ == "__main__":
    sys.path.insert(0, str(HERE))
    sys.exit(main())
