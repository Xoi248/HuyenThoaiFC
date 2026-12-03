#!/usr/bin/env python3
"""Module 08.3 - transition baseline audit, continuity / endpoint / contact analysis (spec s9-s11, s31-s32), on the offline replica
(transition_sim.py; Godot parity of the replica is test T05). Metric V2 itself is only reported from Godot (run_golden_tests_083.gd).

  python3 transition_analysis_083.py audit        -> review/module08_3/transition_baseline_audit.json   (08.2 profiles, cause per transition)
  python3 transition_analysis_083.py continuity   -> review/module08_3/transition_continuity_validation.json + transition_endpoint_validation.json
                                                     (08.3 bridges: left/right limits at the boundaries, multi-dt steps, support-foot residual)
Definitions (versioned, metric V2 unchanged):
  position_discontinuity_px  max over points of |p(tb + e) - p(tb - e)|, e = 1e-5 s, at bridge start / bridge end (left / right limits)
  velocity_jump_px_s         max over points of |v(tb+) - v(tb-)|, one-sided differences h = 1/480 s
  step_px@dt                 largest per-step displacement (any point) over the transition window, sampled at dt = 1/30 .. 1/480 s:
                             a true discontinuity does NOT shrink with dt, fast valid motion shrinks ~ linearly (convergence check)
  support_foot_residual_px   while BOTH clips declare a side PLANTED, displacement of that ankle from where it was when the span started
"""
from __future__ import annotations

import argparse
import json
import math
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import transition_sim as S  # noqa: E402

OUT = ROOT / "review/module08_3"
TAB = ROOT / "assets/animations/registry/transition_bridges_v1.json"
PROFILES_082 = ROOT / "assets/animations/registry/animation_transition_profiles_v3.json"
STATIC = {"idle", "short_pass", "normal_shot"}
DTS = {"1/30": 1 / 30, "1/60": 1 / 60, "1/120": 1 / 120, "1/240": 1 / 240, "1/480": 1 / 480}


def _bridge_player(src, dst, tab):
    return lambda A_, t, B_, ar: S.TablePlayer(A_, t, B_, {"table": tab})


def _sample(player_factory, a, b, ts, t_total, dt):
    pl = player_factory(a, ts, b, {})
    out = []
    t = 0.0
    p, dy = pl.pose_and_dy() if hasattr(pl, "inner_player") else (a.pose(ts), 0.0)
    out.append((0.0, S.points(p, dy)))
    while t < t_total - 1e-12:
        pl.advance(dt)
        t += dt
        p, dy = pl.pose_and_dy()
        out.append((t, S.points(p, dy)))
    return out, pl


def _state_at(factory, a, b, ts, tq):
    """pose points at request-relative time tq (advance in one step - the runtime is time-step independent by construction)"""
    pl = factory(a, ts, b, {})
    if tq > 0:
        k = max(1, int(math.ceil(tq / (1 / 240))))
        for _ in range(k):
            pl.advance(tq / k)
    p, dy = pl.pose_and_dy()
    return S.points(p, dy)


