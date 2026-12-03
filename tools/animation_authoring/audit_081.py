#!/usr/bin/env python3
"""Module 08.1 - contact / loop continuity audit (same rig, same contact definitions, same thresholds as Module 08 F11/F12/F27).

Runs on ANY registry (Module 08 baseline v1 or the 08.1 candidate) so before/after use one measurement method:
  * measured point = ankle (start of foot_near / foot_far Bone2D) in character-local source px - the exact point of Module 08 F11/F12
    (NOT the sole outline, NOT the toe). Ground metrics (penetration, slide) use the boot outline and are reported separately.
  * F11/F12 original metric (kept verbatim): around every PLANTED boundary, 25 samples at 1/240 s; step = |p_k - p_k-1|;
    snap = max |step_k - step_k-1|; FAIL when snap > max(3 px, 2.5 x median step).
  * convergence: max step at dt = 1/240, 1/960, 1/3840 s. A smooth motion scales ~linearly with dt; a steep baked segment / position jump
    does not (its displacement stays concentrated in one key interval).
  * jump segment: adjacent baked keys with the largest ankle displacement inside +-25 ms; speed ratio vs the neighbouring segments;
    left / right limits (pose at the two keys), raw authored FK ankle at the same times (motion spec BEFORE the foot-lock solver),
    authored vs final root, leg rotation deltas, lock weight -> root-cause class (A-N, see module08_1_report.md).
  * loop seam (F27 metric verbatim: h = 1/authoring_fps, |v_start - v_end| > 360 deg/s) + per-bone seam second differences at h = 1/30,
    1/60, 1/120 s and the same quantity at every other phase of the cycle (is the seam special, or is the motion just fast there?)."""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import anim_core as A  # noqa: E402
import motion as M  # noqa: E402

LEGB = {"near": ("thigh_near", "shin_near", "foot_near"), "far": ("thigh_far", "shin_far", "foot_far")}


def ankle(rig, clip, t, side):
    ev = A.evaluate(clip, t)
    j = rig.joint_positions(ev["rotation_delta_degrees"], {k: tuple(v) for k, v in ev["position_delta_px"].items()})
    return j[f"foot_{side}"]["start"], ev


def wrapt(t, d, loop):
    return (t % d) if loop else min(max(t, 0.0), d)


