#!/usr/bin/env python3
"""Module 08.1 - foot-lock solver v2: contact CONTINUITY (acquisition / release / loop seam) on top of the Module 08 solver.

Root causes found by audit_081.py on the Module 08 library (contact_discontinuity_analysis.json):
  B  the stance solver picked the roll / IK branch per sample (minimal |roll| that reaches) -> toe-roll <-> heel-roll flips between
     adjacent 1/240 s samples (up to 100 deg on shin_far at the sprint loop seam)
  D  root compensation existed only on FULLY locked samples (w = 1) and the body-low root raise only on free samples -> the visual
     root jumped by the whole compensation at the first / last locked sample
  C  inside the acquisition / release ramp the JOINT angles were blended between the raw pose and the IK pose of the final lock
     target computed WITHOUT the root compensation (often unreachable -> a clamped, far-away pose) -> steep segment at the edge
v2 (same contact intervals, same lock targets, same thresholds, same rig):
  1. need(t) = visual root offset the Module 08 solver needs at each sample (lock reach, joint limits, body-low raise, both-feet raise)
  2. env(t)  = continuous UPPER envelope of need(t) per sign and axis: max-filter (radius 2R) then two box filters (radius R) -> C1,
               env >= need everywhere (never less compensation than required), clamped to the root translation policy
  3. stance samples: roll by CONTINUATION (same roll sign as the previous sample while it reaches; flat when flat reaches) ->
               no branch flips; residual > 0.5 px reported (LIMIT_REACHED), never hidden
  4. acquisition / release ramps: the ANKLE TARGET (Cartesian) and the foot global angle are blended from the raw swing trajectory to
               the edge stance solution with a smootherstep weight (C2); the edge target keeps moving at -virtual_speed (in-place
               locomotion = the planted foot moves backwards in LOCAL space) -> position AND velocity continuous at the edge
  5. free feet below their ground line after 1-4: IK lift (continuous in the penetration); if a body-low motion still penetrates, the
               remaining penetration is added to need(t) and steps 2-5 run again (<= 3 passes)
Same output format as v1 (leg tracks + root baked at lock_fps, linear), plus adaptive refinement."""
from __future__ import annotations

import copy
import math

import anim_core as A
import contacts as C
import motion as M

LEG = M.LEG
DEBUG = None        # list -> ramp diagnostics are appended (audit only)


def smootherstep(u: float) -> float:
    u = min(max(u, 0.0), 1.0)
    return u * u * u * (u * (6 * u - 15) + 10)


A_MAX_PX_S2 = 120000.0     # ankle acceleration bound of a contact transition (px/s^2); F11/F12 flag > 3 px per (1/240 s)^2 = 172800
T_MAX_S = 0.25


def inertialize(x0: float, v0: float, T: float, tau: float) -> float:
    """quintic offset decay (inertialization, D. Bollo 2018): x(0)=x0, x'(0)=v0, x(T)=x'(T)=x''(T)=0, no overshoot through 0"""
    if tau >= T or T <= 1e-9:
        return 0.0
    sg = 1.0 if x0 >= 0 else -1.0
    x0, v0 = x0 * sg, v0 * sg
    if abs(x0) < 1e-9 and abs(v0) < 1e-9:
        return 0.0
    if v0 > 0.0:
        v0 = 0.0                               # moving away from the target: do not extrapolate the overshoot
    if v0 < 0.0:
        T = min(T, -5.0 * x0 / v0) if x0 > 1e-9 else T
    if tau >= T:
        return 0.0
    a0 = max(0.0, (-8.0 * v0 * T - 20.0 * x0) / (T * T))
    A_ = -(a0 * T * T + 6.0 * v0 * T + 12.0 * x0) / (2.0 * T ** 5)
    B_ = (3.0 * a0 * T * T + 16.0 * v0 * T + 30.0 * x0) / (2.0 * T ** 4)
    C_ = -(3.0 * a0 * T * T + 12.0 * v0 * T + 20.0 * x0) / (2.0 * T ** 3)
    t = tau
    return sg * (A_ * t ** 5 + B_ * t ** 4 + C_ * t ** 3 + 0.5 * a0 * t * t + v0 * t + x0)


def _to_u(q, lo, hi):
    """production range -> (-inf, inf), identity-like in the middle (slope 1 at the centre), smooth"""
    h = 0.5 * (hi - lo)
    x = (q - 0.5 * (lo + hi)) / h
    x = min(max(x, -0.999999), 0.999999)
    return h * math.atanh(x)


def _from_u(u, lo, hi):
    h = 0.5 * (hi - lo)
    return 0.5 * (lo + hi) + h * math.tanh(u / h)


def _foot_global(rig, rot, side):
    f = LEG[side][2]
    return sum(float(rot.get(a, 0.0)) for a in A.ancestors(rig, f)) + float(rot.get(f, 0.0))