def audit() -> dict:
    """08.2 profiles AND 08.2 clips (registry of the 08.2 handover, read from git) on the replica: where the worst V2 excess comes from"""
    import subprocess
    reg = subprocess.run(["git", "show", "4db95fa52e1cf084baf37eecb5e9b90143b8e59f:assets/animations/registry/football_animation_registry_v3.json"],
                         cwd=ROOT, capture_output=True).stdout
    tmp = Path("/tmp/m083_registry_082.json")
    tmp.write_bytes(reg)
    S.REG = tmp
    S._LIB = None
    L = S.library()
    rows = {}
    for src, dst in S.MATRIX:
        a, b = L[src], L[dst]
        prof = S.library_profile(src, dst)
        args = S.profile_args(prof)
        r = S.run_v2(src, dst, args)
        noground = dict(args, ground_aware=False, ground_v3=False)
        r_ng = S.run_v2(src, dst, noground)
        w = r["worst"]
        ts = S.source_time(a, w["phase"])
        pl = S.Player(a, ts, b, args)
        gap = {n: round(math.dist(S.points(a.pose(ts))[n], S.points(b.pose(pl.start))[n]), 1) for n in S.POINTS}
        T = float(args.get("blend_seconds", 0.15))
        lin_rate = {n: round(gap[n] / (T * 60), 2) for n in gap}
        causes = []
        if r["max_root_pop_px"] > 3:
            causes.append(f"ROOT_POPPING: ground correction step {r['max_root_pop_px']:.2f} px/tick moves every point")
        if r_ng["max_excess_step_px"] < r["max_excess_step_px"] - 1.0:
            causes.append(f"ground correction adds {r['max_excess_step_px'] - r_ng['max_excess_step_px']:.2f} px to the worst step")
        if max(gap.values()) > 40 or max(lin_rate.values()) > 2.0:
            causes.append(f"POSE_DISCONTINUITY traversed by the crossfade: source / destination gap up to {max(gap.values())} px "
                          f"({max(gap, key=gap.get)}) over {T} s = {max(lin_rate.values())} px/tick on top of the clip motion")
        if args.get("phase_match") or args.get("dest_window"):
            causes.append("PHASE_MISMATCH reduced by phase match / destination window, residual gap above")
        if r["planted_drift_excess_px"] > 3:
            causes.append(f"CONTACT_STATE_MISMATCH: planted-foot excess {r['planted_drift_excess_px']:.2f} px (both clips declare the foot planted)")
        if not causes:
            causes.append("FAST_VALID_MOTION / small residual")
        rows[f"{src}->{dst}"] = {"profile_08_2": prof.get("id"), "args": args, "excess_step_px": round(r["max_excess_step_px"], 2),
                                 "root_pop_px": round(r["max_root_pop_px"], 2), "planted_drift_px": round(r["planted_drift_excess_px"], 2),
                                 "max_penetration_px": round(r["max_pen"], 3), "excess_without_ground_correction_px": round(r_ng["max_excess_step_px"], 2),
                                 "worst": {"point": w["point"], "source_phase": w["phase"], "tick": w["tick"], "step_blend_px": round(w["step_blend"], 2),
                                           "step_source_px": round(w["step_source"], 2), "step_destination_px": round(w["step_destination"], 2)},
                                 "worst_point_class": {"foot_near": "ANKLE (foot)", "foot_far": "ANKLE (foot)", "pelvis": "PELVIS", "head": "HEAD"}[w["point"]],
                                 "pose_gap_at_switch_px": gap, "crossfade_extra_rate_px_per_tick": lin_rate, "causes": causes,
                                 "status_v2": "PASS" if r["max_excess_step_px"] <= 3.0 and r["max_root_pop_px"] <= 3.0 else "NEEDS_REVIEW"}
        print(src, "->", dst, rows[f"{src}->{dst}"]["excess_step_px"], causes[0][:80])
    doc = {"metric": "transition metric V2 (run_golden_tests_082.gd formula) on the replica; Godot reproduction listed per transition",
           "godot_08_2": "tests/animation/results/m082/golden_transitions_v3.json", "transitions": rows}
    g = json.loads((ROOT / "tests/animation/results/m082/golden_transitions_v3.json").read_text())["transitions"]
    for k, v in rows.items():
        v["godot_08_2_excess_px"] = round(g[k]["max_excess_step_px"], 2)
        v["replica_matches_godot"] = abs(g[k]["max_excess_step_px"] - v["excess_step_px"]) <= 0.02
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "transition_baseline_audit.json").write_text(json.dumps(doc, indent=1) + "\n")
    return doc


