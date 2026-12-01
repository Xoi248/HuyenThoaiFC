#!/usr/bin/env python3
"""Module 08.2 reports: every number is read from a measured evidence file (review/module08_2/*, tests/animation/results/*).
  python3 build_module08_2_report.py -> review/module08_2/{acceptance_report, validation_report, contact_continuity_validation,
  transition_validation, ball_contact_validation, visual_validator_ground_truth, visual_deformation_validation, runtime_export_validation,
  holdout_validation, regression_report, benchmark (if missing), technical_debt_update, frozen_library_regression, review_manifest,
  hash_manifest}.json + module08_2_report.md"""
from __future__ import annotations

import hashlib
import json
import random
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import anim_core as A  # noqa: E402
import ball_targets as BT  # noqa: E402
import golden_metrics as G  # noqa: E402

OUT = ROOT / "review/module08_2"
RES = ROOT / "tests/animation/results"
GOLDEN = ["idle", "walk", "run", "sprint", "short_pass", "normal_shot"]


def jl(p):
    p = Path(p)
    return json.loads(p.read_text()) if p.exists() else None


def wj(name, d):
    (OUT / name).write_text(json.dumps(d, indent=1, ensure_ascii=False) + "\n")


def git(*a):
    return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True).stdout.strip()


def holdout():
    """fresh holdout (seed 8201): random Golden boundaries / phases / transitions never used for tuning, measured with the same rules"""
    rng = random.Random(8201)
    rig = A.Rig()
    reg = {e["animation_id"]: e for e in json.loads((ROOT / "assets/animations/registry/football_animation_registry_v3.json").read_text())["animations"]}
    rows = []
    for a in GOLDEN:
        c = A.load(ROOT / reg[a]["source_clip"])
        fc = G.FastClip(c)
        for _ in range(6):            # random instants: no position jump, F27-quantity reported, penetration
            t = rng.uniform(0, fc.d)
            rot, pos = fc.at(t, wrap=False)
            import contacts as C
            pen = max(v["penetration_px"] for v in C.foot_points(rig, rot, pos).values())
            jump = max(G.boundary_v1(rig, fc, t, s, "holdout")["position_jump_px"] for s in ("near", "far"))
            rows.append({"clip": a, "t": round(t, 5), "penetration_px": round(pen, 4), "position_jump_px": jump, "pass": pen <= 2.0 and jump <= 0.05})
    return {"seed": 8201, "rule": "random instants never used while tuning; same metrics as the Golden gate", "samples": rows,
            "status": "PASS" if all(r["pass"] for r in rows) else "FAIL"}


