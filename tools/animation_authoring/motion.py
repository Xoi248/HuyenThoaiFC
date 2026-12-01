#!/usr/bin/env python3
"""Module 08 - motion specification -> canonical AnimationClip JSON (deterministic, no GUI, no hand keyframing).

Three layers (never edited independently):
  motion specification (assets/animations/football/motion_specifications.json)  = authoring INPUT
  canonical clip JSON (assets/animations/football/<category>/<id>.json)          = authored OUTPUT (metadata.spec_sha256 links it to the spec)
  Godot Animation (.tres, assets/animations/runtime/football/)                   = generated EXPORT

Pipeline (generate_clip):
  1. phase keys (anatomical degrees, partial poses) -> raw rotation keys + root offset keys (spec interpolation)
  2. 08C foot-lock solver, evaluated on a lock_fps grid over the WHOLE clip:
       - declared PLANTED contacts: the stance ankle is driven to a lock target with two-bone IK (lengths kept, natural bend inside the
         production range, limits never widened); the foot is levelled to its rest global angle (sole flat -> outline on its ground line);
         world lock: target x(t) = x(acquisition) - virtual_speed * elapsed (in-place locomotion slides in LOCAL space, not in the world)
       - LIMIT_REACHED / UNREACHABLE: visual root compensation (root y, optionally x) inside the translation policy, smallest offset that
         brings the residual under 0.5 px; otherwise the residual is reported, never hidden
       - acquisition / release: IK weight ramps over ramp_s around the interval (smoothstep) -> no snap
       - every other sample: no foot below its ground line (swing foot lifted with IK, both feet -> root raised)
     the leg tracks (thigh / shin / foot of both sides) and the root position are baked at lock_fps; the upper body keeps the authored keys
  3. events (football event ids, gameplay-equivalent ball/tackle/... contact with payload incl. socket + contact position), foot contact events
  4. metadata: phases, contacts, interrupt policy, locomotion info, ball contact, solver log, spec hash"""
from __future__ import annotations

import copy
import hashlib
import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import anim_core as A  # noqa: E402
import contacts as C  # noqa: E402

GENERATOR = "motion.py v1 (Module 08)"
GENERATOR_V2 = "motion.py v2 + contact_v2.py (Module 08.1)"
GENERATOR_V3 = "motion.py v2 + contact_v2.py + golden_v3.py (Module 08.2 Golden Six)"
LEG = {"near": ("thigh_near", "shin_near", "foot_near"), "far": ("thigh_far", "shin_far", "foot_far")}
BALL_DEF = ROOT / "assets/animations/rig/ball_contact_definition.json"