def continuity(phases=None) -> dict:
    L = S.library()
    tabs = json.loads(TAB.read_text())["transitions"]
    rnd = random.Random(8304)
    res, ends = {}, {}
    for src, dst in S.MATRIX:
        key = f"{src}->{dst}"
        if key not in tabs:
            continue
        tab = tabs[key]
        a, b = L[src], L[dst]
        fac = _bridge_player(src, dst, tab)
        phs = list(phases or S.PHASES) + [rnd.random() for _ in range(6)]
        worst = {"pos_disc_start": 0.0, "pos_disc_end": 0.0, "vel_jump_start": 0.0, "vel_jump_end": 0.0, "support_residual": 0.0}
        steps = {k: 0.0 for k in DTS}
        per = []
        for ph in phs:
            ts = S.source_time(a, ph)
            e, wait = S.table_entry(tab, ts)
            dur = e["ticks"] / 60.0
            t0, t1 = wait, wait + dur
            eps, h = 1e-5, 1 / 480
            row = {"phase": round(ph, 4), "wait_s": round(wait, 4), "bridge_s": round(dur, 4), "mode": e.get("dest_mode"), "start_time": e["start_time"]}
            for nm, tb in (("start", t0), ("end", t1)):
                pm, pp = _state_at(fac, a, b, ts, max(tb - eps, 0.0)), _state_at(fac, a, b, ts, tb + eps)
                row[f"pos_disc_{nm}_px"] = round(max(math.dist(pm[n], pp[n]) for n in S.POINTS), 4)
                pmm = _state_at(fac, a, b, ts, max(tb - h, 0.0))
                ppp = _state_at(fac, a, b, ts, tb + h)
                vj = max(math.dist(((pm[n][0] - pmm[n][0]) / h, (pm[n][1] - pmm[n][1]) / h), ((ppp[n][0] - pp[n][0]) / h, (ppp[n][1] - pp[n][1]) / h))
                         for n in S.POINTS) if tb - h > 0 else 0.0
                row[f"vel_jump_{nm}_px_s"] = round(vj, 1)
                worst[f"pos_disc_{nm}"] = max(worst[f"pos_disc_{nm}"], row[f"pos_disc_{nm}_px"])
                worst[f"vel_jump_{nm}"] = max(worst[f"vel_jump_{nm}"], row[f"vel_jump_{nm}_px_s"])
            for dn, dt in DTS.items():
                sm, _ = _sample(fac, a, b, ts, t1 + 0.05, dt)
                mx = max(max(math.dist(sm[i][1][n], sm[i - 1][1][n]) for n in S.POINTS) for i in range(1, len(sm)))
                row[f"max_step_px@{dn}"] = round(mx, 3)
                steps[dn] = max(steps[dn], mx)
            # support-foot residual: both clips declare PLANTED during the bridge
            pl = fac(a, ts, b, {})
            anchor = {}
            rmax = 0.0
            tt = 0.0
            while tt < t1 + 1e-9:
                pl.advance(1 / 240)
                tt += 1 / 240
                if not pl.dest_started or not pl.blending:
                    anchor.clear()
                    continue
                p, dy = pl.pose_and_dy()
                q = S.points(p, dy)
                for side in ("near", "far"):
                    both = b.declared(side, pl.time) == "PLANTED" and a.declared(side, pl.from_time) == "PLANTED"
                    if both:
                        anchor.setdefault(side, q["foot_" + side])
                        rmax = max(rmax, math.dist(q["foot_" + side], anchor[side]))
                    else:
                        anchor.pop(side, None)
            row["support_foot_residual_px"] = round(rmax, 3)
            worst["support_residual"] = max(worst["support_residual"], rmax)
            per.append(row)
        static = src in STATIC and dst in STATIC
        support_kind = ("WORLD foot slide (both clips static: character space = world space)" if static else
                        "character-space displacement of an IN-PLACE locomotion foot (treadmill motion of the clips themselves, not a world slide; "
                        "the world-space residual is metric V2 planted_drift in transition_validation.json)")
        res[key] = {"cases": per, "worst": {k: round(v, 4) for k, v in worst.items()}, "max_step_px_by_dt": {k: round(v, 3) for k, v in steps.items()},
                    "support_metric": support_kind, "support_is_world_slide": static,
                    "status": "PASS" if worst["pos_disc_start"] <= 2.0 and worst["pos_disc_end"] <= 2.0 and (not static or worst["support_residual"] <= 5.0) else "NEEDS_REVIEW"}
        ends[key] = {"start_matches_actual_source_pose_px": worst["pos_disc_start"], "end_matches_destination_pose_px": worst["pos_disc_end"],
                     "start_velocity_jump_px_s": worst["vel_jump_start"], "end_velocity_jump_px_s": worst["vel_jump_end"],
                     "note": "bridge start: w = 0 and lift = 0 -> the pose IS the actual source pose; bridge end: w = 1 and lift = 0 -> the pose IS the "
                             "destination pose at its clock. A 'hold' bridge starts the destination clock at its end (velocity changes from the "
                             "bridge velocity to the destination's own velocity at its start time)"}
        print(key, res[key]["worst"], res[key]["max_step_px_by_dt"])
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "transition_continuity_validation.json").write_text(json.dumps({"definitions": __doc__.split("Definitions")[1], "seed_extra_phases": 8304,
                                                                           "transitions": res}, indent=1) + "\n")
    (OUT / "transition_endpoint_validation.json").write_text(json.dumps({"transitions": ends}, indent=1) + "\n")
    return res


def parity() -> dict:
    """T05: metric V2 per transition, replica (transition_sim TablePlayer) vs Godot (run_golden_tests_083.gd)"""
    g = json.loads((ROOT / "tests/animation/results/m083/golden_transitions_v083.json").read_text())["transitions"]
    tabs = json.loads(TAB.read_text())["transitions"]
    rows, worst, wk = {}, 0.0, None
    for src, dst in S.MATRIX:
        k = f"{src}->{dst}"
        r = S.run_v2(src, dst, {"table": tabs[k]}, make_player=S.TablePlayer)
        d = abs(r["max_excess_step_px"] - g[k]["max_excess_step_px"])
        rows[k] = {"replica_px": round(r["max_excess_step_px"], 4), "godot_px": round(g[k]["max_excess_step_px"], 4), "abs_diff_px": round(d, 4)}
        if d > worst:
            worst, wk = d, k
    doc = {"max_abs_diff_px": worst, "worst": wk, "transitions": rows}
    (ROOT / "tests/animation/results/m083/replica_parity.json").write_text(json.dumps(doc, indent=1) + "\n")
    print("parity max", worst, wk)
    return doc


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["audit", "continuity", "parity"])
    a = ap.parse_args()
    {"audit": audit, "continuity": continuity, "parity": parity}[a.cmd]()
    return 0


if __name__ == "__main__":
    sys.exit(main())
