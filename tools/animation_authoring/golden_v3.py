#!/usr/bin/env python3
"""Module 08.2 - per-clip contact boundary refinement (opt-in; Golden Six only).

Called by motion.generate_clip AFTER contact_v2.foot_lock_v2 when spec.solver.edge_blend is present. Clips whose spec does not carry
the key (the 24 frozen v2 clips, gk_recover, idle) never reach this code -> their bytes are unchanged (test G01 regenerates two of them).

Why (Module 08.2 audit, review/module08_2/contact_boundary_analysis.json): several Golden boundaries are C0 but NOT C1 - the
inertialized ramp of contact_v2 is clamped to the production range or cut by the neighbouring edge, so the leg joint velocity jumps by
370-830 deg/s exactly at the contact instant (ankle velocity jump 770-1575 px/s: walk acquire near, walk release far, run acquire
near/far, short_pass release far). F11 sees this as a step change; on screen it is a foot that "clicks" onto / off the ground.

What (contact-boundary curve adjustment, spec 08.2 s13):
  for every PLANTED edge of a Golden clip, the FREE-side leg samples inside a per-clip window W (before an acquisition, after a
  release) are replaced by a quintic Hermite curve per leg joint that matches, at the contact instant, the stance solution's
  position / velocity / acceleration (least-squares quadratic over the first / last `fit_s` of stance samples - the DP roll schedule
  is quantised to 0.25 deg, a raw finite difference would be noise) and, at the far end of the window, the original swing curve's
  position / velocity / acceleration. Result: C2 joint curves across the contact instant; the planted samples themselves are untouched
  (lock error, slide and penetration of the stance are unchanged), the swing outside the windows is untouched.
  The free foot must stay above the ground inside the window: every sample is checked against the boot outline; a sample that would
  penetrate is lifted by the smallest knee/hip change (same IK lift as contact_v2) and counted in the log (target: 0).
No timing, contact interval, event or duration is changed here."""
from __future__ import annotations

import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import anim_core as A  # noqa: E402
import contacts as C  # noqa: E402

LEG = {"near": ("thigh_near", "shin_near", "foot_near"), "far": ("thigh_far", "shin_far", "foot_far")}
VERSION = "golden_v3.edge_blend v1"


def _quintic(p0, v0, a0, p1, v1, a1, T, tau):
    """Hermite quintic on [0, T]: p(0)=p0, p'(0)=v0, p''(0)=a0, p(T)=p1, p'(T)=v1, p''(T)=a1"""
    u = tau / T
    h0 = 1 - 10 * u ** 3 + 15 * u ** 4 - 6 * u ** 5
    h1 = u - 6 * u ** 3 + 8 * u ** 4 - 3 * u ** 5
    h2 = 0.5 * u ** 2 - 1.5 * u ** 3 + 1.5 * u ** 4 - 0.5 * u ** 5
    h3 = 0.5 * u ** 3 - u ** 4 + 0.5 * u ** 5
    h4 = -4 * u ** 3 + 7 * u ** 4 - 3 * u ** 5
    h5 = 10 * u ** 3 - 15 * u ** 4 + 6 * u ** 5
    return h0 * p0 + h1 * v0 * T + h2 * a0 * T * T + h3 * a1 * T * T + h4 * v1 * T + h5 * p1


def _quadfit(xs, ys):
    """least squares y = c0 + c1 x + c2 x^2 -> (value, slope, 2*c2) at x = 0"""
    n = len(xs)
    if n < 3:
        if n == 2 and xs[1] != xs[0]:
            s = (ys[1] - ys[0]) / (xs[1] - xs[0])
            return ys[0] - s * xs[0], s, 0.0
        return (ys[0] if ys else 0.0), 0.0, 0.0
    S = [[0.0] * 3 for _ in range(3)]
    R = [0.0] * 3
    for x, y in zip(xs, ys):
        p = [1.0, x, x * x]
        for i in range(3):
            R[i] += p[i] * y
            for j in range(3):
                S[i][j] += p[i] * p[j]
    # gaussian elimination
    M = [S[i] + [R[i]] for i in range(3)]
    for i in range(3):
        piv = max(range(i, 3), key=lambda r: abs(M[r][i]))
        M[i], M[piv] = M[piv], M[i]
        if abs(M[i][i]) < 1e-15:
            return ys[0], 0.0, 0.0
        for r in range(3):
            if r != i:
                f = M[r][i] / M[i][i]
                M[r] = [a - f * b for a, b in zip(M[r], M[i])]
    c = [M[i][3] / M[i][i] for i in range(3)]
    return c[0], c[1], 2.0 * c[2]


