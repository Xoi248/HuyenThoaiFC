#!/usr/bin/env python3
"""Module 08.3 - offline replica of the runtime transition (AnimPlayer crossfade / ground_aware_v3 / phase_match / dest_window)
and of the Golden transition metric V2 (tests/animation/run_golden_tests_082.gd, formula unchanged).

Purpose: AUDIT and DESIGN only (fast search of bridge parameters). The reported numbers always come from Godot
(tests/animation/run_golden_tests_083.gd); test T05 checks that this replica reproduces the Godot 08.2 numbers.

Points / metric (verbatim from run_golden_tests_082.gd):
  points            foot_near, foot_far, pelvis, head bone origins (character space)
  excess_step       |p(k)-p(k-1)| of the blended character minus max(step of source-alone, step of destination-alone), per 1/60 s tick,
                    over ticks k*1/60 <= blend + 0.12 (first compared tick k = 1)
  root_pop          |ground_dy(k) - ground_dy(k-1)| over the same ticks
  planted_drift     excess of a foot point while BOTH clips declare that side PLANTED
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import anim_core as A  # noqa: E402
import contacts as C  # noqa: E402
from golden_metrics import FastClip  # noqa: E402

REG = ROOT / "assets/animations/registry/football_animation_registry_v3.json"
POINTS = ["foot_near", "foot_far", "pelvis", "head"]
MATRIX = [("idle", "walk"), ("walk", "idle"), ("walk", "run"), ("run", "walk"), ("run", "sprint"), ("sprint", "run"), ("run", "idle"),
          ("idle", "short_pass"), ("run", "short_pass"), ("short_pass", "idle"), ("short_pass", "run"), ("idle", "normal_shot"),
          ("run", "normal_shot"), ("normal_shot", "idle"), ("normal_shot", "run")]
PHASES = [0.05, 0.2, 0.37, 0.52, 0.71, 0.88]
GENV_N = 48
_RIG = None


def rig():
    global _RIG
    if _RIG is None:
        _RIG = A.Rig()
    return _RIG


class Clip:
    def __init__(self, entry: dict):
        self.id = entry["animation_id"]
        self.data = json.loads((ROOT / entry["source_clip"]).read_text())
        self.fc = FastClip(self.data)
        self.d = self.fc.d
        self.loop = self.fc.loop
        md = self.data.get("metadata", {})
        self.contacts = md.get("contacts", [])
        self.loco = md.get("locomotion") or {}
        self.events = self.data.get("events", [])
        self.ball = entry.get("ball_contact")
        self._cache = {}

    def pose(self, t):
        key = round(t, 9)
        p = self._cache.get(key)
        if p is None:
            rot, pos = self.fc.at(t)
            p = (rot, {k: tuple(v) for k, v in pos.items()})
            if len(self._cache) < 200000:
                self._cache[key] = p
        return p

    def declared(self, side, t):
        for c in self.contacts:
            if c["side"] == side and c["from"] - 1e-6 <= t <= c["to"] + 1e-6:
                return c.get("type", "PLANTED")
        return ""

    def wrap(self, t):
        return (t % self.d) if self.loop else min(t, self.d)


_LIB = None


def library() -> dict:
    global _LIB
    if _LIB is None:
        r = json.loads(REG.read_text())
        _LIB = {e["animation_id"]: Clip(e) for e in r["animations"] if e.get("golden_scope")}
    return _LIB


def blend_pose(a, b, w):
    ra, pa = a
    rb, pb = b
    rot = {k: ra.get(k, 0.0) + (rb.get(k, 0.0) - ra.get(k, 0.0)) * w for k in set(ra) | set(rb)}
    pos = {}
    for k in set(pa) | set(pb):
        x0, y0 = pa.get(k, (0.0, 0.0))
        x1, y1 = pb.get(k, (0.0, 0.0))
        pos[k] = (x0 + (x1 - x0) * w, y0 + (y1 - y0) * w)
    return rot, pos


def points(pose, dy=0.0):
    g = rig().globals(pose[0], pose[1])
    return {n: (g[n][0][2], g[n][1][2] + dy) for n in POINTS}


def penetration(pose):
    fp = C.foot_points(rig(), pose[0], pose[1])
    return max(0.0, max(f["penetration_px"] for f in fp.values()))


def root_clamp(pose, dy):
    pol = (rig().profile or {}).get("translation_policy", {}).get("root", {})
    r0 = pose[1].get("root", (0.0, 0.0))
    ny = r0[1] + dy
    if "y_px" in pol:
        ny = min(max(ny, pol["y_px"][0]), pol["y_px"][1])
    return ny - r0[1]


def smoother(w):
    return w * w * w * (w * (w * 6 - 15) + 10)


def leg_distance(pa, pb):
    s = 0.0
    for b in ("thigh_near", "shin_near", "foot_near", "thigh_far", "shin_far", "foot_far"):
        d = pb[0].get(b, 0.0) - pa[0].get(b, 0.0)
        s += d * d
    return s


class Player:
    """AnimPlayer replica (08.2 behaviour) - one transition from (src, t_src) to dst with profile args."""

    def __init__(self, src: Clip, t_src: float, dst: Clip, args: dict):
        self.a, self.b = src, dst
        self.args = args
        self.T = float(args.get("blend_seconds", 0.15))
        self.curve = args.get("blend_curve", "linear")
        self.from_time = t_src
        self.elapsed = 0.0
        self.blending = self.T > 0
        self.phase_sync = bool(args.get("phase_sync")) and src.loop and dst.loop
        start = float(args.get("start_time", 0.0))
        if args.get("phase_match") and src.loop and dst.loop:
            ps = t_src / src.d - src.loco.get("contact_phase_near", 0.0)
            start = ((ps + dst.loco.get("contact_phase_near", 0.0)) % 1.0) * dst.d
        if "dest_window" in args:
            cur = src.pose(t_src)
            w0, w1 = args["dest_window"]
            best, bd = w0, 1e30
            for k in range(25):
                t = w0 + (w1 - w0) * k / 24
                d = leg_distance(cur, dst.pose(t))
                if d < bd - 1e-9:
                    bd, best = d, t
            start = best
        self.time = start
        self.start = start
        self.genv = self._env() if args.get("ground_v3") and self.blending else None
        self.finished = False

    def _w(self, tau):
        w = min(max(tau / self.T, 0.0), 1.0)
        return smoother(w) if self.curve == "smootherstep" else w

    def _env(self):
        raw = []
        rate = (self.a.d / self.b.d) if self.phase_sync else 1.0
        for k in range(GENV_N + 1):
            tau = self.T * k / GENV_N
            ta = self.a.wrap(self.from_time + tau * rate)
            tb = self.b.wrap(self.start + tau)
            raw.append(penetration(blend_pose(self.a.pose(ta), self.b.pose(tb), self._w(tau))))
        env = [max(raw[max(0, k - 2):k + 3]) for k in range(len(raw))]
        for _ in range(2):
            env = [sum(env[max(0, k - 3):k + 4]) / len(env[max(0, k - 3):k + 4]) for k in range(len(env))]
        out = []
        for k, v in enumerate(env):
            u = k / GENV_N
            tp = min(max(min(u, 1 - u) / 0.15, 0.0), 1.0)
            out.append(v * tp * tp * (3 - 2 * tp))
        return out

    def _env_at(self, tau):
        x = min(max(tau / self.T, 0.0), 1.0) * GENV_N
        i = min(int(math.floor(x)), GENV_N - 1)
        return self.genv[i] + (self.genv[i + 1] - self.genv[i]) * (x - i)

    def advance(self, dt):
        if self.finished:
            return
        if self.blending:
            self.elapsed += dt
            dtf = dt * (self.a.d / self.b.d) if self.phase_sync else dt
            self.from_time = self.a.wrap(self.from_time + dtf)
            if self.elapsed >= self.T:
                self.blending = False
        t1 = self.time + dt
        if self.b.loop:
            self.time = t1 % self.b.d
        elif t1 >= self.b.d:
            self.time = self.b.d
            self.finished = True
        else:
            self.time = t1

    def pose_and_dy(self):
        p = self.b.pose(self.time)
        dy = 0.0
        if self.blending:
            p = blend_pose(self.a.pose(self.from_time), p, self._w(self.elapsed))
            if self.args.get("ground_aware"):
                pen = penetration(p)
                dy = -pen
                if self.genv is not None:
                    dy = -max(self._env_at(self.elapsed), pen)
                elif pen <= 0 and self.args.get("contact_priority", True):
                    fp = C.foot_points(rig(), p[0], p[1])
                    want = min([fp[s]["clearance_px"] for s in ("near", "far")
                                if self.b.declared(s, self.time) == "PLANTED" and self.a.declared(s, self.from_time) == "PLANTED"] or [1e20])
                    if 0 < want < 1e19:
                        dy = min(want, min(f["clearance_px"] for f in fp.values()))
                if abs(dy) > 1e-6:
                    dy = root_clamp(p, dy)
                else:
                    dy = 0.0
        return p, dy


class Solo:
    """a clip played alone (source-alone / destination-alone references)"""

    def __init__(self, c: Clip, t: float):
        self.c, self.time, self.finished = c, t, False

    def advance(self, dt):
        if self.finished:
            return
        t1 = self.time + dt
        if self.c.loop:
            self.time = t1 % self.c.d
        elif t1 >= self.c.d:
            self.time, self.finished = self.c.d, True
        else:
            self.time = t1

    def pts(self):
        return points(self.c.pose(self.time))


class WaitPlayer:
    """Module 08.3 entry policy: the source keeps playing for `wait` seconds (no change at all), then the transition starts
    with destination start `start_time` and the inner transition args."""

    def __init__(self, src: Clip, t_src: float, dst: Clip, args: dict):
        self.a, self.b, self.args = src, dst, args
        self.inner = None
        self.wait = float(args.get("wait", 0.0))
        self.req_start = float(args.get("start_time", 0.0))
        self.window_seconds = self.wait + float(args.get("blend_seconds", 0.15))
        self.src = Solo(src, t_src)
        self.t = 0.0
        self.inner = None
        if self.wait <= 1e-9:
            self.inner = self._make()

    def _make(self):
        inner_args = {k: v for k, v in self.args.items() if k not in ("wait", "player")}
        cls = self.args.get("player", Player)
        return cls(self.a, self.src.time, self.b, inner_args)

    @property
    def start(self):
        return self.inner.start if self.inner else self.req_start

    @start.setter
    def start(self, v):
        self.req_start = v

    @property
    def dest_started(self):
        return self.inner is not None

    @property
    def blending(self):
        return self.inner is not None and self.inner.blending

    @property
    def dest_clock_reference(self):
        return self.inner is not None and getattr(self.inner, "dest_clock_reference", False)

    @property
    def time(self):
        return self.inner.time if self.inner else 0.0

    @property
    def from_time(self):
        return self.inner.from_time if self.inner else self.src.time

    def advance(self, dt):
        if self.inner is not None:
            self.inner.advance(dt)
            return
        rem = self.wait - self.t
        if dt < rem - 1e-12:
            self.t += dt
            self.src.advance(dt)
            return
        self.src.advance(rem)
        self.t = self.wait
        self.inner = self._make()
        if dt - rem > 1e-12:
            self.inner.advance(dt - rem)

    def pose_and_dy(self):
        if self.inner is None:
            return self.a.pose(self.src.time), 0.0
        return self.inner.pose_and_dy()


def source_time(a: Clip, ph: float) -> float:
    return a.d * ph if a.loop else a.d * (0.55 + 0.45 * ph)


def run_v2(src_id: str, dst_id: str, args: dict, phases=PHASES, make_player=None) -> dict:
    """metric V2 exactly as run_golden_tests_082.gd. make_player(src, t, dst, args) -> object with advance/pose_and_dy/
    dest_reference_time(): lets a bridge player keep the same metric (destination-alone reference starts at the destination entry)."""
    L = library()
    a, b = L[src_id], L[dst_id]
    r = {"max_excess_step_px": 0.0, "max_root_pop_px": 0.0, "max_pen": 0.0, "planted_drift_excess_px": 0.0, "worst": {}, "by_phase": {}}
    bl = float(args.get("blend_seconds", 0.15))
    for ph in phases:
        ts = source_time(a, ph)
        pl = (make_player or Player)(a, ts, b, args)
        pa = Solo(a, ts)
        pb = Solo(b, pl.start) if getattr(pl, "dest_started", True) else None
        win = getattr(pl, "window_seconds", None) or bl
        t_end = win + 0.12
        if b.ball:
            t_end = max(t_end, b.ball["time_seconds"] - getattr(pl, "start", 0.0) + 0.05 + getattr(pl, "wait", 0.0))
        steps = int(math.ceil(t_end * 60.0))
        prev = prev_a = prev_b = None
        prev_dy = None
        pr = {"max_excess": 0.0, "max_pop": 0.0, "max_pen": 0.0}
        for k in range(steps):
            started_before = getattr(pl, "dest_started", True)
            pl.advance(1 / 60)
            pa.advance(1 / 60)
            if started_before:
                pb.advance(1 / 60)
            elif pl.dest_started:
                pb = Solo(b, pl.time)          # destination-alone reference = the destination's actual time when it started
            p, dy = pl.pose_and_dy()
            q = points(p, dy)
            qa = pa.pts()
            qb = pb.pts() if pb is not None else None
            if getattr(pl, "dest_clock_reference", False) and pl.dest_started:
                qb = points(b.pose(pl.time))       # Module 08.3: destination-alone at the destination's own clock (== 08.2 when it runs at 1x)
            in_blend = k / 60 <= win + 0.12
            if prev is not None and in_blend:
                for n in POINTS:
                    s0 = math.dist(q[n], prev[n])
                    s1 = math.dist(qa[n], prev_a[n])
                    s2 = math.dist(qb[n], prev_b[n]) if qb is not None and prev_b is not None else 0.0
                    ex = s0 - max(s1, s2)
                    pr["max_excess"] = max(pr["max_excess"], ex)
                    if ex > r["max_excess_step_px"]:
                        r["max_excess_step_px"] = ex
                        r["worst"] = {"point": n, "phase": ph, "tick": k, "step_blend": s0, "step_source": s1, "step_destination": s2}
                    if n.startswith("foot_") and getattr(pl, "blending", False):
                        side = n[5:]
                        if b.declared(side, pl.time) == "PLANTED" and a.declared(side, pl.from_time) == "PLANTED":
                            r["planted_drift_excess_px"] = max(r["planted_drift_excess_px"], ex)
            if in_blend:
                if prev_dy is not None:
                    pop = abs(dy - prev_dy)
                    r["max_root_pop_px"] = max(r["max_root_pop_px"], pop)
                    pr["max_pop"] = max(pr["max_pop"], pop)
                prev_dy = dy
                pe = penetration(_with_dy(p, dy))
                r["max_pen"] = max(r["max_pen"], pe)
                pr["max_pen"] = max(pr["max_pen"], pe)
            prev, prev_a, prev_b = q, qa, qb
        r["by_phase"][str(ph)] = pr
    return r


def _with_dy(p, dy):
    if abs(dy) < 1e-9:
        return p
    pos = dict(p[1])
    r0 = pos.get("root", (0.0, 0.0))
    pos["root"] = (r0[0], r0[1] + dy)
    return p[0], pos


def profile_args(p: dict) -> dict:
    gp = p.get("ground_policy", "ground_aware")
    o = {"blend_seconds": float(p.get("blend_seconds", 0.15)), "ground_aware": gp in ("ground_aware", "ground_aware_v3"),
         "phase_match": bool(p.get("phase_match", False))}
    for k in ("blend_curve", "dest_window"):
        if k in p:
            o[k] = p[k]
    if gp == "ground_aware_v3":
        o["ground_v3"] = True
    if p.get("phase_sync"):
        o["phase_sync"] = True
    return o


def library_profile(src_id, dst_id, path=ROOT / "assets/animations/registry/animation_transition_profiles_v3.json"):
    L = library()
    prof = json.loads(Path(path).read_text())

    def tok(tokens, c):
        tp = c.data.get("metadata", {}).get("transition_profile", "")
        return any(t == "*" or t == c.id or t == tp for t in tokens.split("|"))
    for p in prof["profiles"]:
        if tok(p["from"], L[src_id]) and tok(p["to"], L[dst_id]):
            return p
    return prof.get("default", {})


if __name__ == "__main__":
    import time
    for s, d in MATRIX:
        t0 = time.time()
        p = library_profile(s, d)
        r = run_v2(s, d, profile_args(p))
        print(f"{s}->{d:12s} {p.get('id','?'):14s} ex {r['max_excess_step_px']:6.2f} pop {r['max_root_pop_px']:5.2f} pen {r['max_pen']:.2f} "
              f"planted {r['planted_drift_excess_px']:.2f} worst {r['worst'].get('point')} ph {r['worst'].get('phase')} k {r['worst'].get('tick')} ({time.time()-t0:.1f}s)")


# ------------------------------------------------------------------------------------------------ Module 08.3 adaptive bridge
def schedule_adaptive(a: Clip, ta0: float, b: Clip, tb0: float, thr=2.4, lift_up=1.2, lift_down=1.0, max_ticks=150, deadline_ticks=None,
                      dw_max=0.25, smooth=0, hz=60.0, pen_tol=0.3, ik=False):
    """Contact-aware trajectory bridge (Method B): a crossfade whose weight w(k) advances as fast as the continuity budget allows.
    At every 1/60 s tick the largest weight increment is chosen such that, for every tracked point (both ankles, pelvis, head), the
    step of the transitioning character stays within max(step source-alone, step destination-alone) + thr, the visual root lift
    changes by at most lift_up / lift_down px per tick and no foot penetrates the ground by more than pen_tol px.
    Returns {"w": [...], "lift": [...]} per tick (index k = state after k ticks) - a pure function of (clips, entry times): baked offline."""
    dt = 1.0 / hz
    sa_t, sb_t = ta0, tb0
    w, lift = 0.0, 0.0
    W, LF = [0.0], [0.0]
    pa_prev = points(a.pose(sa_t))
    pb_prev = points(b.pose(sb_t))
    q_prev = pa_prev
    k = 0
    while k < max_ticks:
        k += 1
        sa_t = a.wrap(sa_t + dt)
        sb_t = b.wrap(sb_t + dt)
        A_ = a.pose(sa_t)
        B_ = b.pose(sb_t)
        pa = points(A_)
        pb = points(B_)
        budget = {n: max(math.dist(pa[n], pa_prev[n]), math.dist(pb[n], pb_prev[n])) + thr for n in POINTS}

        def trial(nw):
            p = blend_pose(A_, B_, nw)
            if ik and 0.0 < nw < 1.0:
                p, pen = ground_ik(p)
            else:
                pen = penetration(p)
            L = max(pen, lift - lift_down, 0.0)
            ok_pen = L <= lift + lift_up + 1e-9
            L = min(L, lift + lift_up)
            q = points(p, -L)
            ex = max(math.dist(q[n], q_prev[n]) - budget[n] for n in POINTS)
            return ex, ok_pen, L, q
        lo, hi = 0.0, min(dw_max, 1.0 - w)
        ex_hi, okh, L_hi, q_hi = trial(w + hi)
        if ex_hi <= 0 and okh:
            nw, L, q = w + hi, L_hi, q_hi
        else:
            ex0, ok0, L0, q0 = trial(w)
            nw, L, q = w, L0, q0
            for _ in range(10):
                mid = (lo + hi) / 2
                exm, okm, Lm, qm = trial(w + mid)
                if exm <= 0 and okm:
                    lo, nw, L, q = mid, w + mid, Lm, qm
                else:
                    hi = mid
        w, lift = nw, L
        W.append(w)
        LF.append(lift)
        q_prev, pa_prev, pb_prev = q, pa, pb
        if w >= 1.0 - 1e-9 and lift <= 1e-6:
            break
    return {"w": W, "lift": LF, "ticks": k, "complete": W[-1] >= 1.0 - 1e-9, "ik": bool(ik)}


class SchedPlayer:
    """plays a baked schedule (w, lift per tick, linear interpolation between ticks) - the runtime model of the bridge"""

    def __init__(self, src: Clip, t_src: float, dst: Clip, args: dict):
        self.a, self.b = src, dst
        self.from_time = t_src
        self.start = float(args.get("start_time", 0.0))
        self.time = self.start
        self.sched = args.get("schedule") or schedule_adaptive(src, t_src, dst, self.start, **args.get("sched_args", {}))
        self.tau = 0.0
        self.n = len(self.sched["w"]) - 1
        self.blending = True
        self.finished = False
        self.window_seconds = self.n / 60.0

    def _at(self, arr):
        x = min(self.tau * 60.0, self.n)
        i = min(int(x), self.n - 1) if self.n > 0 else 0
        if self.n == 0:
            return arr[0]
        return arr[i] + (arr[i + 1] - arr[i]) * (x - i)

    def advance(self, dt):
        if self.finished:
            return
        self.tau += dt
        if self.blending:
            self.from_time = self.a.wrap(self.from_time + dt)
            if self.tau >= self.n / 60.0 - 1e-9:
                self.blending = False
        t1 = self.time + dt
        if self.b.loop:
            self.time = t1 % self.b.d
        elif t1 >= self.b.d:
            self.time, self.finished = self.b.d, True
        else:
            self.time = t1

    def pose_and_dy(self):
        p = self.b.pose(self.time)
        if self.tau >= self.n / 60.0 - 1e-9:
            return p, 0.0
        w = self._at(self.sched["w"])
        if w < 1.0:
            p = blend_pose(self.a.pose(self.from_time), p, w)
            if self.sched.get("ik") and w > 0.0:
                p, _ = ground_ik(p)
        return p, -self._at(self.sched["lift"])


def ground_ik(pose, pen_tol=0.0):
    """Module 08.3 contact-aware correction of a BRIDGE pose: a foot below its ground line is raised by analytic two-bone IK
    (thigh + shin, production limits), the foot keeping its global angle; the root is not moved here. Returns (pose, residual pen)."""
    rot, pos = dict(pose[0]), pose[1]
    R = rig()
    fp = C.foot_points(R, rot, pos)
    changed = False
    for side in ("near", "far"):
        pen = fp[side]["penetration_px"]
        if pen <= pen_tol:
            continue
        th, sh, ft = A.FOOT_CHAIN[side][:3]
        ank = R.joint_positions(rot, pos)[ft]["start"]
        res = A.solve_two_bone(R, "leg_" + side, (ank[0], ank[1] - pen), rot, pos)
        nd = res["rotation_delta_degrees"]
        old = rot.get(th, 0.0) + rot.get(sh, 0.0)
        rot[th], rot[sh] = nd[th], nd[sh]
        rot[ft] = rot.get(ft, 0.0) + old - (nd[th] + nd[sh])
        lim = R.limits.get(ft, {}).get("soft_deg")
        if lim:
            rot[ft] = min(max(rot[ft], lim[0]), lim[1])
        changed = True
    if not changed:
        return pose, 0.0
    p2 = (rot, pos)
    return p2, penetration(p2)


class TablePlayer:
    """runtime model of a baked bridge table: nearest grid entry for the actual source time, optional wait, then SchedPlayer"""

    def __init__(self, src: Clip, t_src: float, dst: Clip, args: dict):
        tab = args["table"]
        e, wait = table_entry(tab, t_src)
        self.entry = e
        n = len(e["w"]) - 1
        hz = tab.get("planner", {}).get("tick_hz", 60)
        tb = [0.0] * (n + 1) if e.get("dest_mode") == "hold" else [k / hz for k in range(n + 1)]
        sched = {"hz": float(hz), "w": e["w"], "lift": e["lift"], "tb": tb, "ik": tab.get("ik", True)}
        self.inner_player = WaitPlayer(src, t_src, dst, {"wait": wait, "start_time": e["start_time"], "blend_seconds": e["ticks"] / 60,
                                                         "player": lambda A_, t, B_, ar: Sched2Player(A_, t, B_, {"start_time": e["start_time"], "schedule": sched})})
        self.window_seconds = wait + e["ticks"] / 60

    def __getattr__(self, k):
        return getattr(self.__dict__["inner_player"], k)

    def advance(self, dt):
        self.inner_player.advance(dt)

    def pose_and_dy(self):
        return self.inner_player.pose_and_dy()


def table_entry(tab, t_src):
    """runtime lookup: the first grid source time s' >= t_src whose planned entry is FEASIBLE (cyclic for loops), wait = s' - t_src
    (continuous: the bridge starts exactly at a planned source time). None feasible within max wait -> the nearest entry, wait 0."""
    g = tab["grid_seconds"]
    ents = tab["entries"]
    n = len(ents)
    loop = tab["source_loop"]
    d = n * g if loop else None
    i0 = int(math.ceil(t_src / g - 1e-9))
    mw = tab["planner"]["max_wait_s"]
    for j in range(n):
        i = i0 + j
        if loop:
            ii = i % n
        else:
            if i >= n:
                break
            ii = i
        wait = i * g - t_src
        if wait > mw + 1e-9:
            break
        if ents[ii]["status"] == "FEASIBLE" and ents[ii]["wait"] <= 1e-9:      # schedule planned AT this grid time
            return ents[ii], max(wait, 0.0)
    ii = min(max(int(round(t_src / g)), 0), n - 1) if not loop else int(round(t_src / g)) % n
    return ents[ii], 0.0


def schedule_bridge(a: Clip, ta0: float, b: Clip, tb0: float, thr=2.4, hz=120.0, lift_up=1.2, lift_down=1.0, max_ticks=240,
                    dw_max=0.12, gamma=1.0, rate_floor=0.0, ind_max=None, pen_tol=0.3, ik=True, dest_limit=None):
    """Module 08.3 bridge planner v1 (planned at `hz`, budgets scaled per tick so that any 1/60 s sampling stays inside the 60 Hz budget).
    State per tick: w (crossfade weight), lift (visual root lift, px), tb (destination clock). The destination clock runs at
    rate(w) = max(rate_floor, w ** gamma) (gamma = 0 -> 1x): the destination is not rushed while the pose is still mostly the source.
    Constraints per tick, every tracked point: step <= max(step source-alone, step destination at its own clock) + thr * 60 / hz;
    optional ind_max: displacement caused by the weight change alone <= ind_max * 60 / hz; root lift rate; foot penetration <= pen_tol
    after ground IK. dest_limit: the destination clock may not pass this time before w == 1 (ball contact stays in the validated clip)."""
    dt = 1.0 / hz
    sc = 60.0 / hz
    m = max(1, int(round(hz / 60.0)))                 # ticks per 1/60 s frame: constraints are checked over every lag 1..m
    sa_t, tb = ta0, tb0
    w, lift = 0.0, 0.0
    W, LF, TB = [0.0], [0.0], [0.0]
    pa_prev = points(a.pose(sa_t))
    q_prev = pa_prev
    HQ, HA, HB = [pa_prev], [pa_prev], [points(b.pose(tb))]
    k = 0
    ok_deadline = True
    while k < max_ticks:
        k += 1
        sa_t = a.wrap(sa_t + dt)
        A_ = a.pose(sa_t)
        pa = points(A_)
        sa = {n: math.dist(pa[n], pa_prev[n]) for n in POINTS}

        def trial(nw):
            r = 1.0 if gamma == 0 else max(rate_floor, nw ** gamma)
            ntb = b.wrap(tb + dt * r)
            B_ = b.pose(ntb)
            pb = points(B_)
            pb0 = points(b.pose(tb))
            p = bridge_pose(A_, B_, nw, ik)
            pen = penetration(p)
            need = max(0.0, pen - pen_tol) if nw < 1.0 - 1e-9 else 0.0      # w = 1: the destination clip owns its ground contact
            L = max(need, lift - lift_down * sc, 0.0)
            ok = L <= lift + lift_up * sc + 1e-9
            L = min(L, lift + lift_up * sc)
            q = points(p, -L)
            ex = -1e9
            for j in range(1, min(m, len(HQ)) + 1):       # lag j ticks: |q_k - q_k-j| <= max(source, destination over the same lag) + thr * j / m
                qa_j, qb_j, qq_j = HA[-j], HB[-j], HQ[-j]
                for n in POINTS:
                    ex = max(ex, math.dist(q[n], qq_j[n]) - (max(math.dist(pa[n], qa_j[n]), math.dist(pb[n], qb_j[n])) + thr * sc * j))
            if ind_max is not None and nw > w:
                p0 = bridge_pose(A_, B_, w, ik)
                q0 = points(p0, -L)
                ex = max(ex, max(math.dist(q[n], q0[n]) for n in POINTS) - ind_max * sc)
            return ex, ok, L, q, ntb, pb
        lo, hi = 0.0, min(dw_max, 1.0 - w)
        exh, okh, Lh, qh, tbh, pbh = trial(w + hi)
        if exh <= 0 and okh:
            nw, L, q, ntb, pbk = w + hi, Lh, qh, tbh, pbh
        else:
            _, _, L, q, ntb, pbk = trial(w)
            nw = w
            for _ in range(9):
                mid = (lo + hi) / 2
                exm, okm, Lm, qm, tbm, pbm = trial(w + mid)
                if exm <= 0 and okm:
                    lo, nw, L, q, ntb, pbk = mid, w + mid, Lm, qm, tbm, pbm
                else:
                    hi = mid
        w, lift, tb = nw, L, ntb
        HQ.append(q)
        HA.append(pa)
        HB.append(pbk)
        if dest_limit is not None and w < 1.0 - 1e-9 and tb >= dest_limit:
            ok_deadline = False
        W.append(w)
        LF.append(lift)
        TB.append(tb - tb0 if not b.loop else (TB[-1] + ((tb - (tb0 + TB[-1])) % b.d)))
        q_prev, pa_prev = q, pa
        if w >= 1.0 - 1e-9 and lift <= 1e-6:
            break
    return {"hz": hz, "w": W, "lift": LF, "tb": TB, "ticks": k, "complete": W[-1] >= 1.0 - 1e-9 and LF[-1] <= 1e-6 and ok_deadline,
            "ik": bool(ik), "dest_end": tb0 + TB[-1]}


class Sched2Player:
    """runtime model of a schedule_bridge table entry: tau = presentation seconds since the bridge start; w, lift and the destination
    clock offset are linear interpolations of the baked per-tick arrays; after the last tick the destination plays at 1x."""

    def __init__(self, src: Clip, t_src: float, dst: Clip, args: dict):
        self.a, self.b = src, dst
        self.from_time = t_src
        self.start = float(args.get("start_time", 0.0))
        self.sched = args["schedule"]
        self.hz = self.sched["hz"]
        self.n = len(self.sched["w"]) - 1
        self.dur = self.n / self.hz
        self.tau = 0.0
        self.time = self.start
        self.blending = True
        self.finished = False
        self.window_seconds = self.dur
        self.dest_clock_reference = True
        self.dest_started = True

    def _at(self, arr):
        x = min(self.tau * self.hz, self.n)
        i = min(int(x), self.n - 1)
        return arr[i] + (arr[i + 1] - arr[i]) * (x - i)

    def advance(self, dt):
        if self.finished:
            return
        self.tau += dt
        self.from_time = self.a.wrap(self.from_time + dt)
        if self.tau < self.dur - 1e-12:
            self.time = self.b.wrap(self.start + self._at(self.sched["tb"]))
            return
        if self.blending:
            self.blending = False
            t1 = self.start + self.sched["tb"][-1] + (self.tau - self.dur)
        else:
            t1 = self.time + dt
        if self.b.loop:
            self.time = t1 % self.b.d
        elif t1 >= self.b.d:
            self.time, self.finished = self.b.d, True
        else:
            self.time = t1

    def pose_and_dy(self):
        p = self.b.pose(self.time)
        if not self.blending:
            return p, 0.0
        w = self._at(self.sched["w"])
        if w < 1.0:
            p = bridge_pose(self.a.pose(self.from_time), p, w, self.sched.get("ik", True))
        return p, -self._at(self.sched["lift"])


def _foot_global_deg(rot, side):
    th, sh, ft = A.FOOT_CHAIN[side][:3]
    return sum(float(rot.get(b, 0.0)) for b in A.ancestors(rig(), ft)) + float(rot.get(ft, 0.0))


def bridge_pose(pa, pb, w, ik=True):
    """Module 08.3 contact-aware trajectory bridge pose: joint-space crossfade for the body, CARTESIAN crossfade for both ankles
    (the ankle follows (1-w)*ankle_source + w*ankle_destination by analytic two-bone IK, the foot global angle is crossfaded too),
    then ground IK for a foot that would still go below its ground line. Point-space blending bounds the ankle speed by
    (1-w)|v_source| + w|v_destination| + w'|ankle_destination - ankle_source| (no extra motion from the non-linear FK of a joint blend)."""
    p = blend_pose(pa, pb, w)
    if not ik or w <= 0.0 or w >= 1.0:
        return p
    R = rig()
    ja = R.joint_positions(pa[0], pa[1])
    jb = R.joint_positions(pb[0], pb[1])
    rot, pos = dict(p[0]), p[1]
    for side in ("near", "far"):
        th, sh, ft = A.FOOT_CHAIN[side][:3]
        sa_, sb_ = ja[ft]["start"], jb[ft]["start"]
        tgt = (sa_[0] + (sb_[0] - sa_[0]) * w, sa_[1] + (sb_[1] - sa_[1]) * w)
        ga, gb = _foot_global_deg(pa[0], side), _foot_global_deg(pb[0], side)
        gt = ga + (gb - ga) * w
        res = A.solve_two_bone(R, "leg_" + side, tgt, rot, pos)
        nd = res["rotation_delta_degrees"]
        rot[th], rot[sh] = nd[th], nd[sh]
        anc = sum(float(rot.get(b, 0.0)) for b in A.ancestors(R, ft))
        v = gt - anc
        lim = R.limits.get(ft, {}).get("soft_deg")
        rot[ft] = min(max(v, lim[0]), lim[1]) if lim else v
    return ground_ik((rot, pos))[0]


