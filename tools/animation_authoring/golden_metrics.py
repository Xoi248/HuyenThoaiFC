#!/usr/bin/env python3
"""Module 08.2 - Golden Six measurement library (shared by the audit, the per-clip gates, the tests and the report).

Every metric here is a MEASUREMENT on a canonical clip; nothing modifies a clip. Historical metrics are re-implemented verbatim
(F11/F12: tests/animation/football_python_tests.py, F27: anim_core.validate W_LOOP_VELOCITY) and cross-checked against the originals
by tests G05/G11 (same numbers on the same clip). New metrics carry their own version id ("boundary_v1", "seam_v1").

  FastClip        bisect-based evaluator, numerically identical to anim_core.evaluate (linear / step / smooth keys)
  f11_snap        F11/F12 verbatim: 25 ankle samples at 1/240 s around a PLANTED boundary, snap = max |step_k - step_k-1|,
                  FAIL when snap > max(3 px, 2.5 x median step)
  boundary_v1     left / right limits (position, velocity, acceleration) of the ankle at the boundary, max step at
                  dt = 1/30 .. 1/480 s, and the classification asked by spec 08.2 s10:
                    POSITION_DISCONTINUITY  |p(tb+) - p(tb-)| > 0.05 px (a true jump: does not shrink with dt)
                    VELOCITY_DISCONTINUITY  |v(tb+) - v(tb-)| > max(60 px/s, 3 x median kink at the neighbouring baked keys)
                    ROOT_POP                root offset jump or root velocity jump at the boundary
                    IK_TARGET_JUMP          leg joint velocity jump > max(360 deg/s, 3 x neighbouring key kink)
                    FAST_VALID_MOTION       continuous (C1) but the ankle moves fast (max step large, shrinks ~linearly with dt)
                    SMOOTH                  none of the above
  seam_v1         loop seam: F27 verbatim value + per-bone left/right velocity at h = 1/30 .. 1/480, the bone that dominates,
                  and the same F27 quantity evaluated at every other 1/60 s phase (is the seam special or is the motion fast there)"""
from __future__ import annotations

import bisect
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import anim_core as A  # noqa: E402

LEGB = {"near": ("thigh_near", "shin_near", "foot_near"), "far": ("thigh_far", "shin_far", "foot_far")}
DTS = {"1/30": 1 / 30, "1/60": 1 / 60, "1/120": 1 / 120, "1/240": 1 / 240, "1/480": 1 / 480}


def _smooth(u):
    return u * u * (3 - 2 * u)


class FastClip:
    """same semantics as anim_core.eval_keys: value of key i, interpolated toward key i+1 by key i's interpolation mode"""

    def __init__(self, clip: dict):
        self.clip = clip
        self.d = float(clip["duration_seconds"])
        self.loop = clip.get("loop_mode") == "loop"
        self.rt, self.pt = {}, {}
        for b, tr in clip.get("tracks", {}).items():
            if tr.get("rotation_delta_degrees"):
                ks = sorted(tr["rotation_delta_degrees"], key=lambda k: k["time_seconds"])
                self.rt[b] = ([k["time_seconds"] for k in ks], [float(k["value"]) for k in ks], [k.get("interpolation", "linear") for k in ks])
            if tr.get("position_delta_px"):
                ks = sorted(tr["position_delta_px"], key=lambda k: k["time_seconds"])
                self.pt[b] = ([k["time_seconds"] for k in ks], [list(map(float, k["value"])) for k in ks], [k.get("interpolation", "linear") for k in ks])

    @staticmethod
    def _ev(ts, vs, ips, t, vec):
        if t <= ts[0]:
            return vs[0]
        if t >= ts[-1]:
            return vs[-1]
        i = bisect.bisect_right(ts, t) - 1
        a, b = ts[i], ts[i + 1]
        u = (t - a) / (b - a) if b > a else 0.0
        m = ips[i]
        if m == "step":
            return vs[i]
        if m == "smooth":
            u = _smooth(u)
        if vec:
            return [x + (y - x) * u for x, y in zip(vs[i], vs[i + 1])]
        return vs[i] + (vs[i + 1] - vs[i]) * u

    def wrap(self, t):
        return (t % self.d) if self.loop else min(max(t, 0.0), self.d)

    def at(self, t, wrap=True):
        t = self.wrap(t) if wrap else min(max(t, 0.0), self.d)
        rot = {b: self._ev(*v, t, False) for b, v in self.rt.items()}
        pos = {b: tuple(self._ev(*v, t, True)) for b, v in self.pt.items()}
        return rot, pos