def edge_blend(clip: dict, spec: dict, rig: A.Rig) -> dict:
    cfg = spec["solver"]["edge_blend"]
    d = float(clip["duration_seconds"])
    loop = clip["loop_mode"] == "loop"
    fit_s = float(cfg.get("fit_s", 0.03))
    margin = float(spec["solver"].get("lift_margin_px", 1.0))
    cons = [dict(c, a=round(c["from"] * d, 6), b=round(c["to"] * d, 6)) for c in spec.get("contacts", [])
            if c.get("lock", True) and c.get("type", "PLANTED") == "PLANTED"]
    if loop:          # same merge rule as contact_v2: an interval ending at d and one starting at 0 on the same side are one contact
        for c1 in list(cons):
            for c2 in list(cons):
                if c1 is not c2 and c1 in cons and c2 in cons and c1["side"] == c2["side"] and abs(c1["b"] - d) < 1e-6 and abs(c2["a"]) < 1e-6:
                    c1["b"] = c2["b"]
                    cons.remove(c2)
    tracks = clip["tracks"]
    times = [k["time_seconds"] for k in tracks["thigh_near"]["rotation_delta_degrees"]]
    vals = {b: [k["value"] for k in tracks[b]["rotation_delta_degrees"]] for s in LEG for b in LEG[s]}
    root = [tuple(k["value"]) for k in tracks["root"]["position_delta_px"]]
    assert all(len(tracks[b]["rotation_delta_degrees"]) == len(times) for b in vals)

    def inside(t, c):
        a, b = c["a"], c["b"]
        if a <= b:
            return a - 1e-9 <= t <= b + 1e-9
        return t >= a - 1e-9 or t <= b + 1e-9

    def fwd(t0, t):      # time from t0 forward to t (mod d for loops)
        x = t - t0
        return (x % d) if loop else x
    log = {"version": VERSION, "edges": [], "lifted_samples": 0, "max_lift_px": 0.0}
    n_unique = len(times) - 1 if loop else len(times)
    for side in ("near", "far"):
        sc = [c for c in cons if c["side"] == side]
        if not sc:
            continue
        # free gaps of this foot: release edge -> next acquisition edge
        edges = []
        for c in sc:
            if not (not loop and c["a"] <= 1e-9):
                edges.append(("acquire", c["a"], c))
            if not (not loop and c["b"] >= d - 1e-9):
                edges.append(("release", c["b"], c))
        for kind, te, c in edges:
            W = float(cfg.get("acquire_s" if kind == "acquire" else "release_s", 0.06))
            # free span available on this side of the edge (until the previous release / next acquisition of the same foot, or clip end)
            if kind == "acquire":
                if loop:
                    cand = [fwd(o["b"], te) for o in sc]
                else:
                    cand = [te - o["b"] for o in sc if o["b"] < te - 1e-9] + [te]
            else:
                if loop:
                    cand = [fwd(te, o["a"]) for o in sc]
                else:
                    cand = [o["a"] - te for o in sc if o["a"] > te + 1e-9] + [d - te]
            cand = [g for g in cand if g > 1e-6]
            gap = min(cand) if cand else 0.0
            share = float(cfg.get("max_gap_share", 0.45))
            W = min(W, share * gap)
            if W < 0.01:
                log["edges"].append({"side": side, "edge": kind, "t": te, "skipped": "free span too short", "gap_s": round(gap, 4)})
                continue
            sg = -1.0 if kind == "acquire" else 1.0           # direction from the edge into the free side
            # samples: stance side fit, free far-end fit, window members
            stance_x, free_x, win = [], [], []
            for i in range(n_unique):
                t = times[i]
                for off in ((0.0, -d, d) if loop else (0.0,)):
                    x = (t + off) - te                         # signed time from the edge
                    if -sg * x >= -1e-9 and -sg * x <= fit_s + 1e-9 and inside(t, c):
                        stance_x.append((x, i))
                    if sg * x > 1e-9 and sg * x < W - 1e-9:
                        win.append((x, i))
                    if sg * x >= W - 1e-9 and sg * x <= W + fit_s + 1e-9:
                        free_x.append((x - sg * W, i))
            if len(stance_x) < 2 or len(free_x) < 2 or not win:
                log["edges"].append({"side": side, "edge": kind, "t": te, "skipped": "not enough samples"})
                continue
            rec = {"side": side, "edge": kind, "t": round(te, 6), "window_s": round(W, 4), "gap_s": round(gap, 4), "samples": len(win),
                   "space": cfg.get("space", "joint"), "joints": {}}
            new = {}
            if cfg.get("space", "joint") == "cartesian":
                # ankle (x, y) + foot global angle as quintics, then analytic two-bone IK per sample: the foot APPROACHES its planted
                # state along a C2 path in the space the ground is defined in (clearance is directly controllable)
                def feat(i):
                    full = _full_rot(clip, times[i], {bb: vals[bb][i] for bb in vals})
                    pos = {"root": root[i]}
                    j = rig.joint_positions(full, pos)[LEG[side][2]]["start"]
                    f = LEG[side][2]
                    glob = sum(float(full.get(a_, 0.0)) for a_ in A.ancestors(rig, f)) + full.get(f, 0.0)
                    return [j[0], j[1], glob]
                fs = {i: feat(i) for _, i in stance_x + free_x}
                comp = []
                for k in range(3):
                    e_ = _quadfit([x for x, _ in stance_x], [fs[i][k] for _, i in stance_x])
                    f_ = _quadfit([x for x, _ in free_x], [fs[i][k] for _, i in free_x])
                    comp.append((e_, f_))
                rec["cartesian"] = {"edge_state": [[round(v, 2) for v in c_[0]] for c_ in comp], "far_state": [[round(v, 2) for v in c_[1]] for c_ in comp]}
                ground = C.definition()["sides"][side]["ground_y"]
                for x, i in win:
                    tau = sg * x
                    tgt = [_quintic(e_[0], sg * e_[1], e_[2], f_[0], sg * f_[1], f_[2], W, tau) for e_, f_ in comp]
                    full = _full_rot(clip, times[i], {bb: vals[bb][i] for bb in vals})
                    pos = {"root": root[i]}
                    r = A.solve_two_bone(rig, f"leg_{side}", (tgt[0], tgt[1]), full, pos, "natural", True)
                    full.update(r["rotation_delta_degrees"])
                    f = LEG[side][2]
                    lo, hi = rig.limits[f]["soft_deg"]
                    full[f] = min(max(tgt[2] - sum(float(full.get(a_, 0.0)) for a_ in A.ancestors(rig, f)), lo), hi)
                    new[i] = {b: full[b] for b in LEG[side]}
                    rec.setdefault("ik_residual_px", 0.0)
                    rec["ik_residual_px"] = round(max(rec["ik_residual_px"], r.get("error_px", r.get("residual_px", 0.0)) or 0.0), 3)
                for b in LEG[side]:
                    rec["joints"][b] = {"max_change_deg": round(max(abs(new[i][b] - vals[b][i]) for _, i in win), 3)}
            else:
                for b in LEG[side]:
                    lo, hi = rig.limits[b]["soft_deg"]
                    p_e, v_e, a_e = _quadfit([x for x, _ in stance_x], [vals[b][i] for _, i in stance_x])
                    p_f, v_f, a_f = _quadfit([x for x, _ in free_x], [vals[b][i] for _, i in free_x])
                    # curve parameterised by tau in [0, W] from the edge outward (tau = sg * x): derivatives flip sign with sg
                    old_max = 0.0
                    for x, i in win:
                        tau = sg * x
                        q = _quintic(p_e, sg * v_e, a_e, p_f, sg * v_f, a_f, W, tau)
                        q = min(max(q, lo), hi)
                        old_max = max(old_max, abs(q - vals[b][i]))
                        new.setdefault(i, {})[b] = q
                    rec["joints"][b] = {"edge_state": [round(p_e, 3), round(v_e, 1), round(a_e)], "far_state": [round(p_f, 3), round(v_f, 1), round(a_f)],
                                        "max_change_deg": round(old_max, 3)}
            # apply + no-penetration check of the free foot
            for i, q in new.items():
                for b, v in q.items():
                    vals[b][i] = v
                rot = {bb: vals[bb][i] for bb in vals}
                pos = {"root": root[i]}
                fp = C.foot_points(rig, _full_rot(clip, times[i], rot), pos)
                pen = fp[side]["penetration_px"]
                rec["max_window_penetration_px"] = round(max(rec.get("max_window_penetration_px", 0.0), pen), 4)
                if pen > float(cfg.get("lift_above_px", 0.25)):
                    full = _full_rot(clip, times[i], rot)
                    f = LEG[side][2]
                    glob = sum(float(full.get(a_, 0.0)) for a_ in A.ancestors(rig, f)) + full.get(f, 0.0)
                    for _ in range(8):
                        ank = rig.joint_positions(full, pos)[f]["start"]
                        r = A.solve_two_bone(rig, f"leg_{side}", (ank[0], ank[1] - pen - margin), full, pos, "natural", True)
                        full.update(r["rotation_delta_degrees"])
                        lo, hi = rig.limits[f]["soft_deg"]
                        full[f] = min(max(glob - sum(float(full.get(a_, 0.0)) for a_ in A.ancestors(rig, f)), lo), hi)
                        pen2 = C.foot_points(rig, full, pos)[side]["penetration_px"]
                        if pen2 <= 1e-6:
                            break
                    for b in LEG[side]:
                        vals[b][i] = full[b]
                    log["lifted_samples"] += 1
                    log["max_lift_px"] = round(max(log["max_lift_px"], pen), 3)
            log["edges"].append(rec)
    if loop:
        for b in vals:
            vals[b][-1] = vals[b][0]
    for b in vals:
        for k, v in zip(tracks[b]["rotation_delta_degrees"], vals[b]):
            k["value"] = round(v, 5)
    return log


