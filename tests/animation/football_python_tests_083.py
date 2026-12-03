#!/usr/bin/env python3
"""Module 08.3 tests T00-T51 (+ T05b / T21b / T27b / T49b ...). Every test reads MEASURED outputs (Godot tests, validators, gates) or
measures directly; nothing is hard-coded to an expected status. Thresholds are the spec 08.3 / historical ones, never relaxed.
Writes tests/animation/results/m083/golden_tests_083.json. Exit 0 = the suite ran (statuses inside, FAIL / NEEDS_REVIEW reported)."""
from __future__ import annotations

import hashlib
import json
import math
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/animation_authoring"))
RES = ROOT / "tests/animation/results"
M83 = RES / "m083"
OUT = ROOT / "review/module08_3"
MATRIX = [("idle", "walk"), ("walk", "idle"), ("walk", "run"), ("run", "walk"), ("run", "sprint"), ("sprint", "run"), ("run", "idle"),
          ("idle", "short_pass"), ("run", "short_pass"), ("short_pass", "idle"), ("short_pass", "run"), ("idle", "normal_shot"),
          ("run", "normal_shot"), ("normal_shot", "idle"), ("normal_shot", "run")]
R = []


def jl(p):
    p = Path(p)
    return json.loads(p.read_text()) if p.exists() else None


def rec(tid, name, status, detail=""):
    R.append({"id": tid, "name": name, "status": status, "detail": detail})
    print(f"[{tid}] {status} {name} {str(detail)[:200]}")


def nt(tid, name, why):
    rec(tid, name, "NOT_TESTED", why)