def ankle(rig, fc: FastClip, t, side, wrap=True):
    rot, pos = fc.at(t, wrap)
    return rig.joint_positions(rot, pos)[f"foot_{side}"]["start"]


def f11_snap(rig, fc: FastClip, tb, side):
    """verbatim Module 08 F11/F12 rule"""
    d = fc.d
    pts = []
    for k in range(-12, 13):
        t = (tb + k / 240.0) % d if fc.loop else min(max(tb + k / 240.0, 0.0), d)
        pts.append(ankle(rig, fc, t, side, wrap=False))
    steps = [math.dist(pts[j], pts[j - 1]) for j in range(1, len(pts))]
    acc = [abs(steps[j] - steps[j - 1]) for j in range(1, len(steps))]
    med = sorted(steps)[len(steps) // 2]
    snap = max(acc)
    return round(snap, 3), round(med, 3), snap > max(3.0, 2.5 * med)


def planted_boundaries(clip):
    """every PLANTED lock boundary tested by F11/F12 (same filter as the historical test)"""
    d = clip["duration_seconds"]
    out = []
    for con in clip["metadata"].get("contacts", []):
        if con.get("type", "PLANTED") != "PLANTED" or not con.get("lock", True):
            continue
        for edge, tb in (("acquire", con["from"]), ("release", con["to"])):
            if (tb <= 1e-6 or tb >= d - 1e-6) and clip["loop_mode"] != "loop":
                continue
            out.append((edge, con["side"], tb))
    return out


def _deriv(f, t, h, side):
    """one-sided derivatives toward `side` (-1 left, +1 right): value, velocity, acceleration"""
    p0 = f(t)
    p1 = f(t + side * h)
    p2 = f(t + side * 2 * h)
    v = [side * (b - a) / h for a, b in zip(p0, p1)]
    acc = [(c - 2 * b + a) / (h * h) for a, b, c in zip(p0, p1, p2)]
    return p0, v, acc


def boundary_v1(rig, fc: FastClip, tb, side, edge):
    d = fc.d
    eps = 1e-6

    def tt(t):
        return (t % d) if fc.loop else min(max(t, 0.0), d)

    def ank(t):
        return ankle(rig, fc, tt(t), side, wrap=False)

    def legq(t):
        rot, _ = fc.at(tt(t), wrap=False)
        return [rot.get(b, 0.0) for b in LEGB[side]]

    def root(t):
        _, pos = fc.at(tt(t), wrap=False)
        return list(pos.get("root", (0.0, 0.0)))
    h = 1 / 960.0
    lp, lv, la = _deriv(ank, tb - eps, h, -1)
    rp, rv, ra = _deriv(ank, tb + eps, h, +1)
    _, qlv, _ = _deriv(legq, tb - eps, h, -1)
    _, qrv, _ = _deriv(legq, tb + eps, h, +1)
    rlp, rlv, _ = _deriv(root, tb - eps, h, -1)
    rrp, rrv, _ = _deriv(root, tb + eps, h, +1)
    jump = math.dist(lp, rp)
    dv = math.dist(lv, rv)
    dq = max(abs(a - b) for a, b in zip(qlv, qrv))
    droot = math.dist(rlp, rrp)
    drootv = math.dist(rlv, rrv)
    steps = {}
    for name, dt in DTS.items():
        span = max(1, int(round(0.05 / dt)))
        pts = [ank(tb + k * dt) for k in range(-span, span + 1)]
        st = [math.dist(pts[j], pts[j - 1]) for j in range(1, len(pts))]
        steps[name] = {"max_step_px": round(max(st), 3), "median_step_px": round(sorted(st)[len(st) // 2], 3)}
    speed = max(math.hypot(*lv), math.hypot(*rv))
    # baked clips are piecewise linear (120 / 240 Hz keys): every key is a small velocity kink of size ~ accel x key interval.
    # A boundary is a velocity discontinuity only if its kink stands out from the kinks at the neighbouring keys (>= 3 x their median,
    # and above an absolute floor). Same rule for the leg joint velocity and the root.
    kts = fc.rt.get(LEGB[side][0], ([], [], []))[0]
    nb_dv, nb_dq, nb_dr = [], [], []
    for kt in kts:
        dist = abs(kt - tb) if not fc.loop else min(abs(kt - tb), d - abs(kt - tb))
        if 1e-5 < dist <= 0.025:
            _, a1, _ = _deriv(ank, kt - eps, h, -1)
            _, b1, _ = _deriv(ank, kt + eps, h, +1)
            nb_dv.append(math.dist(a1, b1))
            _, a2, _ = _deriv(legq, kt - eps, h, -1)
            _, b2, _ = _deriv(legq, kt + eps, h, +1)
            nb_dq.append(max(abs(x - y) for x, y in zip(a2, b2)))
            _, a3, _ = _deriv(root, kt - eps, h, -1)
            _, b3, _ = _deriv(root, kt + eps, h, +1)
            nb_dr.append(math.dist(a3, b3))

    def med(x):
        return sorted(x)[len(x) // 2] if x else 0.0
    ref_dv, ref_dq, ref_dr = med(nb_dv), med(nb_dq), med(nb_dr)
    cls = []
    if jump > 0.05:
        cls.append("POSITION_DISCONTINUITY")
    if dv > max(60.0, 3.0 * ref_dv):
        cls.append("VELOCITY_DISCONTINUITY")
    if droot > 0.05 or drootv > max(60.0, 3.0 * ref_dr):
        cls.append("ROOT_POP")
    if dq > max(360.0, 3.0 * ref_dq):
        cls.append("IK_TARGET_JUMP")
    if not cls:
        cls.append("FAST_VALID_MOTION" if speed > 400.0 else "SMOOTH")
    rot, pos = fc.at(tt(tb), wrap=False)
    import contacts as C
    fp = C.foot_points(rig, rot, pos)
    return {"edge": edge, "side": side, "t": round(tb, 6), "metric_version": "boundary_v1",
            "left_limit_px": [round(x, 3) for x in lp], "right_limit_px": [round(x, 3) for x in rp], "position_jump_px": round(jump, 4),
            "velocity_left_px_s": [round(x, 1) for x in lv], "velocity_right_px_s": [round(x, 1) for x in rv], "velocity_jump_px_s": round(dv, 2),
            "accel_left_px_s2": [round(x) for x in la], "accel_right_px_s2": [round(x) for x in ra],
            "leg_joint_velocity_jump_deg_s": round(dq, 2),
            "neighbour_key_kink_median": {"ankle_velocity_px_s": round(ref_dv, 2), "leg_joint_velocity_deg_s": round(ref_dq, 2), "root_velocity_px_s": round(ref_dr, 2)}, "root_jump_px": round(droot, 4), "root_velocity_jump_px_s": round(drootv, 2),
            "root_px": [round(x, 3) for x in rrp], "leg_pose_deg": {b: round(rot.get(b, 0.0), 3) for b in LEGB[side]},
            "ankle_speed_px_s": round(speed, 1), "ground_penetration_px": round(fp[side]["penetration_px"], 4),
            "sole_px": [round(x, 3) for x in fp[side]["lowest"]], "world_contact_note": "character-local source px; world = local + virtual displacement (in-place clip)",
            "max_step_by_dt": steps, "classes": cls,
            "true_discontinuity": any(c in cls for c in ("POSITION_DISCONTINUITY", "VELOCITY_DISCONTINUITY", "ROOT_POP", "IK_TARGET_JUMP"))}


def f27(clip):
    """verbatim anim_core F27 quantity (h = 1/authoring_fps)"""
    w = [x for x in A.validate(clip)["warnings"] if x["code"] == "W_LOOP_VELOCITY"]
    fc = FastClip(clip)
    return seam_quantity(fc, 0.0, 1.0 / float(clip["authoring_fps"]))[0], bool(w)


def seam_quantity(fc: FastClip, t0, h):
    """|v_fwd(t0) - v_bwd(t0)| max over bones (F27 formula, evaluated at an arbitrary phase t0 of a loop)"""
    d = fc.d
    if t0 <= 1e-12:
        a, _ = fc.at(0.0, wrap=False)
        b, _ = fc.at(d, wrap=False)
        v0, _ = fc.at(min(h, d), wrap=False)
        v1, _ = fc.at(max(d - h, 0.0), wrap=False)
    else:
        a, _ = fc.at(t0)
        b = a
        v0, _ = fc.at(t0 + h)
        v1, _ = fc.at(t0 - h)
    per = {}
    for k in set(v0) | set(v1):
        per[k] = abs((v0.get(k, 0.0) - a.get(k, 0.0)) / h - (b.get(k, 0.0) - v1.get(k, 0.0)) / h)
    m = max(per.values()) if per else 0.0
    return m, per


def seam_v1(clip):
    fc = FastClip(clip)
    d = fc.d
    out = {"metric_version": "seam_v1", "duration_s": d}
    val, per = seam_quantity(fc, 0.0, 1.0 / float(clip["authoring_fps"]))
    out["f27_deg_s"] = round(val, 2)
    out["f27_threshold_deg_s"] = 360.0
    out["f27_pass"] = val <= 360.0
    top = sorted(per.items(), key=lambda kv: -kv[1])[:5]
    out["f27_top_bones"] = [[b, round(v, 1)] for b, v in top]
    out["by_h"] = {}
    for name, h in DTS.items():
        v, p = seam_quantity(fc, 0.0, h)
        out["by_h"][name] = round(v, 2)
    # same quantity along the cycle (h = 1/30): where does the seam sit in the distribution?
    ph = []
    n = int(round(d * 60))
    for i in range(1, n):
        ph.append(seam_quantity(fc, i / 60.0, 1 / 30.0)[0])
    out["cycle_profile_1_30"] = {"median": round(sorted(ph)[len(ph) // 2], 1), "max": round(max(ph), 1),
                                 "seam_rank_pct": round(100.0 * sum(1 for x in ph if x < val) / max(len(ph), 1), 1)}
    # pose continuity + root drift
    a, pa = fc.at(0.0, wrap=False)
    b, pb = fc.at(d, wrap=False)
    out["pose_gap_deg"] = round(max([abs(a.get(k, 0) - b.get(k, 0)) for k in set(a) | set(b)] or [0.0]), 5)
    ra, rb = pa.get("root", (0, 0)), pb.get("root", (0, 0))
    out["root_drift_px"] = [round(rb[0] - ra[0], 5), round(rb[1] - ra[1], 5)]
    return out


def golden_subset_f11(rig, clip):
    fc = FastClip(clip)
    rows = []
    for edge, side, tb in planted_boundaries(clip):
        snap, med, fail = f11_snap(rig, fc, tb, side)
        rows.append({"edge": edge, "side": side, "t": round(tb, 6), "snap_px": snap, "median_step_px": med,
                     "threshold_px": round(max(3.0, 2.5 * med), 3), "fail": fail})
    return rows
