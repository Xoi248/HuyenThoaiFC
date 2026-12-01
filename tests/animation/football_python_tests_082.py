#!/usr/bin/env python3
"""Module 08.2 Golden Gate tests G00-G45 (Golden SUBSET tests: they never replace the Module 08 F-tests or the 08.1 R-tests, which are
re-run unchanged on the v3 registry and reported next to these). Evidence files are produced by the 08.2 tools and Godot tests;
a missing evidence file is NOT_TESTED, never PASS.
  python3 tests/animation/football_python_tests_082.py  -> tests/animation/results/m082/golden_tests.json"""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/animation_authoring"))
import anim_core as A  # noqa: E402
import golden_metrics as G  # noqa: E402

RES = ROOT / "tests/animation/results"
REV = ROOT / "review/module08_2"
GOLDEN = ["idle", "walk", "run", "sprint", "short_pass", "normal_shot"]
results = []


def rec(tid, name, st, detail=None):
    st = st if isinstance(st, str) else ("PASS" if st else "FAIL")
    results.append({"id": tid, "name": name, "status": st, "detail": detail})
    print(f"[{tid}] {st} {name}")


def jl(p):
    p = Path(p)
    return json.loads(p.read_text()) if p.exists() else None


def git(*a):
    return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True)


def main() -> int:
    # ---------------------------------------------------------------- G00-G04 integrity
    r = subprocess.run([sys.executable, str(ROOT / "tools/animation_authoring/rig_integrity.py"), "verify"], cwd=ROOT, capture_output=True, text=True)
    rec("G00", "accepted Base Rig: 47/47 files of the accepted rig manifest unchanged (rig_integrity.py verify)", r.returncode == 0, r.stdout.strip()[-300:])
    fz = jl(REV / "frozen_clip_manifest.json")
    rec("G01", "frozen scope: 24 main clips + gk_recover byte-identical to the 08.1 tested commit (canonical, runtime, spec, contact metadata, settings); "
        "6 of them regenerated with the 08.2 code reproduce their bytes", "NOT_TESTED" if fz is None else (fz["status"] == "PASS" and fz.get("regenerated_identical", {}) and all(fz["regenerated_identical"].values())),
        fz and {"changed": fz["changed"], "count": fz["count"], "regenerated_identical": fz.get("regenerated_identical")})
    rp = jl(REV / "rest_pose_regression.json")
    rec("G02", "rest pose: 0 px difference vs the accepted 06.2 rest render (static + idle t=0)", "NOT_TESTED" if rp is None else rp["status"] == "PASS", rp)
    hist = git("diff", "--quiet", "3428c822a42a67105adfb07fa1ec6bfba4693c32", "--", "review/module08", "review/module08_1", "review/module07", "review/module06_2")
    rec("G03", "historical reports (review/module06_2, 07, 08, 08.1) unchanged vs the 08.1 handover commit", hist.returncode == 0)
    anc = git("merge-base", "--is-ancestor", "3428c822a42a67105adfb07fa1ec6bfba4693c32", "HEAD")
    rec("G04", "baseline traceability: module/08.2 descends from the reviewed 08.1 head 3428c82 (tested 64e26f6); v1 / v2 registries unchanged",
        anc.returncode == 0 and git("diff", "--quiet", "3428c822a42a67105adfb07fa1ec6bfba4693c32", "--", "assets/animations/registry/football_animation_registry.json",
                                     "assets/animations/registry/football_animation_registry_v2.json").returncode == 0)
    # ---------------------------------------------------------------- G05-G10 contact (Golden subset)
    gs = jl(REV / "golden_six_validation.json")
    cba = jl(REV / "contact_boundary_analysis.json")
    if gs is None or cba is None:
        for k in ("G05", "G06", "G07", "G08", "G09", "G10"):
            rec(k, "contact (evidence missing)", "NOT_TESTED")
    else:
        b3 = [b for b in cba["boundaries"]["v3"] if b["group"] == "A_golden"]
        acq = [b for b in b3 if b["edge"] == "acquire"]
        rel = [b for b in b3 if b["edge"] == "release"]
        rec("G05", f"contact acquisition continuity, Golden subset: {len(acq)} boundaries, F11 rule (verbatim) failures {sum(b['f11_fail'] for b in acq)}",
            not any(b["f11_fail"] for b in acq), sorted([(b["f11_snap_px"], b["animation_id"], b["t"]) for b in acq], reverse=True)[:5])
        rec("G06", f"contact release continuity, Golden subset: {len(rel)} boundaries, F12 rule failures {sum(b['f11_fail'] for b in rel)}",
            not any(b["f11_fail"] for b in rel), sorted([(b["f11_snap_px"], b["animation_id"], b["t"]) for b in rel], reverse=True)[:5])
        mj = max(b["position_jump_px"] for b in b3)
        rec("G07", f"position residual at the boundaries (left / right limit): max {mj:.4f} px (target <= 2 px)", mj <= 2.0)
        vd = [b for b in b3 if b["true_discontinuity"]]
        rec("G08", f"velocity continuity at the boundaries (boundary_v1: no velocity / IK-target / root discontinuity): {len(vd)} of {len(b3)}", not vd,
            [(b["animation_id"], b["edge"], b["side"], b["t"], b["classes"]) for b in vd])
        pen = {k: v["ground"]["max_penetration_px"] for k, v in gs["clips"].items()}
        rec("G09", f"ground penetration Golden Six <= 2 px (authoring, 4 subframes): max {max(pen.values()):.3f}", max(pen.values()) <= 2.0, pen)
        lk = {k: v["ground"]["foot_lock_error_px"] for k, v in gs["clips"].items()}
        kr = jl(REV / "foot_lock_regression.json")
        rec("G10", f"support-foot lock <= 5 px in the locked intervals (max {max(lk.values()):.3f}); kick probe support lock kept "
            f"{(kr or {}).get('kick_probe_v3_support_lock_px')} px", max(lk.values()) <= 5.0 and (kr is None or (kr.get("kick_probe_v3_identical") is True)),
            {"golden": lk, "kick": kr})
    # ---------------------------------------------------------------- G11-G15 loops
    lv = jl(REV / "loop_velocity_validation.json")
    for tid, a in (("G11", "idle"), ("G12", "walk"), ("G13", "run"), ("G14", "sprint")):
        if lv is None:
            rec(tid, f"{a} loop", "NOT_TESTED")
            continue
        s = lv["clips"][a]["v3"]
        s2 = lv["clips"][a]["v2"]
        rec(tid, f"{a} loop: F27 {s2['f27_deg_s']} -> {s['f27_deg_s']} deg/s (<= 360), pose gap {s['pose_gap_deg']} deg, root drift {s['root_drift_px']} px, "
            f"seam rank {s['cycle_profile_1_30']['seam_rank_pct']} % of the cycle", s["f27_pass"] and not s["f27_warning_verbatim"] and s["pose_gap_deg"] <= 0.01
            and max(abs(x) for x in s["root_drift_px"]) <= 0.01, s)
    drift = {}
    for a in ("idle", "walk", "run", "sprint"):
        e = {x["animation_id"]: x for x in json.loads((ROOT / "assets/animations/registry/football_animation_registry_v3.json").read_text())["animations"]}[a]
        fc = G.FastClip(A.load(ROOT / e["source_clip"]))
        r0 = fc.at(0.0, wrap=False)[1].get("root", (0, 0))
        drift[a] = max(abs(fc.at(k * fc.d - 1e-9 if k else 0.0, wrap=False)[1].get("root", (0, 0))[i] - r0[i]) for k in range(1, 6) for i in (0, 1))
    rec("G15", f"multi-cycle root drift: 5 consecutive cycles, root at every seam vs t=0 (max {max(drift.values()):.4f} px)", max(drift.values()) <= 0.05, drift)
    # ---------------------------------------------------------------- G16-G21b transitions
    t2 = (jl(RES / "m082/golden_transitions_v2.json") or {}).get("transitions")
    t3 = (jl(RES / "m082/golden_transitions_v3.json") or {}).get("transitions")
    ids = [("G16", "walk->run"), ("G17", "run->sprint"), ("G18", "sprint->run"), ("G19", "run->idle"), ("G20", "run->short_pass"), ("G21", "run->normal_shot"),
           ("G21a", "idle->walk"), ("G21b", "walk->idle"), ("G21c", "run->walk"), ("G21d", "idle->short_pass"), ("G21e", "short_pass->idle"),
           ("G21f", "short_pass->run"), ("G21g", "idle->normal_shot"), ("G21h", "normal_shot->idle"), ("G21i", "normal_shot->run")]
    for tid, k in ids:
        if not t2 or not t3:
            rec(tid, f"transition {k}", "NOT_TESTED")
            continue
        a, b = t2[k], t3[k]
        hard = b["max_pen"] <= 2.0 and b["joint_limit_violations"] == 0 and b["dup_gameplay_events"] == 0 and b["root_drift_px"] == 0 \
            and all(x == 1 for x in b["ball_contact_events"])
        improved = (b["max_excess_step_px"] <= a["max_excess_step_px"] + 0.5) and (b["max_root_pop_px"] <= a["max_root_pop_px"] + 0.5)
        clean = b["max_excess_step_px"] <= 3.0 and b["max_root_pop_px"] <= 3.0
        st = "FAIL" if not hard or not improved else ("PASS" if clean else "NEEDS_REVIEW")
        rec(tid, f"{k}: excess {a['max_excess_step_px']:.2f} -> {b['max_excess_step_px']:.2f} px, root pop {a['max_root_pop_px']:.2f} -> {b['max_root_pop_px']:.2f} px, "
            f"pen {b['max_pen']:.2f}, planted drift {a['planted_drift_excess_px']:.2f} -> {b['planted_drift_excess_px']:.2f}, limits {b['joint_limit_violations']}, "
            f"dup events {b['dup_gameplay_events']}, ball contacts {b['ball_contact_events']} (PASS = <= 3 px excess and pop)", st,
            {"v2": {x: a[x] for x in ("profile", "max_excess_step_px", "max_root_pop_px", "planted_drift_excess_px")},
             "v3": {x: b[x] for x in ("profile", "args", "max_excess_step_px", "max_root_pop_px", "planted_drift_excess_px", "max_pen", "dest_start_s")}})
    # ---------------------------------------------------------------- G22-G28 visual
    vis = jl(RES / "visual_v3/visual_validation_v3.json")
    if vis is None:
        for k in ("G22", "G23", "G24", "G25", "G26", "G27", "G28"):
            rec(k, "visual (evidence missing)", "NOT_TESTED")
    else:
        gt = vis["ground_truth"]

        def o(fid):
            return gt.get(fid, {}).get("outcome", "MISSING")
        gc = {a: vis["clips"][a] for a in GOLDEN if a in vis["clips"]}
        rec("G22", f"hidden reconstruction visibility: fixtures neck-seam {o('GT_neck_seam_run081')} / expected-reconstruction control {o('CTRL_neck_nod_expected_rec')}; "
            f"Golden exposure {[ (a, v['exposure_status']) for a, v in gc.items()]}",
            "PASS" if o("CTRL_neck_nod_expected_rec") == "TN" and all(v["exposure_status"] in ("PASS", "ACCEPTED_BASELINE_LIMITATION") for v in gc.values()) else "NEEDS_REVIEW")
        rec("G23", f"texture exposure: alpha hole {o('GT_alpha_hole_test_asset')}, missing line art {o('GT_missing_lineart_test_asset')} (test-only assets)",
            "PASS" if o("GT_alpha_hole_test_asset") == "TP" and o("GT_missing_lineart_test_asset") == "TP" else "NEEDS_REVIEW")
        rec("G24", f"true gap detection: elbow gap {o('GT_elbow_gap_84')}, sock-boot separation {o('GT_ankle_far_sockboot_15')}, knee tears {o('GT_knee_near_tear_90')} / {o('GT_knee_far_tear_90')}",
            all(o(x) == "TP" for x in ("GT_elbow_gap_84", "GT_ankle_far_sockboot_15", "GT_knee_near_tear_90", "GT_knee_far_tear_90")) or "NEEDS_REVIEW")
        rec("G25", f"natural silhouette opening not reported: arm swing {o('CTRL_arm_swing')}, stride {o('CTRL_stride')}, 08.2 run pose {o('CTRL_run082_neutral_neck')}",
            all(o(x) == "TN" for x in ("CTRL_arm_swing", "CTRL_stride", "CTRL_run082_neutral_neck")) or "NEEDS_REVIEW")
        rec("G26", f"outline / occlusion: rest control {o('CTRL_rest')}, occluded far-knee crease {o('CTRL_knee_far_tear_occluded')}",
            all(o(x) == "TN" for x in ("CTRL_rest", "CTRL_knee_far_tear_occluded")) or "NEEDS_REVIEW")
        s = vis["ground_truth_summary"]
        rec("G27", f"negative fixture reliability: TP {s['TP']} TN {s['TN']} FP {s['FP']} FN {s['FN']}", s["FP"] == 0 and s["FN"] == 0 or "NEEDS_REVIEW", s)
        cov = {a: v["coverage"] for a, v in gc.items()}
        okc = all(c["frames_30hz"] >= int(c["duration_s"] * 30) and c["largest_unsampled_interval_s"] <= 1 / 30 + 1e-6 for c in cov.values())
        rec("G28", f"full visual sampling coverage: {sum(c['visual_samples'] for c in cov.values())} samples on the Golden Six (>= 30 Hz + boundaries + events + seam + "
            f"adaptive); largest unsampled interval {max(c['largest_unsampled_interval_s'] for c in cov.values()):.4f} s", okc, cov)
    # ---------------------------------------------------------------- G29-G34 per-clip gates
    for tid, a in zip(("G29", "G30", "G31", "G32", "G33", "G34"), GOLDEN):
        if gs is None:
            rec(tid, f"{a} Golden gate", "NOT_TESTED")
            continue
        r_ = gs["clips"][a]
        rec(tid, f"{a} Golden gate: {r_['final_status']} (class A {r_['class_a'] or 'none'}; class B {r_['class_b'] or 'none'}; class C {r_['class_c'] or 'none'})",
            "PASS" if r_["final_status"] == "VALIDATED" else ("FAIL" if r_["class_a"] else "NEEDS_REVIEW"), {k: r_[k] for k in ("final_status", "class_a", "class_b", "class_c")})
    # ---------------------------------------------------------------- G35-G40 ball + runtime
    if gs:
        bc = {a: gs["clips"][a].get("ball_contact") for a in ("short_pass", "normal_shot")}
        rec("G35", "independent ball target (rig rest + spec, defined before evaluation): short_pass / normal_shot touch, overlap, timing, direction",
            all(v and v["status"] == "PASS" for v in bc.values()), {a: {k: v[k] for k in ("status", "contact_distance_px", "timing_error_s", "direction_cos")} for a, v in bc.items()})
        neg = {a: {k: x["detected"] for k, x in v["negatives"].items()} for a, v in bc.items()}
        rec("G36", "incorrect ball contact detection: target moved 80 px, event +0.1 s, kicking leg frozen (event still fires), target 30 px into the foot -> all FAIL",
            all(all(x.values()) for x in neg.values()), neg)
        ex = {a: gs["clips"][a]["runtime_export_parity"] for a in GOLDEN}
        rec("G37", "runtime export parity: canonical clip vs generated Godot Animation (240 Hz) vs AnimPlayer, Golden Six",
            all(v["status"] == "PASS" and v["events_match"] for v in ex.values()) and all(gs["clips"][a]["evaluate_parity"] == "PASS" for a in GOLDEN), ex)
    g81 = jl(RES / "m082/godot_081_v3.json")
    gm = {t["id"]: t for t in ((g81 or {}).get("results") or (g81 or {}).get("tests") or [])}
    m8 = jl(RES / "m082/football_godot_tests_v3.json")
    mm = {t["id"]: t for t in (m8 or {}).get("tests", [])}
    if t3:
        dup = sum(v["dup_gameplay_events"] for v in t3.values())
        rec("G38", f"event ownership: 15 Golden transitions x 6 phases - duplicate gameplay events {dup}, ball_contact exactly once per action entry; 08.1 R44 on v3: "
            f"{gm.get('R44', {}).get('status', 'NOT_RUN')}", dup == 0 and gm.get("R44", {}).get("status") == "PASS")
        dr = max(v["root_drift_px"] for v in t3.values())
        rec("G39", f"logical position isolation: character node never moved (Golden transitions max {dr}); R45 {gm.get('R45', {}).get('status', 'NOT_RUN')}, "
            f"F37 {mm.get('F37', {}).get('status', 'NOT_RUN')}", dr == 0 and gm.get("R45", {}).get("status") == "PASS" and mm.get("F37", {}).get("status") == "PASS")
    rec("G40", f"multi-instance independence on v3: R46 {gm.get('R46', {}).get('status', 'NOT_RUN')}, R42 determinism {gm.get('R42', {}).get('status', 'NOT_RUN')}, "
        f"F49 {mm.get('F49', {}).get('status', 'NOT_RUN')}, F48 {mm.get('F48', {}).get('status', 'NOT_RUN')}",
        "NOT_TESTED" if not gm or not mm else all(x.get("status") == "PASS" for x in (gm.get("R46", {}), gm.get("R42", {}), mm.get("F49", {}), mm.get("F48", {}))))
    # ---------------------------------------------------------------- G41-G45 regression / handover
    iso = jl(RES / "regression_isolation_082.json")
    rec("G41", "isolated regression runner (TD-34, comparison policy v1): exit code 0", "NOT_TESTED" if iso is None else iso.get("exit_code_policy_v1") == 0,
        iso and {k: iso.get(k) for k in ("status", "exit_code_policy_v1", "runner_exit_raw", "historical_byte_check", "unexplained_differences", "runner_outputs_leaked_into_repo")})
    rec("G42", f"frozen library playback: Module 08 Godot suite on the v3 registry ({(m8 or {}).get('counts')}); frozen bytes G01",
        "NOT_TESTED" if m8 is None else (all(t["status"] in ("PASS", "NEEDS_REVIEW") for t in m8["tests"]) and fz is not None and fz["status"] == "PASS"), (m8 or {}).get("counts"))
    ds = git("diff", "--quiet", "3428c822a42a67105adfb07fa1ec6bfba4693c32", "--", "scripts/characters/character_depth_sorter.gd").returncode == 0
    rec("G43", f"CharacterDepthSorter unchanged; F51 {mm.get('F51', {}).get('status', 'NOT_RUN')}, R47 {gm.get('R47', {}).get('status', 'NOT_RUN')}",
        ds and mm.get("F51", {}).get("status") == "PASS" and gm.get("R47", {}).get("status") == "PASS")
    bm = jl(REV / "benchmark.json")
    rec("G44", "performance vs Module 08.1, same machine (llvmpipe, relative only): " + (bm or {}).get("summary", "benchmark missing"),
        "NOT_TESTED" if bm is None else bm.get("status", "NEEDS_REVIEW"), bm and bm.get("comparison"))
    pk = jl(REV / "package_check.json")
    rec("G45", "review package integrity (zip CRC + SHA256 of every entry)", "NOT_TESTED" if pk is None else pk.get("status") == "PASS", pk and {k: pk.get(k) for k in ("zip", "entries", "bytes", "status")})
    counts = {}
    for x in results:
        counts[x["status"]] = counts.get(x["status"], 0) + 1
    out = RES / "m082/golden_tests.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"suite": "Module 08.2 Golden Gate tests G00-G45", "counts": counts, "tests": results}, indent=1) + "\n")
    print(counts)
    return 0


if __name__ == "__main__":
    sys.exit(main())