_UPPER_CACHE: dict = {}


def _full_rot(clip, t, legrot):
    ev = A.evaluate(clip, t)["rotation_delta_degrees"]
    ev.update(legrot)
    return ev


def rotate_loop(clip: dict, spec: dict, delta_s: float) -> dict:
    """Move the loop seam of a FINISHED loop clip to time delta_s of the same periodic motion (spec 08.2 s16, cycle origin):
    every track is re-keyed so new(t) = old((t + delta_s) mod d) EXACTLY (all original keys are kept, one key is inserted at the
    new t = 0 / t = d from the original segment containing delta_s, so the piecewise-linear curve is unchanged). Contacts, events and
    the locomotion contact phase are re-expressed from the new origin. No joint value, interval length or event spacing changes."""
    d = float(clip["duration_seconds"])
    assert clip["loop_mode"] == "loop"
    dl = float(delta_s) % d

    def ev_lin(keys, t):
        ts = [k["time_seconds"] for k in keys]
        import bisect
        i = max(0, min(bisect.bisect_right(ts, t) - 1, len(keys) - 2))
        a, b = keys[i], keys[i + 1]
        u = (t - a["time_seconds"]) / (b["time_seconds"] - a["time_seconds"]) if b["time_seconds"] > a["time_seconds"] else 0.0
        if isinstance(a["value"], list):
            return [x + (y - x) * u for x, y in zip(a["value"], b["value"])], a.get("interpolation", "linear")
        return a["value"] + (b["value"] - a["value"]) * u, a.get("interpolation", "linear")
    for b, tr in clip["tracks"].items():
        for ty, keys in tr.items():
            keys = sorted(keys, key=lambda k: k["time_seconds"])
            assert all(k.get("interpolation", "linear") in ("linear",) for k in keys), (b, ty)
            if len(keys) < 2:
                continue
            v0, ip0 = ev_lin(keys, dl)
            body = [k for k in keys if k["time_seconds"] < d - 1e-9]
            new = []
            for k in body:
                t = round((k["time_seconds"] - dl) % d, 6)
                if t >= d - 1e-9:
                    t = 0.0
                new.append({"time_seconds": t, "value": k["value"], "interpolation": k.get("interpolation", "linear")})
            if not any(abs(k["time_seconds"]) < 1e-9 for k in new):
                val = [round(x, 5) for x in v0] if isinstance(v0, list) else round(v0, 5)
                new.append({"time_seconds": 0.0, "value": val, "interpolation": ip0})
            new.sort(key=lambda k: k["time_seconds"])
            new.append({"time_seconds": round(d, 6), "value": new[0]["value"], "interpolation": new[0]["interpolation"]})
            tr[ty] = new
    for e in clip["events"]:
        t = round((e["time_seconds"] - dl) % d, 6)
        e["time_seconds"] = 0.0 if t >= d - 1e-9 else t
    clip["events"].sort(key=lambda e: (e["time_seconds"], e["event_id"]))
    md = clip["metadata"]
    sh = dl / d
    plain = []
    for c in spec.get("contacts", []):
        a = round(((c["from"] - sh) % 1.0) * d, 6)
        b_ = round(((c["to"] - sh) % 1.0) * d, 6)
        if b_ <= 1e-9:
            b_ = round(d, 6)
        cc = {"side": c["side"], "type": c.get("type", "PLANTED"), "lock": c.get("lock", True)}
        if a > b_:
            plain += [dict(cc, **{"from": a, "to": round(d, 6)}), dict(cc, **{"from": 0.0, "to": b_})]
        else:
            plain.append(dict(cc, **{"from": a, "to": b_}))
    md["contacts"] = plain
    if md.get("locomotion"):
        md["locomotion"]["contact_phase_near"] = round((md["locomotion"]["contact_phase_near"] - sh) % 1.0, 6)
    md["cycle_origin"] = {"rotated_by_s": round(dl, 6), "phase": round(sh, 6),
                          "rule": "same periodic motion; the loop seam is placed at this phase of the solved cycle (golden_v3.rotate_loop)"}
    return clip