def _envelope(times, vals, R, d, loop, lo, hi):
    """continuous upper envelope (per sign) of a sampled signal on a uniform grid"""
    n = len(times)
    if n < 3:
        return list(vals)
    dt = times[1] - times[0]
    k = max(1, int(round(R / dt)))

    def idx(i):
        return i % (n - 1) if loop else min(max(i, 0), n - 1)

    def dil(v, r):
        return [max(v[idx(i + j)] for j in range(-r, r + 1)) for i in range(n)]

    def box(v, r):
        return [sum(v[idx(i + j)] for j in range(-r, r + 1)) / (2 * r + 1) for i in range(n)]
    pos = [max(x, 0.0) for x in vals]
    neg = [max(-x, 0.0) for x in vals]
    out = []
    ep = box(box(dil(pos, 2 * k), k), k)
    en = box(box(dil(neg, 2 * k), k), k)
    for i in range(n):
        out.append(min(max(ep[i] - en[i], lo), hi))
    if loop:
        out[-1] = out[0]
    return out


def _stance(rig, side, rot, pos, target, tilt, prev_roll, prev_leg=None):
    """stance foot at an ankle lock target. Without history: flat if flat reaches, else the smallest roll that reaches (Module 08 rule).
    With history (prev_roll): roll by CONTINUATION, rate-limited to ROLL_RATE deg per sample: among the rolls within +-ROLL_RATE of the
    previous one that reach, the one closest to flat; if none reaches, the closest-to-previous roll with the smallest residual
    (reported LIMIT_REACHED). -> (rot updates, residual, status, roll)"""
    cache = {}
    fd = M._foot_def()["sides"][side]
    rest_g = rig.globals({})[fd["bone"]]
    flat = [(target[0] + rest_g[0][0] * q[0] + rest_g[0][1] * q[1], target[1] + rest_g[1][0] * q[0] + rest_g[1][1] * q[1]) for q in fd["outline_local"]]

    def slip(u):
        """contact check on the boot OUTLINE (not the ankle): the lowest outline point of the solved foot must sit where the same outline point
        of the flat foot at the lock target sits (rolling about a fixed pivot: no slide, no lift, no dip). The Module 08 roll fixed point
        could converge, with the foot clamped at its range limit, to a pose whose pivot point had moved (up to 54 px world slide)."""
        g = rig.globals(dict(rot, **u), pos)[fd["bone"]]
        pts = [A.apply(g, q) for q in fd["outline_local"]]
        i = max(range(len(pts)), key=lambda j: pts[j][1])
        return max(abs(pts[i][0] - flat[i][0]), abs(pts[i][1] - flat[i][1]))

    def tryr(e):
        e = round(e, 3)
        if e not in cache:
            u, err, reach, act = M._solve_roll(rig, side, rot, pos, target, e + tilt)
            cache[e] = (u, max(err, slip(u) - 0.5 if err <= 0.5 else err), reach, act)
        return cache[e]

    def status(e, err, reach):
        if err > 0.5:
            return "LIMIT_REACHED" if reach else "UNREACHABLE"
        return "OK" if abs(e) < 1e-6 else ("ROLL_TOE" if e > 0 else "ROLL_HEEL")
    if prev_roll is None:
        u, err, reach, act = tryr(0.0)
        if err <= 0.5:
            return u, err, "OK", 0.0
        best = (err, 0.0)
        for sg in (1.0, -1.0):
            lo_e = 0.0
            for mag in range(3, (45 if sg > 0 else 30) + 1, 3):
                e = sg * mag
                u2, e2, r2, a2 = tryr(e)
                best = min(best, (e2, e))
                if e2 <= 0.5:
                    hi_e = e
                    for _ in range(8):
                        mid = 0.5 * (lo_e + hi_e)
                        if tryr(mid)[1] <= 0.5:
                            hi_e = mid
                        else:
                            lo_e = mid
                    u3, e3, r3, a3 = tryr(hi_e)
                    return u3, e3, status(hi_e, e3, r3), hi_e
                lo_e = e
        e = best[1]
        u, err, reach, act = tryr(e)
        return u, err, status(e, err, reach), e
    lo_lim, hi_lim = -30.0, 45.0
    cands = sorted({min(max(round(prev_roll + k * 0.5, 3), lo_lim), hi_lim) for k in range(-int(2 * ROLL_RATE), int(2 * ROLL_RATE) + 1)} | ({0.0} if abs(prev_roll) <= ROLL_RATE else set()),
                   key=lambda e: (abs(e), abs(e - prev_roll)))
    reach_c = []
    for e in cands:
        u, err, reach, act = tryr(e)
        if err <= 0.5:
            reach_c.append(e)
    if reach_c:
        e = min(reach_c, key=lambda e: (abs(e), abs(e - prev_roll)))     # closest to flat inside the rate window
        if prev_leg and CONTINUATION == "pose":
            def pdist(e):
                u = tryr(e)[0]
                return max(abs(u.get(b_, 0.0) - prev_leg.get(b_, 0.0)) for b_ in LEG[side])
            near_ = [e2 for e2 in reach_c if pdist(e2) <= POSE_STEP]
            e = min(near_, key=lambda e2: (abs(e2), pdist(e2))) if near_ else min(reach_c, key=pdist)
        u, err, reach, act = tryr(e)
        return u, err, status(e, err, reach), e
    best = min(cands, key=lambda e: (round(tryr(e)[1], 2), abs(e - prev_roll)))
    u, err, reach, act = tryr(best)
    return u, err, status(best, err, reach), best