def schedule_dp(a: Clip, ta0: float, b: Clip, tb0: float, thr=2.4, levels=41, max_ticks=48, dest_mode="play", deadline_ticks=None, ik=True,
                pen_tol=0.3, hz=120.0):
    """Module 08.3 bridge planner v2 (minimax dynamic programming over the crossfade weight).
    Node (k, w_j) at tick k (1/hz s), w_j = j / (levels - 1); destination clock = tb0 + k/hz ("play") or tb0 ("hold": the destination's
    anticipation pose is a static target until w = 1, then the clip plays at 1x); node lift = residual penetration after ground IK.
    Edge (k-1, i) -> (k, j), j >= i: cost = max over the tracked points and over the lags 1..hz/60 (the lag-2 node is the stored
    predecessor) of  step - (max(step source-alone, step destination at its clock) + thr * lag * 60 / hz)  -> every 1/60 s window of the
    metric V2, whatever its phase relative to the bridge start, is inside the budget. Minimise the worst edge cost, then the duration.
    max_ticks / deadline_ticks are in 1/60 s frames. Returns per-tick arrays at `hz`."""
    m = max(1, int(round(hz / 60.0)))
    dt = 1.0 / hz
    sc = 60.0 / hz
    W = [j / (levels - 1) for j in range(levels)]
    K = max_ticks * m
    if deadline_ticks is not None:
        K = min(K, deadline_ticks * m)
    sa_t = [a.wrap(ta0 + k * dt) for k in range(K + 1)]
    tbs = [tb0 if dest_mode == "hold" else b.wrap(tb0 + k * dt) for k in range(K + 1)]
    PA = [a.pose(t) for t in sa_t]
    PB = [b.pose(t) for t in tbs]
    QA = [points(p) for p in PA]
    QB = [points(p) for p in PB]
    node_q, node_l = {}, {}

    def nq(k, j):
        key = (k, j)
        if key not in node_q:
            w = W[j]
            p = bridge_pose(PA[k], PB[k], w, ik) if 0 < j < levels - 1 else (PA[k] if j == 0 else PB[k])
            lift = max(0.0, penetration(p) - pen_tol) if 0 < j < levels - 1 else 0.0
            node_q[key] = points(p, -lift)
            node_l[key] = lift
        return node_q[key]
    INF = 1e18
    V = [[INF] * levels for _ in range(K + 1)]
    P = [[-1] * levels for _ in range(K + 1)]
    V[0][0] = -INF
    best_end = None
    # windows that START BEFORE the bridge (the 1/60 s frame containing the bridge start): the earlier sample is the source pose itself
    # (the destination has not started: source-alone budget only)
    PRE = {j: points(a.pose(a.wrap(ta0 - j * dt))) for j in range(1, m)}
    for k in range(1, K + 1):
        bud = [{n: max(math.dist(QA[k][n], QA[k - lag][n]), math.dist(QB[k][n], QB[k - lag][n])) + thr * sc * lag for n in POINTS}
               if k - lag >= 0 else ({n: math.dist(QA[k][n], PRE[lag - k][n]) + thr * sc * lag for n in POINTS} if 0 < lag - k < m else None)
               for lag in range(m + 1)]
        reach = [i for i in range(levels) if V[k - 1][i] < INF]
        if not reach:
            break
        for j in range(min(reach), levels):
            qj = nq(k, j)
            bestv, besti = INF, -1
            for i in reach:
                if i > j:
                    break
                qi = nq(k - 1, i)
                c = max(math.dist(qj[n], qi[n]) - bud[1][n] for n in POINTS)
                prev, kk = i, k - 1
                for lag in range(2, m + 1):
                    if bud[lag] is None:
                        break
                    if kk - 1 < 0:                         # window crossing the bridge start: earlier sample = pre-entry source pose
                        qq = PRE[lag - k]
                        c = max(c, max(math.dist(qj[n], qq[n]) - bud[lag][n] for n in POINTS))
                        continue
                    prev = P[kk][prev] if kk > 0 else 0
                    kk -= 1
                    if prev < 0:
                        break
                    qq = nq(kk, prev)
                    c = max(c, max(math.dist(qj[n], qq[n]) - bud[lag][n] for n in POINTS))
                v = max(V[k - 1][i], c)
                if v < bestv - 1e-12 or (abs(v - bestv) <= 1e-12 and i > besti):
                    bestv, besti = v, i
            V[k][j], P[k][j] = bestv, besti
        if V[k][levels - 1] <= 0.0 and k % m == 0:
            best_end = k
            break
    if best_end is None:
        cands = [(V[k][levels - 1], k) for k in range(m, K + 1, m) if V[k][levels - 1] < INF]
        best_end = min(cands)[1] if cands else K
    path = [levels - 1]
    for k in range(best_end, 0, -1):
        path.append(P[k][path[-1]])
    path.reverse()
    wv = [W[j] for j in path]
    lv = [node_l.get((k, j), 0.0) for k, j in enumerate(path)]
    tb = [0.0] * (best_end + 1) if dest_mode == "hold" else [k * dt for k in range(best_end + 1)]
    return {"hz": hz, "w": wv, "lift": lv, "tb": tb, "ticks": best_end // m, "worst_cost_px": round(V[best_end][levels - 1], 4),
            "complete": V[best_end][levels - 1] <= 0.0, "ik": bool(ik), "dest_mode": dest_mode}