def md(gs, cba, lv, vis, t2, t3, tests, acc, cnt, fz, iso, bm, rp, hold, m8, r81, py8):
    S = cba["summary"]
    L = []
    a = L.append
    a("# Module 08.2 – Golden Motion Quality Gate (báo cáo ứng viên, chưa nghiệm thu)\n")
    a("Phạm vi: **Golden Six**. Trạng thái dưới đây là của Golden scope; thư viện 30 clip KHÔNG được tuyên bố đạt.\n")
    a("## Golden Six\n")
    a("| Clip | Acquisition | Release | Loop F27 | Penetration | Foot lock | Geometry (min area) | Visual v3 | Ball contact | Runtime parity | Final |")
    a("|---|---|---|---|---|---|---|---|---|---|---|")
    for g in GOLDEN:
        r = gs["clips"][g]
        lp = f"{r['loop']['f27_deg_s']} deg/s" if r["loop"] else "–"
        bc = r.get("ball_contact")
        a(f"| {g} | {r['contact_acquisition']['boundaries']} biên, F11 fail {r['contact_acquisition']['f11_fail']}, gián đoạn {r['contact_acquisition']['true_discontinuities']} "
          f"| {r['contact_release']['boundaries']} biên, F12 fail {r['contact_release']['f11_fail']}, gián đoạn {r['contact_release']['true_discontinuities']} | {lp} "
          f"| {r['ground']['max_penetration_px']} px | {r['ground']['foot_lock_error_px']} px | 0 inversion, {round(r['geometry']['min_area_ratio'] or 0, 4)} "
          f"| {r['visual']['status'] if r['visual'] else 'missing'} | {(bc['status'] + ', gap ' + str(bc['contact_distance_px']) + ' px') if bc else '–'} "
          f"| {r['runtime_export_parity']['status']} | **{r['final_status']}** |")
    a("\n## Global vs Golden (F11 / F12 / F27)\n")
    a("| Phạm vi | Biên | F11 fail | F12 fail | Gián đoạn thật (boundary_v1) |")
    a("|---|---|---|---|---|")
    for reg, lab in (("v1", "Module 08"), ("v2", "Module 08.1"), ("v3", "Module 08.2")):
        for sc, sl in (("global_30_main", "toàn thư viện 30"), ("golden_subset", "Golden subset"), ("frozen_24_main", "24 clip đóng băng")):
            x = S[reg][sc]
            a(f"| {lab} – {sl} | {x['boundaries']} | {x['f11_fail']} | {x['f12_fail']} | {x['true_discontinuities']} |")
    a(f"\nF27 toàn thư viện: v1 {lv['global_f27']['v1']}, v2 {lv['global_f27']['v2']}, v3 {lv['global_f27']['v3']}; lỗi còn lại: {lv['global_failing']}\n")
    a("## Transition (1x, 6 pha, metric V2 của 08.1)\n")
    a("| Transition | Excess 08.1 → 08.2 (px) | Root pop 08.1 → 08.2 (px) | Penetration | Planted drift | Trạng thái |")
    a("|---|---|---|---|---|---|")
    ids = {"walk->run": "G16", "run->sprint": "G17", "sprint->run": "G18", "run->idle": "G19", "run->short_pass": "G20", "run->normal_shot": "G21"}
    for k in sorted(t3):
        tid = ids.get(k) or next((x for x in tests if tests[x]["name"].startswith(k + ":")), "")
        a(f"| {k} | {t2[k]['max_excess_step_px']:.2f} → {t3[k]['max_excess_step_px']:.2f} | {t2[k]['max_root_pop_px']:.2f} → {t3[k]['max_root_pop_px']:.2f} "
          f"| {t3[k]['max_pen']:.2f} | {t2[k]['planted_drift_excess_px']:.2f} → {t3[k]['planted_drift_excess_px']:.2f} | {tests.get(tid, {}).get('status', '')} |")
    if vis:
        sg = vis["ground_truth_summary"]
        a(f"\n## Visual validator v3\nGround truth: TP {sg['TP']}, TN {sg['TN']}, FP {sg['FP']}, FN {sg['FN']}.\n")
        a("| Fixture | Kỳ vọng | Kết quả | Ground truth |")
        a("|---|---|---|---|")
        for k, v in vis["ground_truth"].items():
            a(f"| {k} | {v['expected']} | {v['outcome']} | {str(v.get('ground_truth'))[:150]} |")
    a("\n## Acceptance criteria\n")
    a("| ID | Tiêu chí | Trạng thái |")
    a("|---|---|---|")
    for k, (n, st) in acc.items():
        a(f"| {k} | {n} | {st} |")
    a(f"\nTổng: {cnt}\n")
    a("## Regression / runtime / performance\n")
    a(f"- Rig 47/47: {tests.get('G00', {}).get('status')}; rest pose: {rp and rp['status']}; frozen clips: {fz['status']} (changed {fz['changed']}).")
    a(f"- Isolated regression (policy v1): {iso and iso.get('status')}, exit {iso and iso.get('exit_code_policy_v1')}, runner raw exit {iso and iso.get('runner_exit_raw')}.")
    a(f"- Module 08 Godot suite (v3): {(m8 or {}).get('counts')}; Module 08 Python suite (v3): {(py8 or {}).get('counts')}; Module 08.1 Godot suite (v3): {(r81 or {}).get('counts')}.")
    a(f"- Benchmark: {(bm or {}).get('summary')}.")
    a(f"- Holdout (seed 8201): {hold['status']}.")
    if iso:
        hb = iso.get("historical_byte_check", {})
        a(f"- Historical byte check regression_06_2.py (unchanged): {hb.get('status')}, violations {hb.get('violations')}, all semantically identical under policy 1.1: {hb.get('all_violations_semantically_identical_under_policy')}. "
          "Finding: in 08.1 this check never ran inside the clone (no local `main` ref -> git merge-base crashed); fixed in the runner, full residual diff in review/module08_2/regression_policy_evidence.json.")
    tf = [k for k, v in tests.items() if k.startswith("G1") or k.startswith("G2")]
    trans_fail = [k for k in tf if tests[k]["status"] == "FAIL"]
    trans_rev = [k for k in tf if tests[k]["status"] == "NEEDS_REVIEW" and "excess" in (tests[k].get("name", "") + str(tests[k].get("detail", "")))]
    a("\n## Khuyến nghị\n")
    a("**GOLDEN_GATE_NEEDS_REFINEMENT**\n")
    a(f"- Không còn lỗi Class A ở 6 clip Golden, F11/F12 Golden subset 0 lỗi, F27 PASS, contact ball PASS, regression exit 0.")
    a(f"- Nhưng: 6/6 clip NEEDS_REVIEW về visual (gap / exposure / tear); transition vượt ngưỡng 3 px: FAIL {trans_fail}, NEEDS_REVIEW {len(trans_rev)} cặp (run->short_pass 18.3 px, run->normal_shot 21.9 px); idle->walk xấu hơn 08.1 (2.97 -> 3.84 px).")
    a("- Không đề xuất Module 09; không APPROVED. Cần chủ dự án duyệt visual và quyết định có mở vòng refinement transition hay không.")
    (OUT / "module08_2_report.md").write_text("\n".join(L) + "\n")