def f11_metric(rig, clip, tb, side):
    d, loop = clip["duration_seconds"], clip["loop_mode"] == "loop"
    pts = [ankle(rig, clip, wrapt(tb + k / 240.0, d, loop), side)[0] for k in range(-12, 13)]
    steps = [math.dist(pts[j], pts[j - 1]) for j in range(1, len(pts))]
    acc = [abs(steps[j] - steps[j - 1]) for j in range(1, len(steps))]
    med = sorted(steps)[len(steps) // 2]
    return max(acc), med, max(acc) > max(3.0, 2.5 * med)


def conv(rig, clip, tb, side):
    d, loop = clip["duration_seconds"], clip["loop_mode"] == "loop"
    out = {}
    for n in (240, 960, 3840):
        span = int(0.025 * n) + 1
        pts = [ankle(rig, clip, wrapt(tb + k / n, d, loop), side)[0] for k in range(-span, span + 1)]
        st = [math.dist(pts[j], pts[j - 1]) for j in range(1, len(pts))]
        out[f"1/{n}"] = {"max_step_px": round(max(st), 3), "median_step_px": round(sorted(st)[len(st) // 2], 3)}
    return out


def key_times(clip, side):
    ks = clip["tracks"].get(f"thigh_{side}", {}).get("rotation_delta_degrees", [])
    return [k["time_seconds"] for k in ks]


def jump_segment(rig, clip, raw, tb, side, cons):
    """largest ankle displacement between adjacent baked keys within +-25 ms of the boundary, with decomposition"""
    d, loop = clip["duration_seconds"], clip["loop_mode"] == "loop"
    kt = key_times(clip, side)
    win = []
    for i in range(1, len(kt)):
        a, b = kt[i - 1], kt[i]
        dd = min(abs(a - tb), abs(a - tb + d) if loop else 9, abs(a - tb - d) if loop else 9)
        if dd <= 0.025:
            win.append((a, b))
    if not win:
        return None
    best = None
    for a, b in win:
        pa, pb = ankle(rig, clip, a, side)[0], ankle(rig, clip, b, side)[0]
        disp = math.dist(pa, pb)
        sp = disp / max(b - a, 1e-9)
        if best is None or sp > best[0]:
            best = (sp, a, b, disp)
    sp, a, b, disp = best
    i = next(k for k in range(len(kt)) if abs(kt[k] - a) < 1e-12)
    nb = []
    for j in (i - 2, i - 1, i + 1, i + 2):
        if 0 < j < len(kt):
            x, y = kt[j - 1], kt[j]
            if abs(x - a) > 1e-12:
                nb.append(math.dist(ankle(rig, clip, x, side)[0], ankle(rig, clip, y, side)[0]) / max(y - x, 1e-9))
    ref = sorted(nb)[len(nb) // 2] if nb else 0.0
    pa, eva = ankle(rig, clip, a, side)
    pb, evb = ankle(rig, clip, b, side)
    ra, _ = ankle(rig, raw, a, side)
    rb, _ = ankle(rig, raw, b, side)
    root_f = [eva["position_delta_px"].get("root", [0, 0]), evb["position_delta_px"].get("root", [0, 0])]
    root_r = [A.evaluate(raw, a)["position_delta_px"].get("root", [0, 0]), A.evaluate(raw, b)["position_delta_px"].get("root", [0, 0])]
    legd = {bn: round(evb["rotation_delta_degrees"].get(bn, 0.0) - eva["rotation_delta_degrees"].get(bn, 0.0), 3) for bn in LEGB[side]}
    rawd = math.dist(ra, rb)
    rootd = math.dist(root_f[0], root_f[1])
    rootrd = math.dist(root_r[0], root_r[1])

    def lw(t):
        w = 0.0
        for c in cons:
            if c["side"] != side:
                continue
            if M._in(t, c["a"], c["b"], d, loop):
                return 1.0
        return w
    lwa, lwb = lw(a), lw(b)
    # root cause (several can apply; the first is the dominant one)
    causes = []
    if rawd > 0.5 * disp and disp > 2.0:
        causes.append("A_RAW_AUTHORED_POSE_DISCONTINUITY")
    if rootd - rootrd > 2.0:
        causes.append("D_ABRUPT_ROOT_COMPENSATION")
    if max(abs(v) for v in legd.values()) > 4.0 and rawd < 0.5 * disp:
        causes.append("B_IK_TARGET_OR_BRANCH_DISCONTINUITY")
    if lwa != lwb:
        causes.append("C_HARD_CONTACT_STATE_SWITCH")
    return {"segment_s": [round(a, 7), round(b, 7)], "segment_len_s": round(b - a, 7), "ankle_displacement_px": round(disp, 3),
            "segment_speed_px_s": round(sp, 1), "neighbour_speed_px_s": round(ref, 1), "speed_ratio": round(sp / ref, 2) if ref > 1e-6 else None,
            "left_limit_ankle": [round(x, 2) for x in pa], "right_limit_ankle": [round(x, 2) for x in pb],
            "raw_fk_ankle": [[round(x, 2) for x in ra], [round(x, 2) for x in rb]], "raw_fk_displacement_px": round(rawd, 3),
            "root_final": root_f, "root_authored": root_r, "root_final_delta_px": round(rootd, 3), "root_authored_delta_px": round(rootrd, 3),
            "leg_rotation_delta_deg": legd, "lock_weight": [lwa, lwb], "causes": causes}


def contact_audit(rig, clips, specs):
    rows = []
    for cid, c in clips.items():
        d, loop = c["duration_seconds"], c["loop_mode"] == "loop"
        spec = specs.get(c["metadata"].get("spec_id", cid))
        raw = (M.authored_clip_v2(spec, rig) if int(spec.get("solver", {}).get("version", 1)) >= 2 else M.authored_clip(spec, rig)) if spec else c
        cons = [dict(x, a=x["from"], b=x["to"]) for x in c["metadata"].get("contacts", []) if x.get("type", "PLANTED") == "PLANTED" and x.get("lock", True)]
        for con in cons:
            for edge, tb in (("acquire", con["from"]), ("release", con["to"])):
                if (tb <= 1e-6 or tb >= d - 1e-6) and not loop:
                    continue
                snap, med, fail = f11_metric(rig, c, tb, con["side"])
                rows.append({"animation_id": cid, "edge": edge, "side": con["side"], "boundary_s": round(tb, 6), "measured_point": f"ankle (foot_{con['side']} start)",
                             "f11_snap_px": round(snap, 3), "f11_median_step_px": round(med, 3), "f11_threshold_px": round(max(3.0, 2.5 * med), 3), "f11_fail": fail,
                             "convergence": conv(rig, c, tb, con["side"]), "jump": jump_segment(rig, c, raw, tb, con["side"], cons) if fail else None})
    return rows


def loop_audit(rig, clips):
    out = {}
    for cid, c in clips.items():
        if c["loop_mode"] != "loop":
            continue
        d = c["duration_seconds"]
        v = A.validate(c, rig)
        codes = [w["code"] for w in v["warnings"] + v["errors"] if "LOOP" in w["code"]]
        bones = sorted({b for b in c["tracks"] if "rotation_delta_degrees" in c["tracks"][b]})
        per = {}
        for hn in (30, 60, 120):
            h = 1.0 / hn
            def rot(t):
                return A.evaluate(c, t % d)["rotation_delta_degrees"]
            r0, rp, rm = rot(0.0), rot(h), rot(d - h)
            seam = {b: abs((rp.get(b, 0) - r0.get(b, 0)) - (r0.get(b, 0) - rm.get(b, 0))) / h for b in bones}
            # the same second-difference everywhere in the cycle (reference: how "fast" the bone changes velocity elsewhere)
            ph = []
            n = max(int(d * hn), 4)
            for k in range(n):
                t = k * d / n
                a0, ap, am = rot(t), rot(t + h), rot(t - h)
                ph.append(max(abs((ap.get(b, 0) - a0.get(b, 0)) - (a0.get(b, 0) - am.get(b, 0))) / h for b in bones))
            wb = max(seam, key=seam.get)
            per[f"1/{hn}"] = {"seam_max_velocity_jump_deg_s": round(seam[wb], 1), "bone": wb,
                              "cycle_median_velocity_jump_deg_s": round(sorted(ph)[len(ph) // 2], 1), "cycle_max_velocity_jump_deg_s": round(max(ph), 1)}
        rd = [b - a for a, b in zip(A.evaluate(c, 0)["position_delta_px"].get("root", [0, 0]), A.evaluate(c, d)["position_delta_px"].get("root", [0, 0]))]
        out[cid] = {"f27_codes": codes, "f27_pass": not codes, "seam": per, "root_drift_per_cycle_px": [round(x, 4) for x in rd],
                    "solver_loop_start_s": c["metadata"].get("solver", {}).get("loop_solve_start_s")}
    return out


def load_registry(reg_path: Path):
    reg = json.loads(reg_path.read_text())
    clips = {e["animation_id"]: A.load(ROOT / e["source_clip"]) for e in reg["animations"]}
    sp = ROOT / reg.get("motion_specifications", "assets/animations/football/motion_specifications.json")
    specs = {s["motion_id"]: s for s in json.loads(sp.read_text())["motions"]}
    return reg, clips, specs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--registry", default="assets/animations/registry/football_animation_registry.json")
    ap.add_argument("--label", default="module08_baseline")
    ap.add_argument("--out", default="review/module08_1/audit")
    a = ap.parse_args()
    rig = A.Rig()
    reg, clips, specs = load_registry(ROOT / a.registry)
    out = ROOT / a.out
    out.mkdir(parents=True, exist_ok=True)
    rows = contact_audit(rig, clips, specs)
    loops = loop_audit(rig, clips)
    fails = [r for r in rows if r["f11_fail"]]
    summ = {"label": a.label, "registry": a.registry, "boundaries": len(rows), "f11_failing_boundaries": len([r for r in fails if r["edge"] == "acquire"]),
            "f12_failing_boundaries": len([r for r in fails if r["edge"] == "release"]),
            "worst_acquire": sorted(([r["f11_snap_px"], r["animation_id"], r["boundary_s"], r["side"]] for r in rows if r["edge"] == "acquire"), reverse=True)[:6],
            "worst_release": sorted(([r["f11_snap_px"], r["animation_id"], r["boundary_s"], r["side"]] for r in rows if r["edge"] == "release"), reverse=True)[:6],
            "cause_histogram": {}, "f27_failing": [k for k, v in loops.items() if not v["f27_pass"]]}
    for r in fails:
        for cc in (r["jump"] or {}).get("causes", ["UNCLASSIFIED"]) or ["UNCLASSIFIED"]:
            summ["cause_histogram"][cc] = summ["cause_histogram"].get(cc, 0) + 1
    (out / f"contact_{a.label}.json").write_text(json.dumps({"summary": summ, "boundaries": rows}, indent=1))
    (out / f"loop_{a.label}.json").write_text(json.dumps(loops, indent=1))
    print(json.dumps(summ, indent=1))


if __name__ == "__main__":
    main()