LIMIT_MODE = "clamp"     # inertialized joint offsets: clamp to the production range | squash (atanh space; rejected, see report)
CONTINUATION = "roll"   # roll: flat-first inside the roll-rate window | pose: + leg-pose step guard (experiment, see report)
ROLL_GRID = [round(-30.0 + 1.5 * k, 2) for k in range(51)]     # -30 (heel roll) .. +45 (toe roll) deg
ROLL_COST = 0.02
STEP_COST = 0.02
POSE_STEP = 6.0          # deg per 1/240 s sample: a larger leg-pose change between samples is a branch switch, not motion
ROLL_RATE = 3.0          # deg per 1/240 s sample (720 deg/s): fastest heel-off / toe roll the solver may produce


def _try_roll(rig, side, rot, pos, target, extra):
    """one roll candidate with the outline pivot check (see _stance.slip)"""
    fd = M._foot_def()["sides"][side]
    rest_g = rig.globals({})[fd["bone"]]
    u, err, reach, act = M._solve_roll(rig, side, rot, pos, target, extra)
    if err <= 0.5:
        flat = [(target[0] + rest_g[0][0] * q[0] + rest_g[0][1] * q[1], target[1] + rest_g[1][0] * q[0] + rest_g[1][1] * q[1]) for q in fd["outline_local"]]
        g = rig.globals(dict(rot, **u), pos)[fd["bone"]]
        pts = [A.apply(g, q) for q in fd["outline_local"]]
        i = max(range(len(pts)), key=lambda j: pts[j][1])
        sl = max(abs(pts[i][0] - flat[i][0]), abs(pts[i][1] - flat[i][1]))
        err = max(err, sl - 0.5)
    return u, err, reach, act