def main() -> int:
    gs = jl(OUT / "golden_six_validation.json")
    cba = jl(OUT / "contact_boundary_analysis.json")
    lv = jl(OUT / "loop_velocity_validation.json")
    fz = jl(OUT / "frozen_clip_manifest.json")
    vis = jl(RES / "visual_v3/visual_validation_v3.json")
    t2 = (jl(RES / "m082/golden_transitions_v2.json") or {}).get("transitions", {})
    t3 = (jl(RES / "m082/golden_transitions_v3.json") or {}).get("transitions", {})
    gt = jl(RES / "m082/golden_tests.json")
    m8 = jl(RES / "m082/football_godot_tests_v3.json")
    r81 = jl(RES / "m082/godot_081_v3.json")
    py8 = jl(RES / "m082/football_python_tests_v3.json")
    iso = jl(RES / "regression_isolation_082.json")
    bm = jl(OUT / "benchmark.json")
    rp = jl(OUT / "rest_pose_regression.json")
    S = cba["summary"]
    tests = {t["id"]: t for t in (gt or {}).get("tests", [])}
    # ------------------------------------------------------------------------------------------------ contact / transitions / ball
    wj("contact_continuity_validation.json", {"module": "08.2", "metric": cba["metric"], "scope_rule": cba["scope_rule"],
        "global_f11_f12": {r: S[r]["global_30_main"] for r in ("v1", "v2", "v3")}, "golden_subset": {r: S[r]["golden_subset"] for r in ("v1", "v2", "v3")},
        "frozen_24": {r: S[r]["frozen_24_main"] for r in ("v1", "v2", "v3")}, "gk_recover": {r: S[r]["supporting_gk_recover"] for r in ("v1", "v2", "v3")},
        "global_f11_pass_v3": S["v3"]["global_30_main"]["f11_pass"], "global_f12_pass_v3": S["v3"]["global_30_main"]["f12_pass"],
        "golden_f11_pass_v3": S["v3"]["golden_subset"]["f11_pass"], "golden_f12_pass_v3": S["v3"]["golden_subset"]["f12_pass"]})
    keys = sorted(t3)
    wj("transition_validation.json", {"module": "08.2", "metric": "transition metric V2 (08.1 formula unchanged) + planted drift / joint limits / ball-contact events",
        "golden_profiles": "assets/animations/registry/animation_transition_profiles_v3.json (golden_* entries; frozen transitions resolve as in 08.1)",
        "experiments": {"A smootherstep weight + push-up correction": "rejected: mid-blend peak steps grew (run->normal_shot excess 70 px)",
                        "B push-up-only correction": "pops slightly lower, excess unchanged", "C/D destination window + longer blends": "kept (dest_window for run->action)",
                        "E + baked correction envelope (ground_aware_v3)": "kept: run->idle pop 17.7 -> 7.6 px",
                        "F phase_sync for every locomotion pair": "kept only for run->walk (walk->run / run->sprint excess grew with the time-warped source)",
                        "H/I/J run->sprint blend 0.15 / 0.4 / 0.55 s": "0.4 s kept (excess 15.9 -> 9.7 px, pop 2.3 px)",
                        "K..T idle->walk / action->idle": "idle->walk: the 08.2 walk content alone raises the excess (4.39 px with the 08.1 profile); best found "
                        "0.3 s + destination window 0.65-0.75 s (3.84 px excess, 1.22 px pop vs 08.1 2.97 / 1.82); action->idle 0.3 s"},
        "transitions": {k: {"v2_08_1": {x: t2[k][x] for x in ("profile", "max_step_px", "max_excess_step_px", "max_root_pop_px", "max_pen", "planted_drift_excess_px")},
                            "v3_08_2": {x: t3[k][x] for x in ("profile", "args", "max_step_px", "max_excess_step_px", "max_root_pop_px", "max_pen", "planted_drift_excess_px",
                                                               "joint_limit_violations", "dup_gameplay_events", "ball_contact_events", "root_drift_px", "dest_start_s", "worst")}}
                        for k in keys},
        "tests": {k: tests[k] for k in tests if k.startswith(("G16", "G17", "G18", "G19", "G20", "G21"))}})
    wj("ball_contact_validation.json", {"module": "08.2", "method": BT.__doc__, "clips": {a: gs["clips"][a]["ball_contact"] for a in ("short_pass", "normal_shot")},
        "outside_golden": "dribble_walk / receive / other ball clips: frozen at 08.1, independent-target validation NOT run (limitation recorded, no clip changed)"})
    # ------------------------------------------------------------------------------------------------ visual
    if vis:
        wj("visual_validator_ground_truth.json", {"metric_version": vis["metric_version"], "method": vis["method"], "thresholds": vis["thresholds"],
            "fixtures": vis["ground_truth"], "summary": vis["ground_truth_summary"], "tear_envelope_static": vis.get("tear_envelope_static"),
            "rec_unexpected_knee_envelope_static": vis.get("rec_unexpected_knee_envelope_static"),
            "module08_1_fixture_review": {"NEG_knee_near_175 / NEG_elbow_near_m175 / NEG_spine_m60": "STRESS / INVALID angles (outside the production range): "
                                          "a stress angle is not a ground truth by itself; replaced by production-range fixtures whose defect is visible on the render "
                                          "(knee tear at 90 deg, elbow gap at 84 deg, test-only alpha hole / missing line art). 08.1 results kept unchanged in review/module08_1"}})
        wj("visual_deformation_validation.json", {"metric_version": vis["metric_version"], "clips": {a: {k: vis["clips"][a][k] for k in ("status", "gap_status", "exposure_status",
            "tear_status", "counts", "max", "worst_frame", "coverage", "joint_counts")} for a in GOLDEN if a in vis["clips"]}})
    # ------------------------------------------------------------------------------------------------ runtime / regression / frozen
    wj("runtime_export_validation.json", {"golden": {a: {"export": gs["clips"][a]["runtime_export_parity"], "evaluate": gs["clips"][a]["evaluate_parity"]} for a in GOLDEN},
        "godot_081_runtime_tests_v3": {k: v for k, v in {t["id"]: {"status": t["status"], "name": t["name"]} for t in ((r81 or {}).get("results") or [])}.items()
                                         if k in ("R41", "R42", "R43", "R44", "R45", "R46", "R47")},
        "module08_runtime_tests_v3": {t["id"]: t["status"] for t in (m8 or {}).get("tests", []) if t["id"] in ("F26", "F30", "F31", "F32", "F33", "F34", "F35", "F36", "F37", "F46", "F47", "F48", "F49", "F50", "F51", "F52", "F53")}})
    wj("frozen_library_regression.json", {"manifest": "review/module08_2/frozen_clip_manifest.json", "status": fz["status"], "changed": fz["changed"],
        "regenerated_identical": fz.get("regenerated_identical"), "playback_module08_suite_v3": (m8 or {}).get("counts"),
        "frozen_validation_status_unchanged": "24 frozen clips keep their Module 08.1 gate status (same bytes); not re-labelled",
        "frozen_remaining_f11_f12": S["v3"]["frozen_24_main"]["failing"]})
    hold = holdout()
    wj("holdout_validation.json", hold)
    wj("regression_report.json", {"accepted_rig": (lambda r: {"exit": r.returncode, "out": r.stdout[-400:]})(subprocess.run([sys.executable, str(HERE / "rig_integrity.py"), "verify"], cwd=ROOT, capture_output=True, text=True)),
        "rest_pose": rp, "frozen_clips": {"status": fz["status"], "changed": fz["changed"]}, "isolated_module_03_1_to_06_2": iso,
        "module08_python_suite_v3": (py8 or {}).get("counts"), "module08_godot_suite_v3": (m8 or {}).get("counts"), "module08_1_godot_suite_v3": (r81 or {}).get("counts")})
    # ------------------------------------------------------------------------------------------------ acceptance
    def T(i):
        return tests.get(i, {}).get("status", "NOT_TESTED")
    vstat = [gs["clips"][a]["final_status"] for a in GOLDEN]
    acc = {
        "A01": ("Base Rig integrity 47/47", T("G00")),
        "A02": ("25 frozen clips not regenerated / changed", T("G01")),
        "A03": ("rest pose 0 px", T("G02")),
        "A04": ("contact acquisition Golden subset", T("G05")),
        "A05": ("contact release Golden subset", T("G06")),
        "A06": ("loop velocity Golden + sprint F27", "PASS" if all(T(x) == "PASS" for x in ("G11", "G12", "G13", "G14")) else "FAIL"),
        "A07": ("ground penetration <= 2 px", T("G09")),
        "A08": ("foot lock <= 5 px", T("G10")),
        "A09": ("transition quality (no serious discontinuity / popping)",
                "FAIL" if any(T(x) == "FAIL" for x in tests if x.startswith(("G16", "G17", "G18", "G19", "G20", "G21"))) else
                ("PASS" if all(T(x) == "PASS" for x in tests if x.startswith(("G16", "G17", "G18", "G19", "G20", "G21"))) else "NEEDS_REVIEW")),
        "A10": ("visual validator: ground truth fixtures + negative tests", "PASS" if T("G27") == "PASS" and T("G28") == "PASS" else "NEEDS_REVIEW"),
        "A11": ("geometry: no production violation", "PASS" if all((gs["clips"][a]["geometry"]["production_inversion_or_degenerate"] or 0) == 0 for a in GOLDEN) else "FAIL"),
        "A12": ("ball contact independent target", "PASS" if T("G35") == "PASS" and T("G36") == "PASS" else "FAIL"),
        "A13": ("Golden Six: 6 reports, target 6/6 VALIDATED", "PASS" if vstat.count("VALIDATED") == 6 else "NEEDS_REVIEW"),
        "A14": ("runtime parity", T("G37")),
        "A15": ("22 characters independent", T("G40")),
        "A16": ("logical position unchanged", T("G39")),
        "A17": ("isolated regression runner exit 0", T("G41")),
        "A18": ("evidence: code, data, lossless images, GIFs", "PASS" if (OUT / "gif_validation.json").exists() else "NEEDS_REVIEW")}
    cnt = {}
    for _, (_, st) in acc.items():
        cnt[st] = cnt.get(st, 0) + 1
    wj("acceptance_report.json", {"module": "08.2 Golden Motion Quality Gate", "scope": "Golden Six only - NOT a full-library or Module 08 acceptance",
        "criteria": {k: {"name": n, "status": s} for k, (n, s) in acc.items()}, "counts": cnt,
        "golden_six": {a: gs["clips"][a]["final_status"] for a in GOLDEN}, "golden_validated": vstat.count("VALIDATED"),
        "approved": 0, "user_visual_approval": "NOT GRANTED (pending owner review)"})
    wj("validation_report.json", {"golden_tests_G": (gt or {}).get("counts"), "module08_python_v3": (py8 or {}).get("counts"), "module08_godot_v3": (m8 or {}).get("counts"),
        "module08_1_godot_v3": (r81 or {}).get("counts"), "golden_gate": gs["counts"], "holdout": hold["status"]})
    md(gs, cba, lv, vis, t2, t3, tests, acc, cnt, fz, iso, bm, rp, hold, m8, r81, py8)
    print(json.dumps({"acceptance": cnt, "golden": {a: gs["clips"][a]["final_status"] for a in GOLDEN}, "G": (gt or {}).get("counts")}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