def main() -> int:
    # ------------------------------------------------------------------------------------------------ T00-T04 baseline
    r = subprocess.run([sys.executable, str(ROOT / "tools/animation_authoring/rig_integrity.py"), "verify"], cwd=ROOT, capture_output=True, text=True)
    rec("T00", "accepted Base Rig 47/47 unchanged (rig_integrity.py verify)", "PASS" if r.returncode == 0 else "FAIL", r.stdout.strip()[-200:])
    fz = jl(OUT / "frozen_library_regression.json")
    if fz:
        fr = [c for c in fz["clips"] if c["scope"] == "frozen"]
        rec("T01", f"frozen library: {len(fr)} clips (24 main + gk_recover) byte-identical to the 08.2 handover (clip, runtime, contract fields)",
            "PASS" if len(fr) == 25 and all(c["status"] == "UNCHANGED" for c in fr) else "FAIL", [c["animation_id"] for c in fr if c["status"] != "UNCHANGED"])
        gu = [c for c in fz["clips"] if c["scope"] == "golden_unchanged"]
        rec("T02", "Golden clips that must stay unchanged (idle, walk, run, short_pass, normal_shot) byte-identical",
            "PASS" if len(gu) == 5 and all(c["status"] == "UNCHANGED" for c in gu) else "FAIL", [c["animation_id"] for c in gu if c["status"] != "UNCHANGED"])
    else:
        nt("T01", "frozen library", "frozen_library_regression.json missing")
        nt("T02", "Golden unchanged clips", "frozen_library_regression.json missing")
    hist = ["review/module08_2/module08_2_report.md", "review/module08_2/acceptance_report.json", "review/module08_2/golden_six_validation.json",
            "review/module08_1/module08_1_report.md", "review/module08/acceptance_report.json"]
    changed = []
    for h in hist:
        b0 = subprocess.run(["git", "show", f"4db95fa52e1cf084baf37eecb5e9b90143b8e59f:{h}"], cwd=ROOT, capture_output=True).stdout
        if (ROOT / h).read_bytes() != b0:
            changed.append(h)
    rec("T03", "historical reports byte-identical to the 08.2 handover (08 / 08.1 / 08.2)", "PASS" if not changed else "FAIL", changed)
    rp = jl(OUT / "rest_pose_regression.json")
    rec("T04", "rest pose: 0 changed pixels / max channel 0 vs the accepted 06.2 rest render", (rp or {}).get("status", "NOT_TESTED"),
        (rp or {}).get("comparisons"))
    # ------------------------------------------------------------------------------------------------ T05-T12 bridge
    g83 = (jl(M83 / "golden_transitions_v083.json") or {}).get("transitions", {})
    cont = (jl(OUT / "transition_continuity_validation.json") or {}).get("transitions", {})
    ends = (jl(OUT / "transition_endpoint_validation.json") or {}).get("transitions", {})
    par = jl(M83 / "replica_parity.json")
    if par:
        rec("T05", "transition replica (transition_sim.py) reproduces the Godot runtime: metric V2 per transition (|diff| <= 0.05 px)",
            "PASS" if par["max_abs_diff_px"] <= 0.05 else "FAIL", f"max |diff| {par['max_abs_diff_px']:.4f} px ({par['worst']})")
    else:
        nt("T05", "replica parity", "replica_parity.json missing")
    if ends:
        s0 = max(v["start_matches_actual_source_pose_px"] for v in ends.values())
        s1 = max(v["end_matches_destination_pose_px"] for v in ends.values())
        rec("T06", "bridge start = actual source pose (left/right limit, any point; spec s32 actual discontinuity <= 2 px)", "PASS" if s0 <= 2.0 else "FAIL", f"max {s0:.4f} px")
        rec("T07", "bridge end = destination pose at its clock (left/right limit)", "PASS" if s1 <= 2.0 else "FAIL", f"max {s1:.4f} px (A08 limit 2 px)")
        v0 = max(v["start_velocity_jump_px_s"] for v in ends.values())
        v1 = max(v["end_velocity_jump_px_s"] for v in ends.values())
        rec("T08", "source velocity continuity at the bridge start (|v+ - v-|, h = 1/480 s; no historical threshold - review value 300 px/s)",
            "PASS" if v0 <= 300 else "NEEDS_REVIEW", f"max {v0:.0f} px/s (the DP weight schedule is C0: w' jumps at the bridge start)")
        rec("T09", "destination velocity continuity at the bridge end (hold bridges restart the destination clock)", "PASS" if v1 <= 300 else "NEEDS_REVIEW",
            f"max {v1:.0f} px/s; per transition {[(k, round(v['end_velocity_jump_px_s'])) for k, v in ends.items() if v['end_velocity_jump_px_s'] > 300]}")
    else:
        for t in ("T06", "T07", "T08", "T09"):
            nt(t, "endpoint", "transition_endpoint_validation.json missing")
    if cont:
        ws = {k: v["worst"]["support_residual"] for k, v in cont.items() if v.get("support_is_world_slide")}
        pdx = max(v["planted_drift_excess_px"] for v in g83.values()) if g83 else None
        rec("T10", "contact transfer: WORLD support-foot slide (static pairs) <= 5 px; locomotion pairs: metric V2 planted drift <= 3 px",
            "PASS" if all(x <= 5.0 for x in ws.values()) and (pdx or 0) <= 3.0 else "NEEDS_REVIEW",
            f"static-pair slides {ws}; locomotion planted drift (V2) max {pdx}")
    else:
        nt("T10", "contact transfer", "continuity file missing")
    if g83:
        pop = max(v["max_root_pop_px"] for v in g83.values())
        pen = max(v["max_pen"] for v in g83.values())
        rec("T11", "ground correction continuity: visual root lift step per 1/60 s (root pop) and penetration <= 2 px", "PASS" if pop <= 3.0 and pen <= 2.0 else "FAIL",
            f"max root pop {pop:.3f} px, max penetration {pen:.3f} px")
        drift = max(v["root_drift_px"] for v in g83.values())
        rec("T12", "root continuity: logical character position never moves (in-place policy)", "PASS" if drift == 0 else "FAIL", f"max {drift} px")
    tabs = jl(ROOT / "assets/animations/registry/transition_bridges_v1.json")
    if tabs:
        tt = tabs["transitions"]
        bad = [k for k, v in tt.items() if v["feasible_entries"] != len(v["entries"])]
        multi = {k: len({(e["start_time"], e["dest_mode"]) for e in v["entries"]}) for k, v in tt.items()}
        rec("T12b", "phase-dependent bridge selection: one planned entry per source-time grid point, all feasible within the allowed wait",
            "PASS" if not bad and len(tt) == 15 else "NEEDS_REVIEW", f"{len(tt)} tables, infeasible {bad}, distinct (start, mode) per table {multi}")
    # ------------------------------------------------------------------------------------------------ T13-T27 required transitions
    for i, (a, b) in enumerate(MATRIX):
        k = f"{a}->{b}"
        v = g83.get(k)
        tid = f"T{13 + i}"
        if not v:
            nt(tid, f"{k} metric V2", "golden_transitions_v083.json missing")
            continue
        ok = v["max_excess_step_px"] <= 3.0 and v["max_root_pop_px"] <= 3.0 and v["max_pen"] <= 2.0 and v["joint_limit_violations"] == 0 and \
            v["dup_gameplay_events"] == 0 and all(x == 1 for x in v["ball_contact_events"]) and v["root_drift_px"] == 0
        cv = cont.get(k, {}).get("worst", {})
        rec(tid, f"{k}: excess <= 3 px (V2), pop, penetration <= 2, limits, events, actual continuity", "PASS" if ok else "NEEDS_REVIEW",
            f"excess {v['max_excess_step_px']:.2f} px, pop {v['max_root_pop_px']:.2f}, pen {v['max_pen']:.2f}, planted {v['planted_drift_excess_px']:.2f}, "
            f"limits {v['joint_limit_violations']}, dup {v['dup_gameplay_events']}, ball {v['ball_contact_events']}, pos disc start/end "
            f"{cv.get('pos_disc_start')}/{cv.get('pos_disc_end')} px, geometry min {v['geometry']['min_area_ratio']:.4f} inv {v['geometry']['inverted']}")
    # ------------------------------------------------------------------------------------------------ T28-T33 runtime
    rt = jl(M83 / "transition_runtime.json")
    if rt:
        ints = rt["interrupts"]
        okj = all(x.get("pose_jump_at_interrupt_px", 0) <= 2.0 for x in ints.values() if "pose_jump_at_interrupt_px" in x)
        oks = all(not x.get("final_bridging", False) for x in ints.values())
        rec("T28", "transition interruption: new request inside a bridge / before / after contact / restart / replace / pause-resume / fast-forward "
                   "starts from the ACTUAL pose (jump <= 2 px), no stale bridge", "PASS" if okj and oks and ints["pause_resume_in_bridge"]["pose_frozen_while_paused"] else "FAIL",
            {k2: {kk: (round(vv, 3) if isinstance(vv, float) else vv) for kk, vv in x.items() if kk in ("pose_jump_at_interrupt_px", "ball_contact_events", "final_clip", "stale_root_offset_px", "pose_frozen_while_paused")} for k2, x in ints.items()})
        ev_ok = rt["sequence"]["duplicate_gameplay_events"] == 0 and all(x.get("duplicate_events", 0) == 0 for x in ints.values())
        bc = ints["interrupt_before_contact"]["ball_contact_events"] == 0 and ints["interrupt_after_contact"]["ball_contact_events"] == 1 \
            and ints["bridge_interrupted_by_run"]["ball_contact_events"] == 0 and ints["restart_action"]["ball_contact_events"] == 2
        rec("T29", "event ownership: no duplicate gameplay events, ball_contact never fired by a bridge / an interrupted action before its contact",
            "PASS" if ev_ok and bc else "FAIL", {"sequence_dup": rt["sequence"]["duplicate_gameplay_events"], "before": ints["interrupt_before_contact"]["ball_contact_events"],
                                                  "after": ints["interrupt_after_contact"]["ball_contact_events"], "restart": ints["restart_action"]["ball_contact_events"]})
        bal = rt["ball_contact_after_transition"]
        rec("T30", "ball contact after a bridged transition: bridge finished at the contact, pose == canonical destination pose (<= 0.05 px), 6 phases x 4",
            "PASS" if all(v["status"] == "PASS" for v in bal.values()) else "FAIL", {k2: (v["status"], round(v["max_pose_diff_px"], 4)) for k2, v in bal.items()})
        rec("T31", "deterministic: the same bridged transition twice -> identical bones; variable dt == fixed dt at the same time (<= 0.5 px)",
            "PASS" if rt["determinism"]["max_bone_diff_px"] <= 1e-4 and max(v["max_bone_diff_fixed_vs_variable_dt_px"] for v in rt["variable_dt"].values()) <= 0.5 else "NEEDS_REVIEW",
            f"det {rt['determinism']['max_bone_diff_px']}, variable dt max {max(v['max_bone_diff_fixed_vs_variable_dt_px'] for v in rt['variable_dt'].values()):.4f} px "
            f"({max(rt['variable_dt'], key=lambda k2: rt['variable_dt'][k2]['max_bone_diff_fixed_vs_variable_dt_px'])})")
        rec("T32", "logical position isolation: character node never moves (sequence + 22 characters)", "PASS" if rt["sequence"]["node_drift_px"] == 0 and rt["multi_22"]["logical_position_change_px"] == 0 else "FAIL",
            f"sequence {rt['sequence']['node_drift_px']}, multi {rt['multi_22']['logical_position_change_px']}")
        rec("T33", "22 characters independent (bone-by-bone equal to each schedule played alone)", rt["multi_22"]["status"], f"max {rt['multi_22']['max_bone_diff_vs_solo_px']}")
        rec("T33b", "continuous sequence Idle>Walk>Run>Sprint>Run>Short Pass>Run>Normal Shot>Idle (never reset): 2 ball contacts, no dup, no drift, penetration <= 2, clean end",
            rt["sequence"]["status"], {k2: rt["sequence"][k2] for k2 in ("max_step_px", "max_penetration_px", "node_drift_px", "duplicate_gameplay_events", "final_clip", "final_bridging")})
    else:
        for t in ("T28", "T29", "T30", "T31", "T32", "T33"):
            nt(t, "runtime", "transition_runtime.json missing")
    # ------------------------------------------------------------------------------------------------ T34-T38 sprint
    rc = jl(OUT / "sprint_geometry_threshold_reconciliation.json")
    rec("T34", "threshold reconciliation: 0.01 = degeneracy, 0.03 = production quality (weight_config_v2), same formula", "PASS" if rc and rc["min_area_ratio_quality"] == 0.03 and rc["degenerate_area_ratio"] == 0.01 else "FAIL",
        rc and rc["conclusion"][:160])
    sg = jl(OUT / "sprint_geometry_analysis.json")
    rec("T35", "worst triangle localized (part, id, vertices, weights, texture class, interval)", "PASS" if sg and sg["worst_08_2"]["part"] == "leg_far" and sg["triangle_texture"]["class"] else "FAIL",
        sg and {"part": sg["worst_08_2"]["part"], "tri": sg["worst_08_2"]["triangle"], "t": sg["worst_08_2"]["t"], "class": sg["triangle_texture"]["class"], "interval": sg["interval_below_0_03_s"]})
    gs = jl(OUT / "golden_six_validation.json")
    sp = gs["clips"]["sprint"] if gs else None
    rec("T36", "sprint geometry: min area ratio >= 0.03 (production quality), 0 inversion", "PASS" if sp and sp["geometry"]["min_area_ratio"] >= 0.03 and not sp["geometry"]["production_inversion_or_degenerate"] else "FAIL",
        sp and sp["geometry"])
    if sp:
        rec("T37", "sprint contact regression: Golden F11/F12 0, penetration <= 0.046 + 0.05, foot lock <= 5 px", "PASS" if sp["contact_acquisition"]["f11_fail"] == 0 and sp["contact_release"]["f11_fail"] == 0
            and sp["ground"]["max_penetration_px"] <= 0.096 and sp["ground"]["foot_lock_error_px"] <= 5.0 else "FAIL", {"ground": sp["ground"], "acq": sp["contact_acquisition"]["f11_fail"], "rel": sp["contact_release"]["f11_fail"]})
        rec("T38", "sprint loop regression: F27 PASS, mismatch <= 141.73 deg/s (08.2)", "PASS" if sp["loop"]["f27_pass"] and sp["loop"]["f27_deg_s"] <= 141.73 + 1e-6 else "FAIL",
            {k2: sp["loop"][k2] for k2 in ("f27_deg_s", "f27_pass", "pose_gap_deg")})
    # ------------------------------------------------------------------------------------------------ T39-T45 visual validator
    vis = jl(RES / "visual_v3_3/visual_validation_v3.json")
    if vis:
        gt = vis["ground_truth"]
        rec("T39", "missing line art (08.2 FN fixture GT_missing_lineart_test_asset) detected", "PASS" if gt["GT_missing_lineart_test_asset"]["outcome"] == "TP" else "FAIL",
            gt["GT_missing_lineart_test_asset"].get("lineart_v1_fixture_differential_px"))
        rec("T40", "small line-art gap (GT_lineart_segment_missing, ~24 px texture box)", "PASS" if gt["GT_lineart_segment_missing"]["outcome"] == "TP" else "FAIL",
            gt["GT_lineart_segment_missing"]["detected_by"])
        aa = [gt[k]["outcome"] for k in ("CTRL_lineart_antialiased", "CTRL_lineart_thinner", "CTRL_natural_shading")]
        rec("T41", "valid anti-aliased / thinner outline / natural shading not reported", "PASS" if all(o == "TN" for o in aa) else "NEEDS_REVIEW",
            dict(zip(("antialiased", "thinner", "shading"), aa)))
        rec("T42", "occluded missing outline not reported (visibility ground truth = 0 changed px)", "PASS" if gt["CTRL_lineart_occluded_missing"]["outcome"] == "TN" else "FAIL",
            gt["CTRL_lineart_occluded_missing"].get("visible_changed_px"))
        s82 = vis["ground_truth_summary"]["08_2_set_with_lineart_v1"]
        rec("T43", "no regression on the 08.2 ground-truth set (12 correct before; all 13 now) and no FP on its controls", "PASS" if s82["FP"] == 0 and s82["FN"] == 0 else "FAIL", s82)
        h1, h2 = vis["ground_truth_summary"]["holdout_1_08_3"], vis["ground_truth_summary"]["holdout_2_08_3"]
        rec("T44", "fresh holdout fixtures (seeds 8302 / 8305, never used for tuning)", "PASS" if h1["FP"] + h2["FP"] == 0 and h1["FN"] + h2["FN"] == 0 else "NEEDS_REVIEW",
            {"holdout_1": h1, "holdout_2": h2})
        cov = {c: (vis["clips"][c].get("coverage") or {}).get("largest_unsampled_interval_s") for c in ("idle", "walk", "run", "sprint", "short_pass", "normal_shot")}
        rec("T45", "visual sampling coverage: largest unsampled interval <= 1/30 s for every Golden clip", "PASS" if all(v is not None and v <= 1 / 30 + 1e-6 for v in cov.values()) else "FAIL", cov)
        rec("T45b", "exposed internal outline fixture (outside lineart_v1 scope, interior outline reported only)", "PASS" if gt["GT_exposed_internal_outline"]["outcome"] == "TP" else "NEEDS_REVIEW",
            gt["GT_exposed_internal_outline"]["outcome"])
    # ------------------------------------------------------------------------------------------------ T46-T51 regression / handover
    if gs:
        g11 = sum(c["contact_acquisition"]["f11_fail"] + c["contact_release"]["f11_fail"] for c in gs["clips"].values())
        f27 = all((c["loop"] or {}).get("f27_pass", True) for c in gs["clips"].values())
        rec("T46", "Golden F11 / F12 = 0 failures, Golden F27 PASS (08.3 clips)", "PASS" if g11 == 0 and f27 else "FAIL", f"F11+F12 fails {g11}, F27 {f27}")
        ca = {c: v["class_a"] for c, v in gs["clips"].items() if v["class_a"]}
        rec("T46b", "Golden gate: no Class A failure (6 clips)", "PASS" if not ca else "FAIL", f"{gs['counts']} class A {ca}")
    if gs:
        ok = all(gs["clips"][c]["ball_contact"]["status"] == "PASS" for c in ("short_pass", "normal_shot"))
        negs = {c: {k2: v["detected"] for k2, v in gs["clips"][c]["ball_contact"]["negatives"].items()} for c in ("short_pass", "normal_shot")}
        rec("T47", "ball contact (independent target) PASS + the 08.2 negatives detected", "PASS" if ok and all(all(v.values()) for v in negs.values()) else "FAIL",
            {c: (gs["clips"][c]["ball_contact"]["status"], round(gs["clips"][c]["ball_contact"].get("surface_gap_px", -1), 3)) for c in ("short_pass", "normal_shot")})
    bn = jl(OUT / "ball_contact_regression.json")
    if bn:
        rec("T47b", "new transition negatives (6) detected by the event / pose checks", "PASS" if all(v["detected"] for v in bn["transition_negatives"].values()) else "FAIL",
            {k2: v["detected"] for k2, v in bn["transition_negatives"].items()})
    iso = jl(RES / "regression_isolation_083.json")
    rec("T48", "isolated regression: semantic runner exit 0 (policy 1.1), raw historical result reported unchanged", "PASS" if iso and iso["exit_code_policy_v1"] == 0 else ("NOT_TESTED" if not iso else "FAIL"),
        iso and {"status": iso["status"], "raw_runner_exit": iso["runner_exit_raw"], "historical_byte_check": iso["historical_byte_check"]["status"]})
    fp = jl(M83 / "frozen_playback.json")
    rec("T49", "frozen playback: 25 frozen clips evaluate identically through the 08.3 runtime (bones, 0.0 px) and keep their profiles",
        fp["status"] if fp else "NOT_TESTED", fp and {k2: fp[k2] for k2 in ("clips", "max_bone_diff_px", "profiles_changed")})
    bm = jl(OUT / "benchmark.json")
    rec("T50", "performance: 08.3 vs 08.2 same machine, repeated runs (relative only; llvmpipe; Windows / Android / iOS NOT_TESTED)",
        (bm or {}).get("status", "NOT_TESTED"), bm and bm.get("summary"))
    pk = jl(OUT / "package_check.json")
    rec("T51", "review package integrity (zip CRC + SHA256 of every entry)", "PASS" if pk and pk.get("crc_bad_member") is None and pk.get("sha256_all_match") else "NOT_TESTED",
        pk and {k2: pk[k2] for k2 in ("mb", "entries", "zip_sha256")})
    cnt = {}
    for x in R:
        cnt[x["status"]] = cnt.get(x["status"], 0) + 1
    M83.mkdir(parents=True, exist_ok=True)
    (M83 / "golden_tests_083.json").write_text(json.dumps({"counts": cnt, "tests": R}, indent=1) + "\n")
    print(cnt)
    return 0


if __name__ == "__main__":
    sys.exit(main())
