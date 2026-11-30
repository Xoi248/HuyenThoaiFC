#!/usr/bin/env python3
"""Compare Godot renders of Module 05 (tests/auto_mesh/render_validation.gd). Python only measures.
M24 full rest vs Module 04 skeleton_idle_render.png | M23 per-part mesh vs rigid | M20 single-bone mesh vs rigid under a
rotated bone | M21/M22 two-bone: Godot flat-geometry render vs pixel-centre rasterisation of the CPU-skinned
triangles (binding/double-transform check) + evidence that the TEXTURE bends + triangle inversions."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "character_assembly"))
import validate_render as vr  # noqa: E402

PARTS = ["neck", "torso", "arm_near", "arm_far", "pelvis", "leg_near", "leg_far"]


def rgba(p: Path) -> np.ndarray:
    return np.asarray(Image.open(p).convert("RGBA")).astype(np.int32)


def pair_metrics(a: np.ndarray, b: np.ndarray) -> dict:
    d = np.abs(a - b)
    ma, mb = a[..., 3] > 0, b[..., 3] > 0
    sa, sb = a[..., 3] >= 128, b[..., 3] >= 128
    union = int((sa | sb).sum())
    return {"identical": bool((d == 0).all()), "changed_px": int((d.max(axis=2) > 0).sum()), "changed_px_gt2": int((d.max(axis=2) > 2).sum()),
            "max_channel_diff": int(d.max()), "alpha_mae": float(d[..., 3].mean()),
            "missing_px_vs_reference": int((mb & ~ma).sum()), "extra_px_vs_reference": int((ma & ~mb).sum()),
            "silhouette_iou": float((sa & sb).sum() / union) if union else 1.0}


def raster_triangles(V: np.ndarray, T: np.ndarray, size) -> np.ndarray:
    W, H = size
    out = np.zeros((H, W), bool)
    for t in T:
        p = V[t]
        x0, x1 = int(np.floor(p[:, 0].min())), int(np.ceil(p[:, 0].max()))
        y0, y1 = int(np.floor(p[:, 1].min())), int(np.ceil(p[:, 1].max()))
        x0, y0, x1, y1 = max(x0, 0), max(y0, 0), min(x1, W), min(y1, H)
        if x1 <= x0 or y1 <= y0:
            continue
        yy, xx = np.mgrid[y0:y1, x0:x1]
        px, py = xx + 0.5, yy + 0.5
        a, b, c = p
        d = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
        if abs(d) < 1e-12:
            continue
        l1 = ((b[1] - c[1]) * (px - c[0]) + (c[0] - b[0]) * (py - c[1])) / d
        l2 = ((c[1] - a[1]) * (px - c[0]) + (a[0] - c[0]) * (py - c[1])) / d
        l3 = 1 - l1 - l2
        out[y0:y1, x0:x1] |= (l1 >= 0) & (l2 >= 0) & (l3 >= 0)
    return out


def inversions(V: np.ndarray, V0: np.ndarray, T: np.ndarray) -> int:
    def s(Q):
        a, b, c = Q[T[:, 0]], Q[T[:, 1]], Q[T[:, 2]]
        return (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])
    return int((np.sign(s(V)) != np.sign(s(V0))).sum())


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--render", type=Path, default=Path("tests/auto_mesh/results/render"))
    ap.add_argument("--baseline", type=Path, default=Path("tests/auto_mesh/results/baseline_module04/skeleton_idle_render.png"))
    ap.add_argument("--out", type=Path, default=Path("tests/auto_mesh/results"))
    a = ap.parse_args()
    R = a.render
    rep: dict = {}
    if not (R / "mesh_rest_render.png").is_file():
        rep = {"status": "NOT_TESTED", "reason": "Godot renders missing"}
        (a.out / "mesh_render_validation.json").write_text(json.dumps(rep, indent=2))
        print(json.dumps(rep))
        return 2
    # ---- M24
    mesh, base = rgba(R / "mesh_rest_render.png").astype(float), rgba(a.baseline).astype(float)
    full = vr.compare(mesh, base)
    full["pair"] = pair_metrics(mesh.astype(np.int32), base.astype(np.int32))
    full["static_mode_identical_to_bound_mode"] = pair_metrics(rgba(R / "mesh_rest_render_static_mode.png"), mesh.astype(np.int32))["identical"]
    m24_ok = full["position"]["best_shift_px"] == [0, 0] and full["silhouette"]["iou"] >= 0.9999 and full["ground_contact"]["lowest_row_diff"] == 0 \
        and full["pair"]["missing_px_vs_reference"] == 0 and full["opaque"]["max_abs"] <= 3
    rep["M24"] = {"status": "PASS" if m24_ok else "FAIL", "metrics": full}
    h, w = base.shape[:2]
    bg = vr.checker(h, w)
    l, r = vr.over(base, bg, True), vr.over(mesh, bg, True)
    Image.fromarray(np.concatenate([l, np.full((h, 12, 3), 255.0), r], 1).astype(np.uint8)).save(a.out / "mesh_vs_module04_comparison.png")
    diff = np.clip(np.abs(r - l).max(axis=2) * 8, 0, 255)
    img = np.dstack([diff, diff, diff])
    img[(mesh[..., 3] >= 128) ^ (base[..., 3] >= 128)] = [255, 0, 0]
    Image.fromarray(img.astype(np.uint8)).save(a.out / "mesh_rest_difference.png")
    # ---- M23 per part
    per = {}
    ok23 = True
    for pid in PARTS:
        m = pair_metrics(rgba(R / f"part_mesh_{pid}.png"), rgba(R / f"part_rigid_{pid}.png"))
        m["status"] = "PASS" if m["missing_px_vs_reference"] == 0 and m["silhouette_iou"] >= 0.9999 and m["changed_px_gt2"] <= 10 else "FAIL"
        ok23 = ok23 and m["status"] == "PASS"
        per[pid] = m
    rep["M23"] = {"status": "PASS" if ok23 else "FAIL", "parts": per}
    # ---- M20
    m20 = {}
    ok20 = True
    for pid in PARTS:
        m = pair_metrics(rgba(R / f"m20_{pid}_mesh.png"), rgba(R / f"m20_{pid}_rigid.png"))
        m["status"] = "PASS" if m["silhouette_iou"] >= 0.995 and m["missing_px_vs_reference"] <= 0.002 * max(1, int((rgba(R / f"m20_{pid}_rigid.png")[..., 3] > 0).sum())) else "FAIL"
        ok20 = ok20 and m["status"] == "PASS"
        m20[pid] = m
    rep["M20"] = {"status": "PASS" if ok20 else "FAIL", "note": "rotated rigid bone; mesh bound 100% to the same bone vs the rigid Sprite2D. Rotated sampling of a Polygon2D and a Sprite2D are not bit-identical; tolerance IoU >= 0.995", "parts": m20}
    # ---- M21 / M22
    sk = json.loads((R / "m2x_cpu_skinning.json").read_text())
    cases = {}
    for key, c in sk["cases"].items():
        pid, ang = key.rsplit("_", 1)
        T = np.array(sk["triangles"][pid], int).reshape(-1, 3)
        V = np.array(c["vertices_viewport"], float)
        V0 = np.array(sk["cases"][f"{pid}_00"]["vertices_viewport"], float)
        geo = rgba(R / f"m2x_{pid}_{ang}_geo.png")[..., 3] > 0
        ras = raster_triangles(V, T, (geo.shape[1], geo.shape[0]))
        union = int((geo | ras).sum())
        tex = rgba(R / f"m2x_{pid}_{ang}_tex.png")
        tex0 = rgba(R / f"m2x_{pid}_00_tex.png")
        vis, vis0 = tex[..., 3] > 0, tex0[..., 3] > 0
        cases[key] = {"angle": int(ang), "gpu_vs_cpu_geometry_iou": float((geo & ras).sum() / union) if union else 1.0,
                      "gpu_only_px": int((geo & ~ras).sum()), "cpu_only_px": int((ras & ~geo).sum()),
                      "texture_px": int(vis.sum()), "texture_px_ratio_vs_rest": float(vis.sum() / max(vis0.sum(), 1)),
                      "changed_px_vs_rest": int((np.abs(tex - tex0).max(axis=2) > 8).sum()),
                      "inverted_triangles": inversions(V, V0, T), "end_joint_viewport": c["wrist_or_ankle"]}
    def grp(prefix: str):
        sel = {k: v for k, v in cases.items() if k.startswith(prefix)}
        geo_ok = all(v["gpu_vs_cpu_geometry_iou"] >= 0.997 for v in sel.values())
        bends = all(v["changed_px_vs_rest"] > 500 for v in sel.values() if v["angle"] >= 30)
        no_loss = all(0.75 <= v["texture_px_ratio_vs_rest"] <= 1.25 for v in sel.values() if v["angle"] <= 60)
        inv = {v["angle"]: v["inverted_triangles"] for v in sel.values()}
        return {"status": "PASS" if geo_ok and bends and no_loss and inv.get(0, 1) == 0 else "FAIL",
                "gpu_matches_cpu_skinning": geo_ok, "texture_bends": bends, "no_duplication_or_loss_up_to_60deg": no_loss,
                "inverted_triangles_by_angle": inv, "cases": sel}
    rep["M21"] = grp("arm_near")
    rep["M22"] = grp("leg_near")
    rep["far_side_smoke"] = {"arm_far": grp("arm_far"), "leg_far": grp("leg_far")}
    rep["status"] = "PASS" if all(rep[k]["status"] == "PASS" for k in ("M20", "M21", "M22", "M23", "M24")) else "FAIL"
    (a.out / "mesh_render_validation.json").write_text(json.dumps(rep, indent=1, default=lambda x: x.item() if hasattr(x, "item") else str(x)))
    print("M24", rep["M24"]["status"], {k: full["pair"][k] for k in ("identical", "changed_px", "changed_px_gt2", "max_channel_diff", "missing_px_vs_reference", "silhouette_iou")},
          "shift", full["position"]["best_shift_px"], "ground", full["ground_contact"]["lowest_row_diff"])
    print("M23", rep["M23"]["status"], {p: (v["identical"], v["changed_px"], v["changed_px_gt2"], v["missing_px_vs_reference"], round(v["silhouette_iou"], 5)) for p, v in per.items()})
    print("M20", rep["M20"]["status"], {p: (v["changed_px_gt2"], v["missing_px_vs_reference"], round(v["silhouette_iou"], 4)) for p, v in m20.items()})
    for k in ("M21", "M22"):
        print(k, rep[k]["status"], "geo", rep[k]["gpu_matches_cpu_skinning"], "bends", rep[k]["texture_bends"], "noloss", rep[k]["no_duplication_or_loss_up_to_60deg"],
              "inv", rep[k]["inverted_triangles_by_angle"], [round(v["gpu_vs_cpu_geometry_iou"], 4) for v in rep[k]["cases"].values()])
    return 0 if rep["status"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