def spec_hash(spec: dict) -> str:
    return hashlib.sha256(json.dumps(spec, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def smooth(u: float) -> float:
    u = min(max(u, 0.0), 1.0)
    return u * u * (3 - 2 * u)


def _in(t: float, a: float, b: float, d: float, loop: bool) -> bool:
    if a <= b:
        return a - 1e-9 <= t <= b + 1e-9
    return loop and (t >= a - 1e-9 or t <= b + 1e-9)          # wrapped interval (loops)


def _elapsed(t: float, a: float, d: float) -> float:
    e = t - a
    return e + d if e < -1e-9 else e


def authored_clip(spec: dict, rig: A.Rig) -> dict:
    d = float(spec["duration_seconds"])
    loop = bool(spec.get("loop", False))
    clip = A.new_clip(spec["motion_id"], d, int(spec.get("fps", 30)), loop, spec.get("display_name"), spec.get("category", "action"), rig)
    interp = spec.get("interpolation", "smooth")
    keys = sorted(spec["keys"], key=lambda k: k["t"])
    if loop and abs(keys[-1]["t"] - 1.0) > 1e-9:
        keys = keys + [dict(keys[0], t=1.0)]
    for k in keys:
        t = round(float(k["t"]) * d, 6)
        ip = k.get("interp", interp)
        for b, v in k.get("pose", {}).items():
            A.set_key(clip, b, t, round(rig.anat_to_raw(b, float(v)) if b != "root" else float(v), 6), "rotation_delta_degrees", ip)
        r = k.get("root")
        if r is not None:
            A.set_key(clip, "root", t, [float(r[0]), float(r[1])], "position_delta_px", ip)
    if loop:          # cyclic closure: every track gets the SAME value at 0 and at d (seam value interpolated across the wrap)
        for b, tr in clip["tracks"].items():
            for ty, ks in tr.items():
                if abs(ks[0]["time_seconds"]) < 1e-9 and abs(ks[-1]["time_seconds"] - d) < 1e-9:
                    continue
                k0, k1 = ks[-1], ks[0]
                span = (k1["time_seconds"] + d) - k0["time_seconds"]
                u = A._seg_u(k0.get("interpolation", "linear"), (d - k0["time_seconds"]) / span if span > 1e-9 else 0.0)
                if isinstance(k0["value"], list):
                    v = [round(a + (bb - a) * u, 6) for a, bb in zip(k0["value"], k1["value"])]
                else:
                    v = round(k0["value"] + (k1["value"] - k0["value"]) * u, 6)
                for tt in (0.0, d):
                    if not any(abs(k["time_seconds"] - tt) < 1e-9 for k in ks):
                        A.set_key(clip, b, tt, v, ty, k0.get("interpolation", "linear"))
    return clip


def _pchip_tangents(ts, vs, period=None):
    """monotone cubic (Fritsch-Carlson) tangents; periodic when `period` is given (loop clips: the curve wraps, no seam key-stop)"""
    n = len(ts)
    if n < 2:
        return [0.0] * n
    if period is not None:
        T = list(ts) + [ts[0] + period]
        V = list(vs) + [vs[0]]
        sec = [(V[i + 1] - V[i]) / max(T[i + 1] - T[i], 1e-9) for i in range(n)]       # sec[i]: key i -> i+1 (wrapping)
        prev = [sec[i - 1] for i in range(n)]
        nxt = sec
    else:
        sec = [(vs[i + 1] - vs[i]) / max(ts[i + 1] - ts[i], 1e-9) for i in range(n - 1)]
        prev = [0.0] + sec
        nxt = sec + [0.0]
    out = []
    for i in range(n):
        a, b = prev[i], nxt[i]
        if a * b <= 0.0:
            out.append(0.0)                              # local extremum (or end of a once-clip): zero velocity, no overshoot
        else:
            if period is not None:
                h0 = (ts[i] - ts[i - 1]) % period or period
                h1 = ((ts[(i + 1) % n] - ts[i]) % period) or period
            else:
                h0 = ts[i] - ts[i - 1] if i > 0 else 1.0
                h1 = ts[i + 1] - ts[i] if i < n - 1 else 1.0
            w1, w2 = 2 * h1 + h0, h1 + 2 * h0
            out.append((w1 + w2) / (w1 / a + w2 / b))     # weighted harmonic mean (monotone, C1)
    return out


def _hermite(v0, v1, m0, m1, h, u):
    u2, u3 = u * u, u * u * u
    return (2 * u3 - 3 * u2 + 1) * v0 + (u3 - 2 * u2 + u) * h * m0 + (-2 * u3 + 3 * u2) * v1 + (u3 - u2) * h * m1


def authored_clip_v2(spec: dict, rig: A.Rig) -> dict:
    """Module 08.1 authoring interpolation: spec keys -> monotone cubic Hermite (PCHIP) curves, periodic for loops, baked to linear keys at
    spec.bake_authored_fps (default 120 Hz). Module 08 'smooth' keys were per-segment smoothstep = ZERO velocity at EVERY key (the body
    stopped at each authored key, and at the loop seam key added by cyclic closure). 'linear' / 'step' segments keep their meaning
    (contact keys with interp=linear stay linear). No overshoot: PCHIP is monotone between keys and values are clamped to the bone's
    production range."""
    d = float(spec["duration_seconds"])
    loop = bool(spec.get("loop", False))
    fps_b = int(spec.get("bake_authored_fps", 120))
    clip = A.new_clip(spec["motion_id"], d, int(spec.get("fps", 30)), loop, spec.get("display_name"), spec.get("category", "action"), rig)
    interp = spec.get("interpolation", "smooth")
    tracks = {}
    for k in sorted(spec["keys"], key=lambda k: k["t"]):
        tn = float(k["t"]) % 1.0 if loop else float(k["t"])
        ip = k.get("interp", interp)
        for b, v in k.get("pose", {}).items():
            tracks.setdefault((b, "rotation_delta_degrees", 0), {})[round(tn * d, 6)] = (rig.anat_to_raw(b, float(v)) if b != "root" else float(v), ip)
        r = k.get("root")
        if r is not None:
            for ax in (0, 1):
                tracks.setdefault(("root", "position_delta_px", ax), {})[round(tn * d, 6)] = (float(r[ax]), ip)
    times = sorted({round(i / fps_b, 6) for i in range(int(math.floor(d * fps_b + 1e-9)) + 1)} | {round(d, 6)})
    baked = {}
    for (b, ty, ax), kv in tracks.items():
        if loop and d in kv and 0.0 in kv:
            kv.pop(d)
        ts = sorted(kv)
        vs = [kv[t][0] for t in ts]
        ips = [kv[t][1] for t in ts]
        m = _pchip_tangents(ts, vs, d if loop and len(ts) > 1 else None)
        lim = rig.limits.get(b, {}).get("soft_deg") if ty == "rotation_delta_degrees" else None
        out = []
        for t in times:
            if len(ts) == 1:
                out.append(vs[0])
                continue
            if loop:
                i = max([j for j in range(len(ts)) if ts[j] <= t + 1e-9] or [len(ts) - 1])
                j = (i + 1) % len(ts)
                t0 = ts[i] if ts[i] <= t + 1e-9 else ts[i] - d
                h = (ts[j] - ts[i]) % d or d
            else:
                if t <= ts[0]:
                    out.append(vs[0]); continue
                if t >= ts[-1]:
                    out.append(vs[-1]); continue
                i = max(j for j in range(len(ts)) if ts[j] <= t + 1e-9)
                j = i + 1
                t0, h = ts[i], ts[j] - ts[i]
            u = min(max((t - t0) / h, 0.0), 1.0) if h > 0 else 0.0
            if ips[i] == "step":
                val = vs[i]
            elif ips[i] == "linear":
                val = vs[i] + (vs[j] - vs[i]) * u
            else:
                val = _hermite(vs[i], vs[j], m[i], m[j], h, u)
            if lim:
                val = min(max(val, min(lim[0], min(vs))), max(lim[1], max(vs)))     # never beyond the range the keys themselves use
            out.append(val)
        baked[(b, ty, ax)] = out
    for (b, ty, ax), out in baked.items():
        if ty == "position_delta_px":
            if ax == 1:
                xs = baked.get((b, ty, 0), [0.0] * len(times))
                clip["tracks"].setdefault(b, {})[ty] = [{"time_seconds": t, "value": [round(xs[i], 5), round(out[i], 5)], "interpolation": "linear"} for i, t in enumerate(times)]
            continue
        clip["tracks"].setdefault(b, {})[ty] = [{"time_seconds": t, "value": round(out[i], 5), "interpolation": "linear"} for i, t in enumerate(times)]
    if loop:
        for b, tr in clip["tracks"].items():
            for ty, ks in tr.items():
                ks[-1]["value"] = copy.deepcopy(ks[0]["value"])
    clip["metadata"]["authoring_interpolation"] = {"method": "PCHIP (monotone cubic Hermite)" + (", periodic" if loop else ""), "bake_fps": fps_b}
    return clip


def _eval(clip: dict, t: float) -> tuple:
    ev = A.evaluate(clip, t)
    return dict(ev["rotation_delta_degrees"]), {k: tuple(v) for k, v in ev["position_delta_px"].items()}


_FOOTDEF = None


def _foot_def():
    global _FOOTDEF
    if _FOOTDEF is None:
        _FOOTDEF = C.definition()
    return _FOOTDEF


def _ankle_for_contact(rig, side, phi_delta_total, anchor_ankle):
    """ankle position that keeps the foot's ground contact rolling correctly when the foot cannot be flat.
    phi_delta_total = foot global angle minus its rest global angle (deg). anchor_ankle = ankle position of the FLAT foot (lock).
    The pivot is the lowest point of the heel zone (dorsiflexed foot) or toe zone (plantarflexed): it keeps its flat-foot position."""
    fd = _foot_def()["sides"][side]
    bone = fd["bone"]
    rest_g = rig.globals({})[bone]
    a0 = math.atan2(rest_g[1][0], rest_g[0][0])
    a = a0 + math.radians(phi_delta_total)
    zone = fd["outline_local"]
    # the contact point of a rolling foot is the LOWEST point of the whole ground-facing outline after the rotation (heel side when the
    # toes go up, toe side when the heel goes up, or the middle of a rocker sole) - it keeps its flat-foot position: no slide, no dip
    flat = [(rest_g[0][0] * q[0] + rest_g[0][1] * q[1], rest_g[1][0] * q[0] + rest_g[1][1] * q[1]) for q in zone]
    rot = [(math.cos(a) * q[0] - math.sin(a) * q[1], math.sin(a) * q[0] + math.cos(a) * q[1]) for q in zone]
    i = max(range(len(zone)), key=lambda j: rot[j][1])
    return (anchor_ankle[0] + flat[i][0] - rot[i][0], anchor_ankle[1] + flat[i][1] - rot[i][1])


def _solve_roll(rig, side, rot, pos, anchor, extra):
    """stance foot whose global angle = rest + extra (deg; > 0 rolls onto the toe / heel up, < 0 onto the heel) as far as the foot's
    production range allows; ankle placed so that the pivot zone keeps its flat-foot position (anchor = flat-foot ankle lock)."""
    thigh, shin, foot = LEG[side]
    lo, hi = rig.limits[foot]["soft_deg"]
    ang = extra
    tgt = anchor if abs(extra) < 1e-9 else _ankle_for_contact(rig, side, extra, anchor)
    for _ in range(16):      # fixed point: ankle target <-> foot angle (the foot limit couples them); damped after the first steps
        r = A.solve_two_bone(rig, f"leg_{side}", tgt, rot, pos, "natural", True)
        upd = dict(r["rotation_delta_degrees"])
        anc = sum(float(dict(rot, **upd).get(a, 0.0)) for a in A.ancestors(rig, foot))
        fv = min(max(ang - anc, lo), hi)
        upd[foot] = fv
        actual = anc + fv
        ntgt = anchor if abs(actual) < 1e-9 else _ankle_for_contact(rig, side, actual, anchor)
        if math.dist(ntgt, tgt) < 0.02:
            break
        k = 1.0 if _ < 4 else 0.5
        tgt = (tgt[0] + k * (ntgt[0] - tgt[0]), tgt[1] + k * (ntgt[1] - tgt[1]))
    # guard: the foot limit couples the foot angle to the leg angles; if the fixed point did not settle, push the ankle up until no
    # outline point is below the ground line (the contact stays where it is, never through the floor)
    for _ in range(4):
        pen = C.foot_points(rig, dict(rot, **upd), pos)[side]["penetration_px"]
        if pen <= 0.05:
            break
        tgt = (tgt[0], tgt[1] - pen)
        r = A.solve_two_bone(rig, f"leg_{side}", tgt, rot, pos, "natural", True)
        upd.update(r["rotation_delta_degrees"])
        anc = sum(float(dict(rot, **upd).get(a, 0.0)) for a in A.ancestors(rig, foot))
        upd[foot] = min(max(ang - anc, lo), hi)
        actual = anc + upd[foot]
    return upd, r["error_px"], r["reachable"], actual


ROLLS = [0.0] + [float(x) for x in range(3, 46, 3)] + [float(-x) for x in range(3, 31, 3)]


def _solve_side(rig, side, rot, pos, target, foot_tilt=0.0, ref=None, deep=True, hold=False):
    """stance foot: flat when possible (sole on its ground line, ankle at the lock target). When the flat foot is out of reach or
    out of the foot's range, the foot ROLLS about its toe (heel off) or heel (toes up) by the smallest angle that makes the leg
    reach - the pivot keeps its locked position, so the contact does not slide. -> (rot updates, residual px, status)"""
    best = None
    thigh, shin, _f = LEG[side]

    refp = ref if ref else rot          # previous sample's solution (temporal coherence) or the authored pose

    def far_from_authored(u):
        return max(abs(float(u.get(b, 0.0)) - float(refp.get(b, 0.0))) for b in (thigh, shin))
    for extra in ROLLS:
        upd, err, reach, actual = _solve_roll(rig, side, rot, pos, target, extra + foot_tilt)
        key = (err > 0.5, round(err, 2) if err > 0.5 else 0.0, abs(extra))
        if best is None or key < best[0]:
            best = (key, upd, err, reach, actual)
        if err <= 0.5:
            break
    if deep and best[2] <= 0.5 and far_from_authored(best[1]) > (8.0 if ref else 20.0):
        # temporal coherence: several rolls reach (leg near its limits) - prefer the solution closest to the authored leg pose
        # (the authored keys are smooth in time, so the choice cannot flip between branches from one sample to the next)
        cands = [(far_from_authored(best[1]) + 0.2 * best[0][2], best)]
        near_bad = []
        for extra in ROLLS:
            upd, err, reach, actual = _solve_roll(rig, side, rot, pos, target, extra + foot_tilt)
            if err <= 0.5:
                cands.append((far_from_authored(upd) + 0.2 * abs(extra), ((False, 0.0, abs(extra)), upd, err, reach, actual)))
            elif hold and ref and err < 6.0:
                near_bad.append((far_from_authored(upd) + 0.2 * abs(extra), ((True, round(err, 2), abs(extra)), upd, err, reach, actual)))
        best = min(cands, key=lambda q: q[0])
        if hold and ref and best[0] > 25.0 and near_bad:
            # every exact solution would flip the leg to the other IK branch (> 25 deg jump between samples): keep the branch of the
            # previous sample and accept a small residual (< 6 px, reported as LIMIT_REACHED) instead of a visible snap
            nb = min(near_bad, key=lambda q: q[0])
            if nb[0] < 12.0:
                best = nb
        best = best[1]
    _, upd, err, reach, actual = best
    ex = None
    for e in ROLLS:
        if best[0][2] == abs(e) and err <= 0.5:
            ex = e
            break
    if ex is not None and abs(ex) > 1e-9:
        # continuous roll: bisect between the last failing roll (3 deg closer to flat) and the first reaching one, so the roll angle
        # is a continuous function of the target (no 3-degree steps -> no contact jitter between samples)
        lo_e, hi_e = ex - math.copysign(3.0, ex), ex
        for _ in range(7):
            mid = 0.5 * (lo_e + hi_e)
            u2, e2, r2, a2 = _solve_roll(rig, side, rot, pos, target, mid + foot_tilt)
            if e2 <= 0.5:
                hi_e, upd, err, reach, actual = mid, u2, e2, r2, a2
            else:
                lo_e = mid
    st = "OK" if err <= 0.5 else ("LIMIT_REACHED" if reach else "UNREACHABLE")
    if st == "OK" and abs(actual) > 1.0:
        st = "ROLL_TOE" if actual > 0 else "ROLL_HEEL"
    return upd, err, st


def foot_lock(clip: dict, spec: dict, rig: A.Rig, refine: bool = True) -> dict:
    d = clip["duration_seconds"]
    loop = clip["loop_mode"] == "loop"
    sv = spec.get("solver", {})
    lock_fps = int(sv.get("lock_fps", 120))
    margin = float(sv.get("lift_margin_px", 1.0))
    ramp = float(sv.get("ramp_s", 0.05))
    comp_x = bool(sv.get("root_x_comp", False))
    pol = rig.translation_policy("root")
    v = float(spec.get("virtual_speed_px_s", 0.0) or 0.0)
    cons = [dict(c, a=round(c["from"] * d, 6), b=round(c["to"] * d, 6)) for c in spec.get("contacts", []) if c.get("lock", True) and c.get("type", "PLANTED") == "PLANTED"]
    if loop:        # one contact split by the loop seam ([a, d] + [0, b]) is ONE wrapped interval with ONE anchor (no seam jump)
        for c1 in list(cons):
            for c2 in list(cons):
                if c1 is not c2 and c1 in cons and c2 in cons and c1["side"] == c2["side"] and abs(c1["b"] - d) < 1e-6 and abs(c2["a"]) < 1e-6:
                    c1["b"] = c2["b"]
                    cons.remove(c2)
    n = int(math.floor(d * lock_fps + 1e-9))
    times = sorted({round(i / lock_fps, 6) for i in range(n + 1)} | {round(d, 6)})
    rest_j = rig.joint_positions({})
    rest_ankle_y = {s: rest_j[LEG[s][2]]["start"][1] for s in LEG}
    # acquisition anchors (authored ankle x at the contact start, unless given explicitly)
    for c in cons:
        rot, pos = _eval(clip, c["a"])
        if c.get("anchor") == "rest":           # standing contact: the foot stays where it stands in the accepted rest pose
            c["x0"] = rest_j[LEG[c["side"]][2]]["start"][0] + float(c.get("dx", 0.0))
        else:                                   # stepping contact: lands where the authored pose puts it
            c["x0"] = c.get("x", rig.joint_positions(rot, pos)[LEG[c["side"]][2]]["start"][0])
        c["y0"] = rest_ankle_y[c["side"]] + float(c.get("lift_px", 0.0))
    log = {"lock_fps": lock_fps, "ramp_s": ramp, "virtual_speed_px_s": v, "samples": len(times), "locked_samples": 0, "status": {},
           "max_residual_px": {"near": 0.0, "far": 0.0}, "root_comp_px": [0.0, 0.0], "root_comp_samples": 0, "swing_lift_samples": 0,
           "root_raise_samples": 0}
    baked = {b: [] for s in LEG for b in LEG[s]}
    root_keys = []
    def solve_t(t, ref=None):
        rot, pos = _eval(clip, t)
        root = list(pos.get("root", (0.0, 0.0)))
        locks = {}
        for c in cons:
            s = c["side"]
            if _in(t, c["a"], c["b"], d, loop):
                w = 1.0
            else:                                           # ramps just outside the interval (approach / release)
                pre = c["a"] - t if c["a"] >= t else (c["a"] + d - t if loop else 1e9)
                post = t - c["b"] if t >= c["b"] else (t + d - c["b"] if loop else 1e9)
                w = max(smooth(1 - pre / ramp) if pre < ramp else 0.0, smooth(1 - post / ramp) if post < ramp else 0.0)
            if w <= 0.0:
                continue
            if _in(t, c["a"], c["b"], d, loop):
                el = _elapsed(t, c["a"], d)
            elif (c["a"] - t) % d < ramp + 1e-9:
                el = 0.0                                    # approach: aim at the landing spot
            else:
                el = _elapsed(c["b"], c["a"], d)            # release: hold the take-off spot
            tgt = (c["x0"] - v * el, c["y0"])
            if s not in locks or w > locks[s][1]:
                locks[s] = (tgt, w, c.get("tilt", 0.0), el)
        if locks:
            log["locked_samples"] += 1

            def solve_all(rpos, deep=True):
                p = dict(pos, root=tuple(rpos))
                out, worst, sts = {}, 0.0, {}
                for s, (tgt, w, tilt, el_) in locks.items():
                    # branch hold only well inside a stance (never at acquisition, where the leg legitimately changes pose fast)
                    upd, err, st = _solve_side(rig, s, dict(rot, **out), p, tgt, tilt, ref, deep, hold=w >= 1.0 and el_ > 1.5 * ramp)
                    out.update(upd)
                    worst = max(worst, err * (1.0 if w >= 1.0 else 0.0))
                    sts[s] = (st, err, w)
                return out, worst, sts
            best = (root, *solve_all(root))
            if best[2] > 0.5 and sv.get("root_comp", True):
                # 1) analytic: lower (or raise) the visual root just enough for every fully locked ankle target to be within reach
                p0 = dict(pos, root=tuple(root))
                g = rig.joint_positions(rot, p0)
                need = []
                for s_, (tgt, w, _, _el) in locks.items():
                    if w < 1.0:
                        continue
                    hip = g[LEG[s_][0]]["start"]
                    le = math.dist(rest_j[LEG[s_][0]]["start"], rest_j[LEG[s_][1]]["start"])
                    lf = math.dist(rest_j[LEG[s_][1]]["start"], rest_j[LEG[s_][2]]["start"])
                    dmax, dmin = le + lf - 0.05, abs(le - lf) + 0.05
                    dx, dist = tgt[0] - hip[0], math.dist(hip, tgt)
                    if dist > dmax and abs(dx) < dmax:
                        need.append((tgt[1] - math.sqrt(dmax * dmax - dx * dx)) - hip[1])          # > 0: lower the body
                    elif dist < dmin:
                        need.append((tgt[1] - math.sqrt(max(dmin * dmin - dx * dx, 0.0))) - hip[1])
                cands = [root]
                if need:
                    dy = max(need)
                    cands.append([root[0], min(max(root[1] + dy, pol["y_px"][0]), pol["y_px"][1])])
                for rp in cands[1:]:
                    o, wr, st = solve_all(rp)
                    if wr < best[2]:
                        best = (rp, o, wr, st)
                # 2) joint limits (LIMIT_REACHED): smallest offset on a 1 px grid (x too when allowed) that brings the residual under 0.5 px
                if best[2] > 0.5:
                    # coarse-to-fine (4 px grid, then 1 px around the best) instead of a full 1 px grid: same optimum class, ~10x cheaper
                    base = best[0]

                    def cand(dx, dy):
                        rp = [min(max(base[0] + dx, pol["x_px"][0]), pol["x_px"][1]), min(max(base[1] + dy, pol["y_px"][0]), pol["y_px"][1])]
                        o, wr, st = solve_all(rp, False)
                        cont = max([abs(float(o.get(b, 0.0)) - float(ref.get(b, 0.0))) for b in o if b in ref] or [0.0]) if ref else 0.0
                        return (round(wr, 3) > 0.5, round(wr, 3) if round(wr, 3) > 0.5 else 0.0, abs(rp[0] - root[0]) + abs(rp[1] - root[1]) + 2.0 * cont, rp)
                    grid = [cand(dx, dy) for dy in range(-40, 41, 4) for dx in (range(-12, 13, 4) if comp_x else (0,))]
                    grid.sort(key=lambda q: q[:3])
                    g0 = grid[0][3]
                    fine = [cand(g0[0] - base[0] + dx, g0[1] - base[1] + dy) for dy in range(-3, 4) for dx in (range(-3, 4) if comp_x else (0,))]
                    fine.sort(key=lambda q: q[:3])
                    o, wr, stt = solve_all(fine[0][3], True)
                    if wr < best[2]:
                        best = (fine[0][3], o, wr, stt)
                if abs(best[0][1] - root[1]) + abs(best[0][0] - root[0]) > 1e-9:
                    log["root_comp_samples"] += 1
                    log["root_comp_px"] = [round(max(log["root_comp_px"][0], abs(best[0][0] - root[0])), 3), round(max(log["root_comp_px"][1], abs(best[0][1] - root[1])), 3)]
            root, sol, _, sts = best
            for s, (st, err, w) in sts.items():
                for b in LEG[s]:
                    rot[b] = (1 - w) * float(rot.get(b, 0.0)) + w * sol[b]
                if w >= 1.0:
                    log["max_residual_px"][s] = round(max(log["max_residual_px"][s], err), 4)
                    log["status"][st] = log["status"].get(st, 0) + 1
        # no foot below its ground line on any sample (locked feet are already on it)
        p = dict(pos, root=tuple(root))
        fp = C.foot_points(rig, rot, p)
        pen = {s: fp[s]["penetration_px"] for s in fp}
        full = {s for s, l in locks.items() if l[1] >= 1.0}
        free = [s for s in pen if pen[s] > 1e-6 and s not in full]
        body = bool(sv.get("slide_ground_profile") or sv.get("airborne_body_ground"))
        if len(free) == 2 or (body and free and not full):
            # body-low motions (slide / dive landing): the WHOLE visual root rises by the deepest penetration (no IK fold of a leg
            # that lies on the pitch); standing motions: raise by the smaller one and lift the other foot with IK
            dy = max(pen[s_] for s_ in free) if body else min(pen.values())
            root[1] = max(root[1] - dy, pol["y_px"][0])
            log["root_raise_samples"] += 1
            p = dict(pos, root=tuple(root))
            fp = C.foot_points(rig, rot, p)
            pen = {s: fp[s]["penetration_px"] for s in fp}
            free = [s for s in pen if pen[s] > 1e-6 and s not in full]
        for s in free:
            foot = LEG[s][2]
            glob = sum(float(rot.get(a, 0.0)) for a in A.ancestors(rig, foot)) + float(rot.get(foot, 0.0))
            for _ in range(8):                               # lift the free foot vertically, keeping its global angle (no toe dip)
                ank = rig.joint_positions(rot, p)[foot]["start"]
                r = A.solve_two_bone(rig, f"leg_{s}", (ank[0], ank[1] - pen[s] - margin), rot, p, "natural", True)
                rot.update(r["rotation_delta_degrees"])
                lo, hi = rig.limits[foot]["soft_deg"]
                rot[foot] = min(max(glob - sum(float(rot.get(a, 0.0)) for a in A.ancestors(rig, foot)), lo), hi)
                pen[s] = C.foot_points(rig, rot, p)[s]["penetration_px"]
                if pen[s] <= 1e-6:
                    break
            log["swing_lift_samples"] += 1
            if pen[s] > 0.5:
                log.setdefault("swing_unresolved", []).append({"t": t, "side": s, "penetration_px": round(pen[s], 3)})
        return {b: round(float(rot.get(b, 0.0)), 5) for s in LEG for b in LEG[s]}, [round(root[0], 4), round(root[1], 4)]

    def lock_weight(t):
        w = 0.0
        for c in cons:
            if _in(t, c["a"], c["b"], d, loop):
                return 1.0
            pre = c["a"] - t if c["a"] >= t else (c["a"] + d - t if loop else 1e9)
            post = t - c["b"] if t >= c["b"] else (t + d - c["b"] if loop else 1e9)
            w = max(w, 1.0 if pre < ramp or post < ramp else 0.0)
        return w
    order = list(times)
    if loop:
        # solve the cycle in time order starting where NO foot is locked (flight / both swinging): every stance is then solved
        # from acquisition to release with one coherent IK branch, and the seam falls on authored (free) motion
        free = [t for t in times[:-1] if lock_weight(t) == 0.0]
        if free:
            k = times.index(free[len(free) // 2])
            order = times[k:-1] + times[:k]
            log["loop_solve_start_s"] = times[k]
        else:
            log["loop_solve_start_s"] = None          # no free sample: fall back to a second pass seeded with the last solution
    samples = {}
    prev = None
    for t in order:                         # in time order: each sample is solved next to the previous solution (no branch flips)
        samples[t] = solve_t(t, prev)
        prev = samples[t][0]
    if loop:
        if log.get("loop_solve_start_s") is None:
            prev = samples[order[-1]][0]
            for t in order:
                samples[t] = solve_t(t, prev)
                prev = samples[t][0]
        samples[times[-1]] = samples[times[0]]     # t = d is the same instant as t = 0

    def write_tracks():
        ts = sorted(samples)
        for b in baked:
            clip["tracks"].setdefault(b, {})["rotation_delta_degrees"] = [{"time_seconds": t, "value": samples[t][0][b], "interpolation": "linear"} for t in ts]
        clip["tracks"].setdefault("root", {})["position_delta_px"] = [{"time_seconds": t, "value": samples[t][1], "interpolation": "linear"} for t in ts]
        if loop:        # exact seam
            for b in list(baked) + ["root"]:
                tr = clip["tracks"][b]["rotation_delta_degrees" if b != "root" else "position_delta_px"]
                tr[-1]["value"] = copy.deepcopy(tr[0]["value"])
    write_tracks()
    # adaptive refinement: linear interpolation between baked samples can dip a fast foot below its ground line between keys.
    # Probe each key interval at 1/4, 1/2, 3/4; where a foot penetrates > 0.25 px, solve that time exactly and insert it (<= 4 passes).
    log["refined_samples"] = 0
    for _ in range(4 if refine else 0):
        ts = sorted(samples)
        add = []
        for a, b in zip(ts, ts[1:]):
            for f in (0.25, 0.5, 0.75):
                tm = round(a + (b - a) * f, 7)
                ev = A.evaluate(clip, tm)
                fp = C.foot_points(rig, ev["rotation_delta_degrees"], {k: tuple(v) for k, v in ev["position_delta_px"].items()})
                if max(fp[s]["penetration_px"] for s in fp) > 0.25:
                    add.append(tm)
        if not add:
            break
        for tm in add:
            if tm not in samples:
                left = max(x for x in samples if x < tm)
                right = min(x for x in samples if x > tm)
                samples[tm] = solve_t(tm, samples[left][0])
                # keep the branch of BOTH neighbours: if the left-seeded solution disagrees with the right neighbour, re-seed from it
                if max(abs(samples[tm][0][b] - samples[right][0][b]) for b in samples[tm][0]) > 25.0 and max(abs(samples[left][0][b] - samples[right][0][b]) for b in samples[tm][0]) < 25.0:
                    samples[tm] = solve_t(tm, samples[right][0])
        log["refined_samples"] += len(add)
        write_tracks()
    return log


def socket_world(rig: A.Rig, clip: dict, t: float, socket: str) -> list:
    sk = json.loads(BALL_DEF.read_text())["sockets"][socket]
    rot, pos = _eval(clip, t)
    g = rig.globals(rot, pos)
    q = A.apply(g[sk["bone"]], sk["local"])
    return [round(q[0], 3), round(q[1], 3)]


def generate_clip(spec: dict, rig: A.Rig | None = None) -> dict:
    rig = rig or A.Rig()
    orig = spec
    d = float(spec["duration_seconds"])
    loop = bool(spec.get("loop", False))
    edge_fit = None
    if int(spec.get("solver", {}).get("version", 1)) >= 2 and spec.get("solver", {}).get("edge_key_fit") and not loop:
        import contact_v2
        if spec.get("virtual_accel_px_s2") == "auto":     # constant body acceleration that brings the planted foot to its authored push-off
            c0 = max([c for c in spec["contacts"] if c.get("type", "PLANTED") == "PLANTED"], key=lambda c: c["to"] - c["from"])
            rc = authored_clip_v2(spec, rig)
            rot0, pos0 = _eval(rc, c0["from"] * d)
            rot1, pos1 = _eval(rc, c0["to"] * d)
            x_a = A.Rig.joint_positions(rig, rot0, pos0)[LEG[c0["side"]][2]]["start"][0] if c0.get("anchor") != "rest" else rig.joint_positions({})[LEG[c0["side"]][2]]["start"][0]
            x_b = rig.joint_positions(rot1, pos1)[LEG[c0["side"]][2]]["start"][0]
            t0_, t1_ = c0["from"] * d, c0["to"] * d
            spec = dict(spec, virtual_accel_px_s2=round(max(0.0, 2.0 * (x_a - x_b) / max(t1_ * t1_ - t0_ * t0_, 1e-6)), 3))
        spec, edge_fit = contact_v2.fit_edge_keys(spec, rig)
    clip = authored_clip_v2(spec, rig) if int(spec.get("solver", {}).get("version", 1)) >= 2 else authored_clip(spec, rig)
    if spec.get("virtual_speed_px_s") == "auto":        # stride implied by the authored stance poses of the first PLANTED near contact
        c = next(c for c in spec["contacts"] if c["side"] == "near" and c.get("type", "PLANTED") == "PLANTED")
        x = []
        for tn in (c["from"], c["to"]):
            rot, pos = _eval(clip, tn * d)
            x.append(rig.joint_positions(rot, pos)["foot_near"]["start"][0])
        span = ((c["to"] - c["from"]) % 1.0 or 1.0) * d
        spec = dict(spec, virtual_speed_px_s=round(max(0.0, (x[0] - x[1]) / span), 3))
    sver = int(spec.get("solver", {}).get("version", 1))
    if not spec.get("solver", {}).get("enabled", True):
        solver = {"disabled": True}
    elif sver >= 2:                                    # Module 08.1 contact-continuity solver (contact_v2.py)
        import contact_v2
        solver = contact_v2.foot_lock_v2(clip, spec, rig)
        if spec.get("solver", {}).get("edge_blend"):    # Module 08.2 Golden Six opt-in (golden_v3.py); absent for every other clip
            import golden_v3
            solver["edge_blend"] = golden_v3.edge_blend(clip, spec, rig)
    else:
        solver = foot_lock(clip, spec, rig)
    # ---- events
    ev_ids = []
    def add(eid, tn, bone=None, payload=None):
        t = round(min(max(tn * d, 0.0), d), 6)
        if loop and t >= d - 1e-9:
            t = 0.0
        A.add_event(clip, eid, t, payload or {}, bone)
        ev_ids.append((eid, t))
    for c in spec.get("contacts", []):
        if c.get("events", True) and c.get("type", "PLANTED") in ("PLANTED", "TOE_CONTACT", "HEEL_CONTACT", "SLIDE"):
            full_cycle = loop and c["from"] <= 1e-9 and c["to"] >= 1.0 - 1e-9          # foot never leaves the ground: no contact events
            if full_cycle:
                continue
            if not (not loop and c["from"] <= 1e-9):          # a once-clip that STARTS planted inherits the contact (no event at 0)
                add(f"foot_contact_{c['side']}", c["from"], LEG[c["side"]][2], {"contact_side": c["side"], "contact_type": c.get("type", "PLANTED")})
            if not (not loop and c["to"] >= 1.0 - 1e-9):
                add(f"foot_release_{c['side']}", c["to"], LEG[c["side"]][2], {"contact_side": c["side"]})
    for e in spec.get("events", []):
        pl = dict(e.get("payload", {}))
        pl.setdefault("action_id", spec.get("action_id", spec["motion_id"]))
        if e.get("socket"):
            pl["socket_id"] = e["socket"]
            pl["contact_position"] = socket_world(rig, clip, round(e["t"] * d, 6), e["socket"])
        add(e["id"], e["t"], e.get("bone"), pl)
    if not loop:
        add("animation_finished", 1.0, None, {"action_id": spec.get("action_id", spec["motion_id"])})
    # ---- metadata
    md = clip["metadata"]
    md["generator"] = GENERATOR if sver < 2 else (GENERATOR_V2 if not spec.get("solver", {}).get("edge_blend") else GENERATOR_V3)
    md["spec_id"] = spec["motion_id"]
    md["spec_sha256"] = spec_hash(orig)
    md["motion_type"] = spec.get("motion_type")
    md["priority"] = spec.get("priority")
    md["phases"] = [{"name": p["name"], "from": round(p["from"] * d, 6), "to": round(p["to"] * d, 6), "from_norm": p["from"], "to_norm": p["to"]} for p in spec.get("phases", [])]
    md["contacts"] = [{"side": c["side"], "from": round(c["from"] * d, 6), "to": round(c["to"] * d, 6), "type": c.get("type", "PLANTED"),
                       "lock": c.get("lock", True)} for c in spec.get("contacts", [])]
    # wrapped loop intervals are stored as two plain intervals (runtime / validators read plain [from, to] ranges)
    plain = []
    for c in md["contacts"]:
        if c["from"] > c["to"]:
            plain += [dict(c, to=round(d, 6)), dict(c, **{"from": 0.0})]
        else:
            plain.append(c)
    md["contacts"] = plain
    md["interrupt"] = spec.get("interrupt", {"locomotion": "interruptible"} if loop else {})
    md["root_motion"] = {"mode": "in_place", "visual_offset_px": spec.get("visual_offset_note", "root offset keys only (visual); logical position untouched")}
    if spec.get("virtual_speed_px_s"):
        cn = [c for c in spec.get("contacts", []) if c["side"] == "near" and c.get("type", "PLANTED") == "PLANTED"]
        md["locomotion"] = {"virtual_speed_px_s": spec["virtual_speed_px_s"], "contact_phase_near": cn[0]["from"] if cn else 0.0,
                            "stride_px": round(spec["virtual_speed_px_s"] * d, 3), "note": "authoring metadata only, not the gameplay movement speed"}
    if spec.get("ball"):
        b = dict(spec["ball"])
        tb = round(b["t"] * d, 6)
        b["time_seconds"] = tb
        b["contact_position"] = socket_world(rig, clip, tb, b["socket"])
        md["ball_contact"] = b
    md["solver"] = solver
    if edge_fit is not None:
        md["edge_key_fit"] = edge_fit
    if spec.get("virtual_accel_px_s2"):
        md["virtual_accel_px_s2"] = spec["virtual_accel_px_s2"]
    md["transition_profile"] = spec.get("transition_profile")
    md["supported_directions"] = ["right_3_4", "mirrored_left_3_4 (preview, horizontal flip)"]
    md["recommended_speed_range"] = spec.get("speed_range", [0.8, 1.25])
    co = (spec.get("golden_profile") or {}).get("cycle_rotate")
    if co is not None and loop:                         # Module 08.2 opt-in: loop seam placement on the finished cycle
        import golden_v3
        golden_v3.rotate_loop(clip, spec, float(co["delta_s"]))
        for e in clip["events"]:
            if e.get("payload", {}).get("contact_position") is not None and e.get("payload", {}).get("socket_id"):
                e["payload"]["contact_position"] = socket_world(rig, clip, e["time_seconds"], e["payload"]["socket_id"])
    return A.canonical(clip)


def write_clip(clip: dict, path: Path) -> None:
    A.save(clip, path)


if __name__ == "__main__":
    spec = json.loads(Path(sys.argv[1]).read_text())
    c = generate_clip(spec)
    print(json.dumps(A.validate(c)["status"]), json.dumps(c["metadata"]["solver"]))
