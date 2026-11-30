"""Module 02.1 — per-joint parameter search (test pivot + cap geometry).

Objective (lower is better), evaluated on alpha masks in the real layer composite:
    J = w_gap   * sum(gap px over regular angles)
      + w_stress* sum(gap px over stress angles, e.g. +-45 deg)
      + w_prot  * sum(protrusion px: reconstructed pixels visible OUTSIDE the joint envelope)
      + w_area  * reconstructed area
      + w_dev   * (|pivot - anatomical prior| / limb width)^2
Idle deviation is not a free term: reconstructed pixels can only exist under occluders, so the Idle
composite is protected by construction (verified separately). Gap counts use gap_metrics v2 with the ROI
fixed at the prior pivot, so different candidate pivots are compared on the same region.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import cv2
import numpy as np
from scipy import ndimage as ndi

import adaptive_geometry as ag
from common import LOG, Module01, joint_mask, unit
from gap_metrics import JointGapEvaluator
from joint_analysis import analyse, part_axis
from overlap_generator import allowed_region


@dataclass
class JointCtx:
    name: str
    jc: dict[str, Any]
    part: str
    W: float
    a_in: np.ndarray
    n: np.ndarray
    prior: np.ndarray
    base: np.ndarray
    allowed: np.ndarray
    orig: np.ndarray
    ev: JointGapEvaluator
    geo: dict[str, Any] = field(default_factory=dict)


def build_ctx(m01: Module01, cfg: dict[str, Any], cls_map, name: str, v1_new: dict[str, np.ndarray]) -> JointCtx:
    jc = cfg["joints_v2"][name]
    geo = analyse(m01, jc)
    W = m01.px(jc["limb_width_px"])
    if jc.get("axis_into_occluder") == "up_arm":
        a_in = -part_axis(m01, jc["limb_part"])
    elif isinstance(jc.get("axis_into_occluder"), list):
        a_in = unit(jc["axis_into_occluder"])
    else:
        a_in = np.array(geo["axis_into_occluder"])
    n = np.array([-a_in[1], a_in[0]])
    if "prior_override_norm" in jc:
        prior = m01.npx(jc["prior_override_norm"])
    else:
        c = np.array(geo["boundary_centroid"])
        prior = c + jc["prior_along"] * W * a_in + jc.get("prior_lateral", 0.0) * W * n
    geo.update({"axis_into_occluder": a_in.round(4).tolist(), "prior_pivot": prior.round(1).tolist()})
    part = jc["part"]
    allowed = allowed_region(m01, part, jc["occluders"], cfg["global"]["occluder_min_alpha"])
    jm = joint_mask(m01, jc["joint"])
    d = ndi.distance_transform_edt(~jm)
    base = v1_new[part] & (d <= jc["base_max_dist_ratio"] * W) & allowed
    ev = JointGapEvaluator.build(m01, cls_map, jc["joint"], prior, jc["limb_width_px"], cfg["gap_metric_v2"])
    return JointCtx(name, jc, part, W, a_in, n, prior, base, allowed, m01.masks[part], ev, geo)


def rot(center, angle_deg) -> np.ndarray:
    return cv2.getRotationMatrix2D((float(center[0]), float(center[1])), -float(angle_deg), 1.0)


def _hull(mask: np.ndarray) -> np.ndarray:
    pts = cv2.findNonZero(mask.astype(np.uint8))
    out = np.zeros(mask.shape, np.uint8)
    if pts is not None and len(pts) >= 3:
        cv2.fillPoly(out, [cv2.convexHull(pts)], 1)
    return out.astype(bool)


def evaluate(m01: Module01, ctx: JointCtx, alphas: dict[str, np.ndarray], region: np.ndarray, pivot,
             weights: dict[str, float]) -> dict[str, Any]:
    jc = ctx.jc
    lay = dict(alphas)
    lay[ctx.part] = np.maximum(alphas[ctx.part] * ctx.orig, region.astype(np.float32))
    x0, y0, x1, y1 = ctx.ev.window()
    front = [n for n in m01.parts if m01.z(n) > m01.z(ctx.part)]
    a, b = ctx.ev.a, ctx.ev.b
    res = {"gap": 0, "stress_gap": 0, "protrusion": 0, "per_angle": {}}
    for kind, angles in (("gap", jc["angles"]), ("stress_gap", jc.get("stress_angles", []))):
        for ang in angles:
            M = rot(pivot, ang)
            T = {nm: (M if nm in jc["moving"] else None) for nm in lay}
            g = ctx.ev.evaluate(lay, T)
            res[kind] += g["gap_pixels"]
            # protrusion: reconstructed pixels of the part that are visible outside the joint envelope
            def w_(arr, nm):
                return cv2.warpAffine(arr, T[nm], (m01.w, m01.h), flags=cv2.INTER_LINEAR) if T[nm] is not None else arr
            newv = w_(region.astype(np.float32), ctx.part)[y0:y1, x0:x1] >= 0.5
            cover = np.zeros_like(newv)
            for f in front:
                cover |= w_(lay[f], f)[y0:y1, x0:x1] >= 0.5
            env = _hull((w_(m01.masks[a].astype(np.float32), a)[y0:y1, x0:x1] >= 0.5)
                        | (w_(m01.masks[b].astype(np.float32), b)[y0:y1, x0:x1] >= 0.5))
            prot = int((newv & ~cover & ~env).sum())
            res["protrusion"] += prot
            res["per_angle"][ang] = {"gap": g["gap_pixels"], "aa": g["aa_pixels"], "protrusion": prot}
    res["area"] = int(region.sum())
    dev = float(np.linalg.norm(np.asarray(pivot) - ctx.prior) / ctx.W)
    res["pivot_dev"] = round(dev, 3)
    res["J"] = round(weights["gap"] * res["gap"] + weights["stress_gap"] * res["stress_gap"]
                     + weights["protrusion"] * res["protrusion"] + weights["area"] * res["area"]
                     + weights["pivot_dev"] * dev ** 2, 2)
    return res


def optimise(m01: Module01, cfg: dict[str, Any], ctx: JointCtx, alphas: dict[str, np.ndarray]) -> dict[str, Any]:
    wts = cfg["optimizer"]["weights"]
    s = ctx.jc["search"]
    cap = dict(cfg["optimizer"]["default_cap"])
    trials = []

    def run(along, lat, kr, kd, cs, stage):
        pivot = ctx.prior + along * ctx.W * ctx.a_in + lat * ctx.W * ctx.n
        region = ag.cap_region(ctx.base, ctx.orig, ctx.allowed, pivot, ctx.a_in, ctx.W, kr, kd, cs, trim=ctx.jc.get('trim_base', True))
        r = evaluate(m01, ctx, alphas, region, pivot, wts)
        rec = {"stage": stage, "along": along, "lateral": lat, "kr": kr, "kd": kd, "cs": cs,
               "pivot": [round(float(pivot[0]), 1), round(float(pivot[1]), 1)], **{k: r[k] for k in ("J", "gap", "stress_gap", "protrusion", "area", "pivot_dev")}}
        trials.append(rec)
        return rec

    best = min((run(al, la, cap["kr"], cap["kd"], cap["cs"], "pivot") for al in s["pivot_along"] for la in s["pivot_lateral"]),
               key=lambda r: r["J"])
    best = min([best] + [run(best["along"], best["lateral"], kr, kd, cs, "cap")
                         for kr in s["kr"] for kd in s["kd"] for cs in s["cs"]], key=lambda r: r["J"])
    step = 0.05
    best = min([best] + [run(best["along"] + da, best["lateral"] + dl, best["kr"], best["kd"], best["cs"], "refine")
                         for da in (-step, 0, step) for dl in (-step, 0, step) if (da, dl) != (0, 0)], key=lambda r: r["J"])
    LOG.info("  %-20s best J=%.1f gap=%d stress=%d prot=%d area=%d pivot=%s kr=%.2f kd=%.2f cs=%.2f (%d trials)",
             ctx.name, best["J"], best["gap"], best["stress_gap"], best["protrusion"], best["area"], best["pivot"],
             best["kr"], best["kd"], best["cs"], len(trials))
    return {"best": best, "trials": trials}