def foot_lock_v2(clip: dict, spec: dict, rig: A.Rig) -> dict:
    d = clip["duration_seconds"]
    loop = clip["loop_mode"] == "loop"
    sv = spec.get("solver", {})
    lock_fps = int(sv.get("lock_fps", 120))
    margin = float(sv.get("lift_margin_px", 1.0))
    ramp = float(sv.get("ramp_s", 0.05))
    env_r = float(sv.get("root_env_s", ramp * 0.5))
    pol = rig.translation_policy("root")
    v = float(spec.get("virtual_speed_px_s", 0.0) or 0.0)
    acc = float(spec.get("virtual_accel_px_s2", 0.0) or 0.0) if not loop else 0.0

    def disp(t):          # visual body displacement since t = 0 (world lock: a planted foot moves by -disp in local space)
        return v * t + 0.5 * acc * t * t
    body = bool(sv.get("slide_ground_profile") or sv.get("airborne_body_ground"))
    raw = copy.deepcopy(clip)
    cons = [dict(c, a=round(c["from"] * d, 6), b=round(c["to"] * d, 6)) for c in spec.get("contacts", []) if c.get("lock", True) and c.get("type", "PLANTED") == "PLANTED"]
    if loop:
        for c1_ in list(cons):
            for c2_ in list(cons):
                if c1_ is not c2_ and c1_ in cons and c2_ in cons and c1_["side"] == c2_["side"] and abs(c1_["b"] - d) < 1e-6 and abs(c2_["a"]) < 1e-6:
                    c1_["b"] = c2_["b"]
                    cons.remove(c2_)
    n = int(math.floor(d * lock_fps + 1e-9))
    times = sorted({round(i / lock_fps, 6) for i in range(n + 1)} | {round(d, 6)})
    uniform = abs((times[-1] - times[-2]) - 1.0 / lock_fps) < 1e-6
    rest_j = rig.joint_positions({})
    for c in cons:                                   # lock targets: identical rule to v1
        rot, pos = M._eval(raw, c["a"])
        if c.get("anchor") == "rest":
            c["x0"] = rest_j[LEG[c["side"]][2]]["start"][0] + float(c.get("dx", 0.0))
        else:
            c["x0"] = c.get("x", rig.joint_positions(rot, pos)[LEG[c["side"]][2]]["start"][0])
        c["y0"] = rest_j[LEG[c["side"]][2]]["start"][1] + float(c.get("lift_px", 0.0))
    # ---- 1. need(t): smallest visual root offset (y) that lets every FULLY locked foot reach its lock target (residual <= 0.5 px),
    #        found by CONTINUATION from the previous sample's offset (2 px steps outward, within the root translation policy)
    def _raw_at(t):
        rot, pos = M._eval(raw, t)
        return rot, pos, tuple(pos.get("root", (0.0, 0.0)))

    def _locked(t):
        return [c for c in cons if M._in(t, c["a"], c["b"], d, loop)]

    def _err_at(t, dy, rolls):
        rot, pos, r = _raw_at(t)
        p = dict(pos, root=(r[0], min(max(r[1] + dy, pol["y_px"][0]), pol["y_px"][1])))
        worst = 0.0
        for c in _locked(t):
            el = M._elapsed(t, c["a"], d)
            tx = c["x0"] - (v * el if loop else disp(t) - disp(c["a"]))
            u, err, stt, roll = _stance(rig, c["side"], rot, p, (tx, c["y0"]), c.get("tilt", 0.0), rolls.get(c["side"]))
            rolls[c["side"]] = roll
            th = LEG[c["side"]][0]
            lo_, hi_ = rig.limits[th]["soft_deg"]
            if min(abs(u.get(th, 0.0) - lo_), abs(u.get(th, 0.0) - hi_)) < 0.25:
                err = max(err, 0.75)          # hip at its production limit: reached only by saturating the joint (cause G) -> keep searching
            worst = max(worst, err)
        return worst
    order0 = list(range(len(times)))
    if loop:
        free0 = [i for i in range(len(times) - 1) if not _locked(times[i])]
        if free0:
            k0 = free0[len(free0) // 2]
            order0 = list(range(k0, len(times) - 1)) + list(range(0, k0))
    need = [[0.0, 0.0] for _ in times]
    need_status = {"reached": 0, "limit": 0, "free": 0}
    prev_dy, prev_rolls = 0.0, {}
    for i in order0:
        t = times[i]
        if not _locked(t):
            need_status["free"] += 1
            prev_dy, prev_rolls = 0.0, {}
            continue
        found = None
        tried = []
        for step in range(0, 31):
            for sg in ((0,) if step == 0 else (-1, 1)):
                dy = prev_dy + sg * 2.0 * step
                rr = dict(prev_rolls)
                e = _err_at(t, dy, rr)
                tried.append((e, abs(dy - prev_dy), dy, rr))
                if e <= 0.5:
                    found = (dy, rr)
                    break
            if found:
                break
        if found is None:
            e, _, dy, rr = min(tried)
            found = (dy, rr)
            need_status["limit"] += 1
        else:
            need_status["reached"] += 1
        need[i] = [0.0, found[0]]
        prev_dy, prev_rolls = found
    if loop:
        need[-1] = list(need[0])
    log_acc = acc
    log = {"version": 2, "virtual_accel_px_s2": log_acc, "lock_fps": lock_fps, "ramp_s": ramp, "root_env_s": env_r, "virtual_speed_px_s": v, "samples": len(times),
           "need_search": need_status,
           "status": {}, "max_residual_px": {"near": 0.0, "far": 0.0}, "passes": 0, "swing_lift_samples": 0, "uniform_grid": uniform}
    extra_need = [[0.0, 0.0] for _ in times]
    log["need_root_px"] = {"x": [round(min(x[0] for x in need), 3), round(max(x[0] for x in need), 3)], "y": [round(min(x[1] for x in need), 3), round(max(x[1] for x in need), 3)]}
    if DEBUG is not None:
        DEBUG.append({"need": list(zip(times, need))})

    def in_c(c, t):
        return M._in(t, c["a"], c["b"], d, loop)

    def pre_dist(c, t):
        return (c["a"] - t) % d if loop else (c["a"] - t if c["a"] >= t else 1e9)

    def post_dist(c, t):
        return (t - c["b"]) % d if loop else (t - c["b"] if t >= c["b"] else 1e9)

    for pas in range(6):
        log["passes"] = pas + 1
        tot = [[need[i][0] + extra_need[i][0], need[i][1] + extra_need[i][1]] for i in range(len(times))]
        ex = _envelope(times, [x[0] for x in tot], env_r, d, loop, pol["x_px"][0], pol["x_px"][1]) if any(abs(x[0]) > 1e-9 for x in tot) else [0.0] * len(times)
        ey = _envelope(times, [x[1] for x in tot], env_r, d, loop, -1e9, 1e9)
        env = {t: (ex[i], ey[i]) for i, t in enumerate(times)}

        def env_at(t):
            if t in env:
                return env[t]
            i = max(0, min(len(times) - 2, int(t * lock_fps)))
            while i + 1 < len(times) - 1 and times[i + 1] < t:
                i += 1
            a_, b_ = times[i], times[i + 1]
            u = (t - a_) / (b_ - a_) if b_ > a_ else 0.0
            return (env[a_][0] + u * (env[b_][0] - env[a_][0]), env[a_][1] + u * (env[b_][1] - env[a_][1]))

        def base(t):
            rot, pos = M._eval(raw, t)
            r = pos.get("root", (0.0, 0.0))
            e = env_at(t)
            ry = min(max(r[1] + e[1], pol["y_px"][0]), pol["y_px"][1])
            pos = dict(pos, root=(r[0] + e[0], ry))
            return rot, pos

        # ---- 3. stance samples per contact, in time order with roll continuation
        stance = {}           # (contact index, t) -> (upd, err, status, roll)

        def solve_stance(ci, t, prev_roll, prev_leg=None):
            c = cons[ci]
            rot, pos = base(t)
            if prev_leg:                     # knee-branch tie-break against the previous sample (continuation), not the raw pose
                rot = dict(rot, **{b: prev_leg[b] for b in LEG[c["side"]][:2]})
            el = M._elapsed(t, c["a"], d)
            tgt = (c["x0"] - (v * el if loop else disp(t) - disp(c["a"])), c["y0"])
            return _stance(rig, c["side"], rot, pos, tgt, c.get("tilt", 0.0), prev_roll, prev_leg)
        # stance: GLOBAL roll schedule per contact (dynamic programming over a 1.5-deg roll grid): minimise
        #   sum(ROLL_COST * |roll|) + sum(STEP_COST * (max leg-joint change between samples)^2), infeasible states (residual > 0.5 px or
        #   pivot slip) cost 1000 + 100 * residual. Flat when possible, rolled only where needed, and NO branch switches (a greedy
        #   per-sample choice could not see that a flat sample now forces a jump later).
        for ci, c in enumerate(cons):
            ts = [t for t in times if in_c(c, t) and not (loop and t >= d - 1e-9)]
            if loop and c["a"] > c["b"]:
                ts = [t for t in ts if t >= c["a"]] + [t for t in ts if t <= c["b"]]
            ts = sorted(set(ts), key=lambda t: M._elapsed(t, c["a"], d))
            if not ts:
                continue
            full_cycle = loop and len(ts) >= len(times) - 1
            grid = []
            for t in ts:
                rot_, pos_ = base(t)
                el = M._elapsed(t, c["a"], d)
                tgt = (c["x0"] - (v * el if loop else disp(t) - disp(c["a"])), c["y0"])
                st_ = []
                for e in ROLL_GRID:
                    u, err, reach, _a = _try_roll(rig, c["side"], rot_, pos_, tgt, e + c.get("tilt", 0.0))
                    st_.append((e, {b: u[b] for b in LEG[c["side"]]}, err, reach))
                grid.append(st_)

            ank_rng = (sv.get("ankle_comfort") or {}).get(c["side"])      # Module 08.2 Golden opt-in (absent for every other clip)
            ank_w = float(sv.get("ankle_comfort_weight", 0.05))
            fbone = LEG[c["side"]][2]

            def unary(x):
                e, u, err, reach = x
                cst = ROLL_COST * abs(e) + (0.0 if err <= 0.5 else 1000.0 + 100.0 * err)
                if ank_rng:              # ankle comfort range (anatomical deg): prefer heel-off / toe roll over a deep sock-boot fold
                    a_ = rig.raw_to_anat(fbone, u[fbone])
                    ex_ = max(0.0, a_ - ank_rng[1], ank_rng[0] - a_)
                    cst += ank_w * ex_ * ex_
                return cst

            def pair(x, y):
                dq = max(abs(x[1][b] - y[1][b]) for b in LEG[c["side"]])
                return STEP_COST * dq * dq

            def run_dp(fix_start=None):
                n_s = len(ROLL_GRID)
                cost = [unary(grid[0][j]) + (0.0 if fix_start is None else pair(fix_start, grid[0][j])) for j in range(n_s)]
                back = []
                for i in range(1, len(grid)):
                    nc, bk = [], []
                    for j in range(n_s):
                        best_k = min(range(n_s), key=lambda k: cost[k] + pair(grid[i - 1][k], grid[i][j]))
                        nc.append(cost[best_k] + pair(grid[i - 1][best_k], grid[i][j]) + unary(grid[i][j]))
                        bk.append(best_k)
                    cost, back = nc, back + [bk]
                j = min(range(n_s), key=lambda j: cost[j] + (0.0 if fix_start is None else pair(grid[-1][j], fix_start)))
                path = [j]
                for bk in reversed(back):
                    j = bk[j]
                    path.append(j)
                return list(reversed(path))
            path = run_dp()
            if full_cycle:            # closed stance (foot planted the whole loop): the schedule must also close across the seam
                for _ in range(2):
                    path = run_dp(fix_start=grid[-1][path[-1]])
            # continuous refinement of the DP schedule (Gauss-Seidel, 2 sweeps): each sample's roll moves inside +-1.5 deg (0.25 steps) to
            # the feasible value minimising ROLL_COST|roll| + STEP_COST (step to both neighbours)^2 -> no 1.5-deg grid quantisation steps
            sel = [grid[i][path[i]] for i in range(len(ts))]
            for _sw in range(2):
                for i in range(len(ts)):
                    rot_, pos_ = base(ts[i])
                    el = M._elapsed(ts[i], c["a"], d)
                    tgt = (c["x0"] - (v * el if loop else disp(ts[i]) - disp(c["a"])), c["y0"])
                    nb = [sel[i - 1]] if i > 0 else ([sel[-1]] if full_cycle else [])
                    nb += [sel[i + 1]] if i + 1 < len(ts) else ([sel[0]] if full_cycle else [])
                    best = (unary(sel[i]) + sum(pair(sel[i], y) for y in nb), sel[i])
                    for k in range(-6, 7):
                        if k == 0:
                            continue
                        e = round(sel[i][0] + 0.25 * k, 3)
                        if e < ROLL_GRID[0] or e > ROLL_GRID[-1]:
                            continue
                        u, err, reach, _a = _try_roll(rig, c["side"], rot_, pos_, tgt, e + c.get("tilt", 0.0))
                        x = (e, {b: u[b] for b in LEG[c["side"]]}, err, reach)
                        cst = unary(x) + sum(pair(x, y) for y in nb)
                        if cst < best[0] - 1e-9:
                            best = (cst, x)
                    sel[i] = best[1]
            for t, j_sel in zip(ts, sel):
                e, u, err, reach = j_sel
                stt = ("LIMIT_REACHED" if reach else "UNREACHABLE") if err > 0.5 else ("OK" if abs(e) < 1e-6 else ("ROLL_TOE" if e > 0 else "ROLL_HEEL"))
                stance[(ci, t)] = (dict(u), err, stt, e)
            log.setdefault("stance_dp", []).append({"contact": ci, "side": c["side"], "samples": len(ts), "closed_cycle": full_cycle,
                                                    "max_roll_deg": max(abs(x[0]) for x in sel),
                                                    "max_step_deg": round(max([max(abs(sel[i][1][b] - sel[i - 1][1][b]) for b in LEG[c["side"]]) for i in range(1, len(ts))] or [0.0]), 3)})
        # edge states: stance leg pose at the first / last instant of every contact + its joint velocity (one-sided finite
        # difference on the stance samples) -> the ramp follows the stance motion extrapolated to first order (C1 at the edge)
        edges = {}
        for ci, c in enumerate(cons):
            ks = sorted([tt for (cc, tt) in stance if cc == ci], key=lambda tt: M._elapsed(tt, c["a"], d))
            if not ks:
                continue
            for which, te_c in (("a", c["a"]), ("b", c["b"])):
                if not ks:
                    continue
                # edge state = the FIRST / LAST baked stance sample (not a re-solve at the exact contact time, which could pick another
                # roll family than the global schedule): the transition starts exactly where the stance samples end
                te = ks[0] if which == "a" else ks[-1]
                s = stance[(ci, te)]
                vel = {b: 0.0 for b in LEG[c["side"]]}
                if len(ks) >= 2:
                    t0_, t1_ = (ks[0], ks[1]) if which == "a" else (ks[-2], ks[-1])
                    h = M._elapsed(t1_, t0_, d) if loop else t1_ - t0_
                    if h > 1e-9:
                        vel = {b: (stance[(ci, t1_)][0][b] - stance[(ci, t0_)][0][b]) / h for b in LEG[c["side"]]}
                q_e = {b: s[0][b] for b in LEG[c["side"]]}
                # inertialization offset vs the RAW (authored) leg at the edge: position + velocity (one-sided, toward the free side)
                hh = 1.0 / 480.0
                sgn = 1.0 if which == "b" else -1.0
                rot0, pos0 = base(te)
                rot1, pos1 = base((te + sgn * hh) % d if loop else min(max(te + sgn * hh, 0.0), d))
                x0 = {b: q_e[b] - float(rot0.get(b, 0.0)) for b in LEG[c["side"]]}
                vr = {b: sgn * (float(rot1.get(b, 0.0)) - float(rot0.get(b, 0.0))) / hh for b in LEG[c["side"]]}
                v0 = {b: sgn * vel[b] - vr[b] for b in LEG[c["side"]]}       # d(offset)/d(tau), tau = time away from the edge
                j_e = rig.joint_positions(dict(rot0, **q_e), pos0)[LEG[c["side"]][2]]["start"]
                j_r = rig.joint_positions(rot0, pos0)[LEG[c["side"]][2]]["start"]
                off_px = math.dist(j_e, j_r)
                T = max(ramp, math.sqrt(5.8 * off_px / A_MAX_PX_S2))
                # never past the neighbouring edge of the same foot (a short step: the offset must be gone when the next contact starts)
                gaps = []
                for cj, cc in enumerate(cons):
                    if cc["side"] != c["side"]:
                        continue
                    if which == "b":
                        g = (cc["a"] - te) % d if loop else (cc["a"] - te if cc["a"] > te + 1e-9 else None)
                    else:
                        g = (te - cc["b"]) % d if loop else (te - cc["b"] if cc["b"] < te - 1e-9 else None)
                    if g is not None and g > 1e-6 and not (cj == ci and loop and abs(g - d) < 1e-6 and len(cons) > 1):
                        gaps.append(g)
                if not loop:
                    gaps.append((d - te) if which == "b" else te)
                if gaps:
                    T = min(T, min(gaps))
                T = min(T, T_MAX_S)
                ux0, uv0 = {}, {}
                for b in LEG[c["side"]]:
                    lo, hi = rig.limits[b]["soft_deg"]
                    ux0[b] = _to_u(q_e[b], lo, hi) - _to_u(float(rot0.get(b, 0.0)), lo, hi)
                    uq_r1 = _to_u(float(rot1.get(b, 0.0)), lo, hi)
                    uq_r0 = _to_u(float(rot0.get(b, 0.0)), lo, hi)
                    du_dq = (_to_u(q_e[b] + 1e-3, lo, hi) - _to_u(q_e[b] - 1e-3, lo, hi)) / 2e-3
                    uv0[b] = sgn * vel[b] * du_dq - sgn * (uq_r1 - uq_r0) / hh
                edges[(ci, which)] = (q_e, vel, te, x0, v0, T, off_px, ux0, uv0)

        def pose_at(t, rolls=None, prev=None):
            rot, pos = base(t)
            rot = dict(rot)
            raw_rot = dict(rot)
            full = set()
            for side in ("near", "far"):
                act = [ci for ci, c in enumerate(cons) if c["side"] == side and in_c(c, t)]
                if act:
                    ci = act[0]
                    s = stance.get((ci, t))
                    if s is None:            # refinement sample: continuation from the closest solved stance sample
                        near_ts = [tt for (cc, tt) in stance if cc == ci]
                        tn = min(near_ts, key=lambda tt: min(abs(tt - t), d - abs(tt - t)) if loop else abs(tt - t))
                        s = solve_stance(ci, t, stance[(ci, tn)][3])
                    rot.update(s[0])
                    full.add(side)
                    if rolls is not None:
                        rolls.append((side, s[1], s[2]))
                    continue
                # contact transitions = inertialization of the stance edge pose into the raw (authored) swing: every edge of this foot
                # whose decay window covers t adds its offset (position AND velocity continuous at the edge, C2 at the far end)
                contrib = []
                for ci, c in enumerate(cons):
                    if c["side"] != side:
                        continue
                    for which in ("a", "b"):
                        if (ci, which) not in edges:
                            continue
                        ed = edges[(ci, which)]
                        te = ed[2]
                        if which == "a":
                            dist = (te - t) % d if loop else (te - t if te >= t else 1e9)
                        else:
                            dist = (t - te) % d if loop else (t - te if t >= te else 1e9)
                        if 0.0 < dist < ed[5]:
                            contrib.append((ci, which, dist, ed))
                if not contrib:
                    continue
                # limit-aware: offsets are decayed in a squashed joint coordinate (atanh of the normalised production range), so the sum
                # raw + offset can never leave the range (a clamp would break the exact edge pose: Module 08.1 walk acquisition)
                newq = {}
                for b in LEG[side]:
                    lo, hi = rig.limits[b]["soft_deg"]
                    if LIMIT_MODE == "squash":
                        uq = _to_u(float(rot.get(b, 0.0)), lo, hi)
                        for ci, which, dist, ed in contrib:
                            uq += inertialize(ed[7][b], ed[8][b], ed[5], dist)
                        newq[b] = _from_u(uq, lo, hi)
                    else:               # clamp (selected: the squashed space amplified offsets of joints that sit at their limit)
                        q = float(rot.get(b, 0.0))
                        for ci, which, dist, ed in contrib:
                            q += inertialize(ed[3][b], ed[4][b], ed[5], dist)
                        newq[b] = min(max(q, lo), hi)
                rot.update(newq)
                if DEBUG is not None:
                    DEBUG.append({"t": t, "side": side, "ramps": [(ci, which, round(dist, 4), round(ed[5], 4)) for ci, which, dist, ed in contrib], "q": dict(newq)})
            # ---- 5. free feet: no penetration (IK lift, keeps the foot's global angle)
            fp = C.foot_points(rig, rot, pos)
            resid = 0.0
            for s in ("near", "far"):
                pen = fp[s]["penetration_px"]
                if s in full or pen <= 1e-6:
                    continue
                if body and not full:          # body-low motion with no planted foot: raise the root (next pass), never fold a lying leg
                    resid = max(resid, pen)
                    continue
                f = LEG[s][2]
                glob = _foot_global(rig, rot, s)
                for _ in range(8):
                    ank = rig.joint_positions(rot, pos)[f]["start"]
                    r = A.solve_two_bone(rig, f"leg_{s}", (ank[0], ank[1] - pen - margin), rot, pos, "natural", True)
                    rot.update(r["rotation_delta_degrees"])
                    lo, hi = rig.limits[f]["soft_deg"]
                    rot[f] = min(max(glob - sum(float(rot.get(a_, 0.0)) for a_ in A.ancestors(rig, f)), lo), hi)
                    pen = C.foot_points(rig, rot, pos)[s]["penetration_px"]
                    if pen <= 1e-6:
                        break
                if rolls is not None:
                    rolls.append(("lift", 0.0, "LIFT"))
                resid = max(resid, pen)
            return {b: round(float(rot.get(b, 0.0)), 5) for s in LEG for b in LEG[s]}, [round(pos["root"][0], 4), round(pos["root"][1], 4)], resid

        samples = {}
        st = []
        worst_resid = 0.0
        order = list(range(len(times)))
        if loop:          # start the sequential (continuation) pass in the middle of a span with no contact and no ramp
            def busy(t):
                return any(in_c(c, t) or pre_dist(c, t) < ramp or post_dist(c, t) < ramp for c in cons)
            free = [i for i in range(len(times) - 1) if not busy(times[i])]
            if free:
                k = free[len(free) // 2]
                order = list(range(k, len(times) - 1)) + list(range(0, k))
                log["loop_solve_start_s"] = times[k]
        prev = None
        for i in order:
            t = times[i]
            rl = []
            samples[t] = pose_at(t, rl, prev)
            prev = samples[t][0]
            st += rl
            extra = samples[t][2]
            worst_resid = max(worst_resid, extra)
            if extra > 0.25:
                extra_need[i][1] -= extra + 0.5            # body-low: raise the visual root by the remaining penetration
        if loop:
            samples[times[-1]] = samples[times[0]]
        if worst_resid <= 0.25:
            break
    log["status"] = {}
    for s, err, stt in st:
        log["status"][stt] = log["status"].get(stt, 0) + 1
        if s in ("near", "far"):
            log["max_residual_px"][s] = round(max(log["max_residual_px"][s], err), 4)
    log["swing_lift_samples"] = sum(1 for x in st if x[2] == "LIFT")
    log["contact_transitions"] = [{"contact": ci, "side": cons[ci]["side"], "edge": "acquisition" if w == "a" else "release", "time_s": round(e[2], 5),
                                    "decay_s": round(e[5], 4), "ankle_offset_px": round(e[6], 2)} for (ci, w), e in sorted(edges.items())]
    log["env_root_px"] = {"x": [round(min(ex), 3), round(max(ex), 3)], "y": [round(min(ey), 3), round(max(ey), 3)]}
    log["unresolved_penetration_px"] = round(worst_resid, 3)

    def write():
        ts = sorted(samples)
        for b in [b for s in LEG for b in LEG[s]]:
            clip["tracks"].setdefault(b, {})["rotation_delta_degrees"] = [{"time_seconds": t, "value": samples[t][0][b], "interpolation": "linear"} for t in ts]
        clip["tracks"].setdefault("root", {})["position_delta_px"] = [{"time_seconds": t, "value": samples[t][1], "interpolation": "linear"} for t in ts]
        if loop:
            for b in [b for s in LEG for b in LEG[s]] + ["root"]:
                tr = clip["tracks"][b]["rotation_delta_degrees" if b != "root" else "position_delta_px"]
                tr[-1]["value"] = copy.deepcopy(tr[0]["value"])
    write()
    log["refined_samples"] = 0
    for _ in range(3):                    # adaptive refinement (same probe as v1: 1/4, 1/2, 3/4 of every key interval, > 0.25 px)
        ts = sorted(samples)
        add = []
        for a_, b_ in zip(ts, ts[1:]):
            for f in (0.25, 0.5, 0.75):
                tm = round(a_ + (b_ - a_) * f, 7)
                ev = A.evaluate(clip, tm)
                fp = C.foot_points(rig, ev["rotation_delta_degrees"], {k: tuple(v_) for k, v_ in ev["position_delta_px"].items()})
                if max(fp[s]["penetration_px"] for s in fp) > 0.25:
                    add.append(tm)
        if not add:
            break
        for tm in add:
            left = max(x for x in samples if x < tm)
            samples[tm] = pose_at(tm, None, samples[left][0])
        log["refined_samples"] += len(add)
        write()
    return log


def fit_edge_keys(spec: dict, rig: A.Rig) -> tuple:
    """Module 08.1 contact target preparation for ONCE clips: the authored leg pose at every PLANTED contact edge (acquisition and
    release) is replaced by the stance solution at that instant (same lock target / roll rule as the solver, authored root), so the
    authored (raw) trajectory ARRIVES at the planted foot instead of being pulled there by the solver within a few ms (Module 08 offsets
    of 100-235 px between the authored pose and the lock target). The upper body, the root and every other key stay authored.
    Returns (spec with the added leg keys, report)."""
    d = float(spec["duration_seconds"])
    if spec.get("loop"):
        return spec, []
    raw = M.authored_clip_v2(spec, rig)
    rest_j = rig.joint_positions({})
    v = float(spec.get("virtual_speed_px_s", 0.0) or 0.0)
    acc = float(spec.get("virtual_accel_px_s2", 0.0) or 0.0)

    def disp(t):
        return v * t + 0.5 * acc * t * t
    cons = [dict(c, a=round(c["from"] * d, 6), b=round(c["to"] * d, 6)) for c in spec.get("contacts", []) if c.get("lock", True) and c.get("type", "PLANTED") == "PLANTED"]
    keys = list(spec["keys"])
    rep = []
    for c in cons:
        rot_a, pos_a = M._eval(raw, c["a"])
        if c.get("anchor") == "rest":
            x0 = rest_j[LEG[c["side"]][2]]["start"][0] + float(c.get("dx", 0.0))
        else:
            x0 = c.get("x", rig.joint_positions(rot_a, pos_a)[LEG[c["side"]][2]]["start"][0])
        y0 = rest_j[LEG[c["side"]][2]]["start"][1] + float(c.get("lift_px", 0.0))
        for edge, te in (("acquisition", c["a"]), ("release", c["b"])):
            rot, pos = M._eval(raw, te)
            tgt = (x0 - (disp(te) - disp(c["a"])), y0)
            u, err, st, roll = _stance(rig, c["side"], rot, pos, tgt, c.get("tilt", 0.0), None)
            if err > 0.5:
                rep.append({"side": c["side"], "edge": edge, "t": round(te, 5), "fitted": False, "residual_px": round(err, 2)})
                continue
            pose = {b: round(rig.raw_to_anat(b, u[b]), 4) for b in LEG[c["side"]]}
            before = {b: round(rig.raw_to_anat(b, float(rot.get(b, 0.0))), 3) for b in LEG[c["side"]]}
            keys.append({"t": round(te / d, 6), "pose": pose, "edge_fit": True})
            rep.append({"side": c["side"], "edge": edge, "t": round(te, 5), "fitted": True, "authored_anat": before, "fitted_anat": pose, "roll_deg": round(roll, 2)})
    out = dict(spec, keys=keys)
    return out, rep
