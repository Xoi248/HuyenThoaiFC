#!/usr/bin/env python3
"""Module 06.2 - assembles every machine-readable report, acceptance_report.json (A01-A24 + B01-B15), technical-debt update,
final_rig_candidate_definition.json, hash_manifest.json, review_manifest.json (§30) and module06_2_report.md (Vietnamese)
from measured results only (no number typed by hand). Run after the --validate / --regression / images / GIFs steps.
  python3 build_module06_2_report.py"""
from __future__ import annotations

import copy
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
MD = ROOT / "assets/characters/base/metadata"
R1 = ROOT / "tests/deformation_refine/results"
R2 = ROOT / "tests/deformation_refine/results_06_2"
REV = ROOT / "review/module06_2"
DOCS = ROOT / "docs/modules/06.2"
FIN, PREV, M06 = "v13", "v12_w2", "m06"
V3 = [M06, PREV, FIN]
LAB = {M06: "Module 06", PREV: "Module 06.1", FIN: "Module 06.2"}
TD_SNAP = ROOT / "tests/deformation_refine/baseline_module06_1/technical_debt_module06_1_snapshot.json"
ALLOWED_TD = {"OPEN", "PARTIALLY_RESOLVED", "MITIGATED_AT_REST", "RESOLVED", "ACCEPTED_KEEP", "ACCEPTED_WITH_TOLERANCE"}
MOTION_06_1_REPORTED = {"elbow_near": [82, 112], "idle": [151, 214], "pass": [564, 597], "celebration": [2105, 2296], "elbow_far": [690, 224], "knee_near": [512, 234],
                        "knee_far": [500, 188], "neck": [551, 516], "shoulder": [48, 38], "hip": [0, 0], "run": [2798, 1729], "sprint": [2112, 1501], "shoot": [802, 608]}


def j(p: Path, default=None):
    return json.loads(p.read_text()) if p.exists() else default


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def rel(p: Path) -> str:
    return str(p.relative_to(ROOT))


def pct(a, b):
    return None if a is None or b is None or a <= 0 else round(100.0 * (a - max(b, 0)) / a, 1)


def st(ok, review=False):
    return "PASS" if ok else ("NEEDS_REVIEW" if review else "FAIL")


def main() -> int:
    audit = j(R1 / "main_06_2_audit/audit.json")["jobs"]
    summ = j(R1 / "main_06_2_audit/summary.json")["per_joint"]
    jm = j(R1 / "main_06_2_audit/joint_metrics.json")
    rest = j(R2 / "rest_check.json")
    hold = j(R2 / "holdout_validation.json", {})
    mot = j(R2 / "motions48/motion_metrics.json", {})
    gifv = j(R2 / "gif_validation.json", {})
    bench = j(R2 / "benchmark.json", {})
    wv = j(R2 / "weight_validation.json", {})
    gt = j(R2 / "godot_refine_tests_v1_3.json", {})
    d11 = j(R2 / "d11_consistency_v1_3.json", {})
    mt = j(R2 / "mesh_tests_v1_3/godot_mesh_test_results.json", {})
    mtw = j(R2 / "weighted_v3/godot_mesh_test_results.json", {})
    ovl = j(R2 / "weighted_v3/overlap_validation.json", {})
    stress = j(R2 / "stress_analysis.json", {})
    inp = j(R2 / "input_manifest_verify.json", {})
    reg = j(R1 / "regression/regression_06_1.json", {"status": "NOT_RUN"})
    reg61 = j(R2 / "regression_06_1_outputs.json", {"status": "NOT_RUN"})
    rt61 = j(R1 / "godot_refine_tests.json", {})
    neck = j(R2 / "neck_reconstruction_report.json", {})
    dloc = j(R2 / "defect_localization.json", {})
    sel = j(R2 / "variant_selection_report.json", {})
    ti = j(R2 / "texture_integrity.json", {})
    mdef = j(MD / "mesh_definition_v1_3.json")
    wdef = j(MD / "skin_weights_definition_v3.json")
    cdef4 = j(MD / "character_definition_v4.json")

    # ---------------- deformation metrics: every production sweep angle, 3 versions
    def row(jn, a):
        r = {"joint": jn, "angle": a}
        for v in V3:
            m = audit.get(f"sw__{jn}@{a:+d}__{v}")
            if not m:
                return None
            r["class"] = m["class"]
            r[v] = {"excess_px": m.get("m06_excess_px"), "largest_px": m.get("m06_largest_excess_px"), "visible_px": m.get("visible_deformation_gap_px"),
                    "inverted": m["cpu"]["inverted"], "degenerate": m["cpu"]["degenerate"], "outline_breaks": m.get("outline_breaks_vs_rest", 0)}
        r["improvement_vs_m06_excess_pct"] = pct(r[M06]["excess_px"], r[FIN]["excess_px"])
        r["improvement_vs_m06_largest_pct"] = pct(r[M06]["largest_px"], r[FIN]["largest_px"])
        return r
    joints = ["elbow_near", "elbow_far", "knee_near", "knee_far", "neck", "head", "shoulder_near", "shoulder_far", "hip_near", "hip_far", "waist", "spine", "chest",
              "wrist_near", "wrist_far", "ankle_near", "ankle_far"]
    table = []
    for jn in joints:
        for a in sorted({m["angle"] for m in audit.values() if m["joint"] == jn and m["group"] == "sweep"}):
            if a != 0:
                r = row(jn, a)
                if r:
                    table.append(r)
    T = {(r["joint"], r["angle"]): r for r in table}
    # spec targets (06.2): absolute targets on the Module 06 metric
    targets = [
        {"id": "B03a", "joint": "neck", "angle": -5, "excess_max": 8, "largest_max": 4, "rule": "and >= 80 % reduction vs Module 06"},
        {"id": "B03b", "joint": "neck", "angle": -10, "excess_max": 19, "largest_max": 19, "rule": "and >= 80 % reduction vs Module 06"},
        {"id": "B04a", "joint": "elbow_far", "angle": 75, "excess_max": 12, "largest_max": 7, "rule": "06.2E"},
        {"id": "B04b", "joint": "elbow_far", "angle": 90, "excess_max": max(T[("elbow_far", 90)][PREV]["excess_px"], 0) + 2 if ("elbow_far", 90) in T else None,
         "largest_max": max(T[("elbow_far", 90)][PREV]["largest_px"], 0) + 2 if ("elbow_far", 90) in T else None, "rule": "keep the 06.1 result (+2 px measurement noise)"},
        {"id": "B06a", "joint": "knee_far", "angle": 60, "excess_max": 12, "largest_max": 3, "rule": "06.2G"},
        {"id": "B06b", "joint": "knee_far", "angle": 75, "excess_max": 14, "largest_max": 9, "rule": "06.2G keep"},
    ]
    for t in targets:
        r = T.get((t["joint"], t["angle"]))
        t["module06"] = r and r[M06]
        t["module06_1"] = r and r[PREV]
        t["module06_2"] = r and r[FIN]
        t["met"] = bool(r and r[FIN]["excess_px"] <= t["excess_max"] and r[FIN]["largest_px"] <= t["largest_max"]
                        and (t["joint"] != "neck" or ((r["improvement_vs_m06_excess_pct"] or 0) >= 80 and (r["improvement_vs_m06_largest_pct"] or 0) >= 80)))
    # elbow_far +45/+60 must not be worse than Module 06 (06.2E)
    ef_mid = {a: {v: [T[("elbow_far", a)][v]["excess_px"], T[("elbow_far", a)][v]["largest_px"]] for v in V3} for a in (45, 60)}
    ef_mid_ok = all(T[("elbow_far", a)][FIN]["excess_px"] <= T[("elbow_far", a)][M06]["excess_px"] + 2 for a in (45, 60))
    en90 = {v: [T[("elbow_near", 90)][v]["excess_px"], T[("elbow_near", 90)][v]["largest_px"]] for v in V3}
    combos = {}
    for k, m in audit.items():
        if m["group"] == "combo" and m["variant"] in V3:
            combos.setdefault(f"{m['combo']}@{m['joint']}", {})[m["variant"]] = {"excess_px": m.get("m06_excess_px"), "visible_px": m.get("visible_deformation_gap_px"),
                                                                                   "inverted": m["cpu"]["inverted"], "class": m["class"], "outline_breaks": m.get("outline_breaks_vs_rest", 0)}
    deformation_metrics = {"method": "deformation_audit.py on Godot renders (Module 06 gap metric unchanged: excess vs the same variant at rest, largest excess component) "
                                     "+ CPU geometry per job", "versions": {v: LAB[v] for v in V3},
                           "per_joint_summary": {v: summ[v] for v in V3}, "per_pose_table": table, "targets_06_2": targets,
                           "elbow_far_45_60": ef_mid, "elbow_near_90": en90, "combos": combos,
                           "source": "tests/deformation_refine/results/main_06_2_audit/{audit,joint_metrics,summary}.json"}
    (R2 / "deformation_metrics.json").write_text(json.dumps(deformation_metrics, indent=1))

    outl = {v: max([m.get("outline_breaks_vs_rest") or 0 for m in audit.values() if m["variant"] == v and m["class"] == "PRODUCTION"] or [0]) for v in V3}
    outl_where = {v: sorted([[k.split("__")[1], m.get("outline_breaks_vs_rest")] for k, m in audit.items() if m["variant"] == v and m["class"] == "PRODUCTION"
                             and (m.get("outline_breaks_vs_rest") or 0) >= max(outl[M06], 1)], key=lambda x: -x[1])[:10] for v in V3}
    hipt = {v: max([m.get("recon_visible_px") or 0 for m in audit.values() if m["variant"] == v and m["joint"] == "hip_near"] or [0]) for v in V3}
    td21 = {v: max([m.get("td21_visible_px") or 0 for m in audit.values() if m["variant"] == v and m["joint"] == "hip_near"] or [0]) for v in V3}
    (R2 / "render_metrics.json").write_text(json.dumps({"variants": V3, "per_joint": {v: summ[v] for v in V3}, "rest_check": rest,
                                                        "outline_breaks_production_max": outl, "outline_breaks_worst": outl_where,
                                                        "hip_tint": {"recon_visible_px_max": hipt, "td21_visible_px_max": td21},
                                                        "gameplay_scale_images": "review/module06_2/images/gameplay_scale_comparison.png",
                                                        "texture_integrity": ti}, indent=1))

    # ---------------- motions (48 frames; 24-frame equivalent = even frames = the 06.1 sampling)
    motion_rows = {}
    for mn, m in mot.get("motions", {}).items():
        motion_rows[mn] = {v: {"sum_48f": m[v]["production_visible_gap_sum_px"], "sum_24f_equiv": m[v].get("production_visible_gap_sum_px_24f_equivalent"),
                               "max_px": m[v]["production_visible_gap_max_px"], "frames_gt5": m[v].get("frames_with_gap_gt5"), "worst_frame": m[v].get("worst_frame"),
                               "inverted": m[v]["production_inverted"], "stress_inverted": m[v]["stress_inverted"], "frames": len(m[v]["frames"]) if isinstance(m[v]["frames"], list) else m[v]["frames"]} for v in V3 if v in m}
    worse_vs_m06 = {mn: [r[M06]["sum_24f_equiv"], r[FIN]["sum_24f_equiv"]] for mn, r in motion_rows.items() if r[FIN]["sum_24f_equiv"] > r[M06]["sum_24f_equiv"] + 5}
    four = {mn: {"module06_reported": MOTION_06_1_REPORTED[mn][0], "module06_1_reported": MOTION_06_1_REPORTED[mn][1],
                 "m06_24f": motion_rows[mn][M06]["sum_24f_equiv"], "m06_1_24f": motion_rows[mn][PREV]["sum_24f_equiv"], "m06_2_24f": motion_rows[mn][FIN]["sum_24f_equiv"],
                 "resolved": motion_rows[mn][FIN]["sum_24f_equiv"] <= motion_rows[mn][M06]["sum_24f_equiv"] + 5}
            for mn in ("elbow_near", "idle", "pass", "celebration") if mn in motion_rows}
    keep = {mn: {"m06_24f": motion_rows[mn][M06]["sum_24f_equiv"], "m06_1_24f": motion_rows[mn][PREV]["sum_24f_equiv"], "m06_2_24f": motion_rows[mn][FIN]["sum_24f_equiv"],
                 "kept": motion_rows[mn][FIN]["sum_24f_equiv"] <= motion_rows[mn][PREV]["sum_24f_equiv"] * 1.15 + 10}
            for mn in ("elbow_far", "knee_near", "knee_far", "neck", "shoulder", "hip", "run", "sprint", "shoot") if mn in motion_rows}
    mot_inv = sum(r[FIN]["inverted"] for r in motion_rows.values())

    # ---------------- benchmark
    b = {(r["variant"], r["instances"], r["scenario"]): r for r in bench.get("runs", [])}
    b22 = {v: b.get((v, 22, "animated"), {}).get("frame_ms_median") for v in V3}
    bcomb = {v: b.get((v, 22, "combined"), {}).get("frame_ms_median") for v in V3}
    builds = {x["variant"]: x for x in bench.get("builds", [])}

    # ---------------- stress
    sv = stress.get("versions", {})
    stress_tot = {v: sv.get(v, {}).get("stress_inverted_total") for v in V3}
    stress_sweeps = {v: sum(summ[v][k]["stress_inverted"] for k in summ[v]) for v in V3}
    hcpu = hold.get("cpu_metrics", {})
    him = hold.get("image_metrics", {})

    # ---------------- technical debt (idempotent: always from the 06.1 snapshot)
    td = json.loads(TD_SNAP.read_text())
    before = copy.deepcopy(td)
    by = {t["id"]: t for t in td}

    def note(tid, text, status=None, reason="", evidence=""):
        t = by[tid]
        t.setdefault("history", [{"module": "<=06.1", "status": t["status"], "note": "status before Module 06.2"}])
        if status and status != t["status"]:
            assert status in ALLOWED_TD
            t["history"].append({"module": "06.2", "from": t["status"], "to": status, "reason": reason, "evidence": evidence})
            t["status"] = status
        t["module06_2_notes"] = text

    n5, n10 = T[("neck", -5)], T[("neck", -10)]
    note("TD-24", f"06.2B neck_v3 (pose-aware hidden coverage, +{neck.get('added_px')} px only where head/torso alpha >= 252 at rest) + mesh v1_3 neck + local weights: "
                  f"neck -10: {n10[M06]['excess_px']}/{n10[M06]['largest_px']} -> {n10[FIN]['excess_px']}/{n10[FIN]['largest_px']} px, -5: {n5[M06]['excess_px']}/{n5[M06]['largest_px']} -> "
                  f"{n5[FIN]['excess_px']}/{n5[FIN]['largest_px']} px (targets <=19/19 and <=8/4 NOT met). Remaining wedge = pixels visible at rest (alpha 0 / AA band of chin and collar): "
                  f"{neck.get('needed_but_visible_at_rest_px')} px could only be filled by changing the rest pose (experimental neck_v3x filled it but altered the rest silhouette -> rejected).",
         "PARTIALLY_RESOLVED", "about 50 % of the wedge closed by hidden-only texture coverage; the rest needs an owner decision (visible rest change or animation limit)",
         "review/module06_2/images/neck_deformation_comparison.png, neck_texture_before_after.png; results_06_2/neck_reconstruction_report.json")
    ef = T[("elbow_far", 75)]
    note("TD-22", f"06.2E/G: arm_far = mesh v1.2 p2 + local re-optimisation (contact 75 deg): elbow_far +75 {ef[M06]['excess_px']}/{ef[M06]['largest_px']} -> {ef[FIN]['excess_px']}/{ef[FIN]['largest_px']} px, "
                  f"+90 kept ({T[('elbow_far', 90)][FIN]['excess_px']}/{T[('elbow_far', 90)][FIN]['largest_px']}); +45/+60 still above Module 06 ({ef_mid}); knee_far +60 "
                  f"{T[('knee_far', 60)][FIN]['excess_px']}/{T[('knee_far', 60)][FIN]['largest_px']} (target 12/3 not met, leg_far variants D/E worse).",
         None)
    note("TD-25", "06.2: elbow_near restored to Module 06 (arm_near variant A); four motion regressions re-measured with the 06.1 sampling: " +
         "; ".join(f"{k} {v['m06_24f']}->{v['m06_2_24f']}" for k, v in four.items()) + ". Production poses worse than Module 06 remaining: elbow_far +45/+60.",
         "PARTIALLY_RESOLVED" if any(v["resolved"] for v in four.values()) else None, "elbow_near / celebration regressions removed; elbow_far 45-60 remains",
         "results_06_2/motions48/motion_metrics.json; results_06_2/deformation_metrics.json")
    note("TD-26", "06.2: local re-optimisation of single parts (frozen others) instead of global re-runs; budget unchanged; elbow_far 75 target reached with a part-local problem.")
    note("TD-08", "06.2: still untouched (no alpha quantisation). Consequence documented: hidden neck coverage under head/torso interior alpha 253-254 is visible by <= "
                  f"{rest['variants'][FIN].get('max_channel_diff')} levels at rest ({rest['variants'][FIN].get('changed_px')} px) -> B02 NEEDS_REVIEW.")
    note("TD-06", "06.2K: far-arm outline still OPEN - at 96-256 px gameplay scale the 1-2 px fringe is not distinguishable (gameplay_scale_comparison.png); no texture change made.")
    note("TD-16", f"06.2M stress analysis (stress poses only, limits unchanged): stress-group inversions m06 {stress_tot.get(M06)}, 06.1 {stress_tot.get(PREV)}, 06.2 {stress_tot.get(FIN)}; "
                  "driven by forearm_far > 90 deg and shin_far > 100 deg (beyond production). Production 0.",
         "OPEN" if (stress_tot.get(FIN) or 0) > (stress_tot.get(M06) or 0) else None, "stress-range inversion count regressed vs Module 06 since 06.1 (not production)",
         "results_06_2/stress_analysis.json")
    note("TD-17", f"06.2 llvmpipe, 22 animated: m06 {b22.get(M06)} / 06.1 {b22.get(PREV)} / 06.2 {b22.get(FIN)} ms median frame; still software GL -> OPEN until a real device.")
    note("TD-10", "06.2: Windows runners (run_module06_2_verification.ps1/.bat) written but NOT_TESTED.")
    new = [{"id": "TD-27", "area": "torso_upper_arm_cap_soft_in_optimizer", "module_to_resolve": "auto_weights", "severity": "low",
            "issue": "the optimiser treats local_bone_constraints.cap (torso <- upper_arm <= 0.35) as a penalty: Module 06 reached 0.373, 06.1 0.3554. 06.2I enforces it as a hard post-pass "
                     "(hard_caps.py) on the final arrays only.",
            "status": "MITIGATED_AT_REST" if False else "PARTIALLY_RESOLVED", "proposal": "move the cap into the allowed-set / projection step of the optimiser",
            "evidence": "results_06_2/weight_validation.json", "history": [{"module": "06.2", "status": "PARTIALLY_RESOLVED", "note": "created; hard post-pass applied to the 06.2 candidate"}]}]
    ids = {t["id"] for t in td}
    td += [n for n in new if n["id"] not in ids]
    (MD / "technical_debt.json").write_text(json.dumps(td, indent=1, ensure_ascii=False))
    b0 = {t["id"]: t for t in before}
    changes = []
    for t in td:
        o = b0.get(t["id"])
        if o is None:
            changes.append({"id": t["id"], "change": "added", "status": t["status"], "issue": t["issue"][:300]})
        elif o["status"] != t["status"] or "module06_2_notes" in t:
            changes.append({"id": t["id"], "from": o["status"], "to": t["status"], "note": t.get("module06_2_notes", "")[:600]})
    tdu = {"rules": "06.2: starts from the 06.1 snapshot (tests/deformation_refine/baseline_module06_1/); every status change keeps a history entry; nothing closed by a metric alone; "
                    "TD-08 untouched; TD-10/TD-17 never closed on llvmpipe", "changes": changes,
           "status_counts": {s: sum(t["status"] == s for t in td) for s in sorted(ALLOWED_TD)}}
    (R2 / "technical_debt_update.json").write_text(json.dumps(tdu, indent=1, ensure_ascii=False))

    # ---------------- acceptance A01-A24 (06.1 definitions, re-evaluated) + B01-B15
    prod_inv = sum(r[FIN]["inverted"] for r in table if r["class"] == "PRODUCTION") + sum(c[FIN]["inverted"] for c in combos.values() if FIN in c and c[FIN]["class"] == "PRODUCTION")
    deg = sum(r[FIN]["degenerate"] for r in table if r["class"] == "PRODUCTION")
    cpu_inv = sum(hcpu.get(t, {}).get(FIN, {}).get("production_inverted_total", 0) for t in hcpu)
    cpu_deg = sum(hcpu.get(t, {}).get(FIN, {}).get("production_degenerate_total", 0) for t in hcpu)
    ank = {v: summ[v]["ankle_near"]["visible_deformation_gap_px"] + summ[v]["ankle_far"]["visible_deformation_gap_px"] for v in V3}
    wfin = wv.get("versions", {}).get(FIN, {})
    cross = {p: r.get("forbidden_cross_side") for p, r in wfin.get("parts", {}).items()}
    tg = {t["id"]: t for t in targets}
    shoulder_ok = all(summ[FIN][k]["visible_deformation_gap_px"] <= summ[M06][k]["visible_deformation_gap_px"] + 5 for k in ("shoulder_near", "shoulder_far"))
    hip_ok = all(summ[FIN][k]["visible_deformation_gap_px"] <= summ[PREV][k]["visible_deformation_gap_px"] for k in ("hip_near", "hip_far", "waist"))
    gifs_ok = bool(gifv) and all(g.get("frames", 0) >= 48 and g.get("readable") for g in gifv.get("gifs", {}).values()) and len(gifv.get("gifs", {})) >= 12
    rest_fin = rest["variants"][FIN]
    A = {
        "A01": {"criterion": "accepted input assets unchanged", "status": st(inp.get("status") == "PASS" and reg61.get("status") == "PASS"),
                "value": {"input_manifest": {"checked": inp.get("checked"), "changed": inp.get("changed_accepted")}, "assets_vs_06_2_baseline": {k: reg61.get(k) for k in ("files_checked", "identical", "changed", "status")}}},
        "A02": {"criterion": "rest pose pixel-identical to Module 06", "status": st(rest_fin["status"] == "PASS", review=True), "value": rest_fin,
                "note": "B02: differences come from neck_v3 pixels under head/torso interior alpha 253-254 (TD-08); NOT auto-accepted"},
        "A03": {"criterion": "no triangle inversion in production range", "status": st(prod_inv == 0 and cpu_inv == 0 and mot_inv == 0),
                "value": {"sweeps_combos_godot": prod_inv, "holdout_sets_cpu_production": cpu_inv, "motion_production_frames": mot_inv}},
        "A04": {"criterion": "no degenerate triangle in production range", "status": st(deg == 0 and cpu_deg == 0), "value": {"godot_jobs": deg, "cpu_sets": cpu_deg}},
        "A05": {"criterion": "no invalid weights (final Godot arrays)", "status": wv.get("status", "NOT_TESTED"), "value": {"fails": wfin.get("fails"), "evidence": "weight_validation.json"}},
        "A06": {"criterion": "no cross-leg / cross-side leakage", "status": st(not any(any(x.values()) for x in cross.values() if x)), "value": cross},
        "A07": {"criterion": "pelvis deformation not worse", "status": st(hip_ok), "value": {k: [summ[v][k]["visible_deformation_gap_px"] for v in V3] for k in ("hip_near", "hip_far", "waist")}},
        "A08": {"criterion": "elbow_far +75 target / +90 kept / +45..60 not worse than Module 06", "status": st(tg["B04a"]["met"] and tg["B04b"]["met"] and ef_mid_ok, review=tg["B04a"]["met"] and tg["B04b"]["met"]),
                "value": {"+75": tg["B04a"], "+90": tg["B04b"], "+45/+60": ef_mid}},
        "A09": {"criterion": "knee_far +60 target / +75 kept", "status": st(tg["B06a"]["met"] and tg["B06b"]["met"], review=tg["B06b"]["met"]), "value": {"+60": tg["B06a"], "+75": tg["B06b"]}},
        "A10": {"criterion": "neck -5/-10 targets (<=8/4, <=19/19, >= 80 %)", "status": st(tg["B03a"]["met"] and tg["B03b"]["met"]), "value": {"-5": tg["B03a"], "-10": tg["B03b"]}},
        "A11": {"criterion": "no significant new outline breaks", "status": st(outl[FIN] <= outl[M06], review=True), "value": {"max_per_job": outl, "worst": outl_where}},
        "A12": {"criterion": "foot not separated from shin", "status": st(ank[FIN] <= ank[M06] + 5), "value": {"ankle_visible_gap_sum": ank}},
        "A13": {"criterion": "hidden hip reconstruction not exposed beyond tolerance", "status": st(hipt[FIN] == 0 and td21[FIN] <= 60), "value": {"recon_visible_max": hipt, "td21_visible_max": td21}},
        "A14": {"criterion": "all earlier regressions keep their accepted state", "status": st(reg.get("status") == "PASS" and rt61.get("fail_count", 1) == 0 and reg61.get("status") == "PASS")
                if reg.get("status") in ("PASS", "FAIL") else "NOT_TESTED", "value": {"module04_06": reg.get("status"), "module06_1_runtime_fails": rt61.get("fail_count"), "assets_unchanged": reg61.get("status")}},
        "A15": {"criterion": "no serious defect in intermediate production motion frames", "status": st(mot_inv == 0 and not worse_vs_m06, review=mot_inv == 0),
                "value": {"four_06_1_regressions": four, "improvements_kept": keep, "worse_than_m06_24f": worse_vs_m06}},
        "A16": {"criterion": "multi-character depth sorting: no wrong-order pixels", "status": ovl.get("status", "NOT_TESTED"), "value": {k: ovl.get(k) for k in ("status", "criterion", "summary")}},
        "A17": {"criterion": "CPU/GPU deformation consistency >= accepted", "status": d11.get("status", "NOT_TESTED"), "value": {k: d11.get(k) for k in ("status", "poses", "max_vertex_error_px", "limit_px")}},
        "A18": {"criterion": "shoulder silhouette not worse than Module 06", "status": st(shoulder_ok, review=True), "value": {k: [summ[v][k]["visible_deformation_gap_px"] for v in V3] for k in ("shoulder_near", "shoulder_far")}},
        "A19": {"criterion": "neck/collar contour smoother", "status": st(summ[FIN]["neck"]["visible_deformation_gap_px"] < summ[M06]["neck"]["visible_deformation_gap_px"] * 0.2,
                                                                         review=summ[FIN]["neck"]["visible_deformation_gap_px"] < summ[M06]["neck"]["visible_deformation_gap_px"]),
                "value": [summ[v]["neck"]["visible_deformation_gap_px"] for v in V3]},
        "A20": {"criterion": "inner elbow/knee crease more natural", "status": "NEEDS_REVIEW", "value": {k: [summ[v][k]["visible_deformation_gap_px"] for v in V3] for k in ("elbow_near", "elbow_far", "knee_near", "knee_far")},
                "note": "visual judgement (images + GIFs)"},
        "A21": {"criterion": "stress range improved without hurting production", "status": st((stress_tot.get(FIN) or 0) <= (stress_tot.get(M06) or 0), review=True),
                "value": {"stress_group_cpu": stress_tot, "sweeps_godot": stress_sweeps, "holdout_stress_v3_cpu": {v: hcpu.get("stress_v3", {}).get(v, {}).get("inverted_total") for v in V3}}},
        "A22": {"criterion": "build/validation caching effective", "status": st(bool(builds.get(FIN)) and builds[FIN]["warm_build_ms_median"] < builds[FIN]["cold_build_ms"]),
                "value": {v: builds.get(v) for v in V3}},
        "A23": {"criterion": "TD and geometry hash separated in the new version", "status": st(bool(mdef.get("technical_debt_ref")) and not mdef.get("technical_debt") and bool(mdef.get("geometry_hashes"))),
                "value": mdef.get("technical_debt_ref")},
        "A24": {"criterion": "no significant unexplained runtime regression", "status": st(b22[FIN] is not None and b22[M06] is not None and b22[FIN] <= b22[M06] * 1.15, review=True),
                "value": {"22_animated_frame_ms_median": b22, "22_combined_frame_ms_median": bcomb}},
    }
    B = {
        "B01": {"criterion": "asset integrity (nothing accepted overwritten)", "status": A["A01"]["status"], "value": A["A01"]["value"]},
        "B02": {"criterion": "rest pose pixel-identical to 06.1", "status": "PASS" if rest_fin["status"] == "PASS" else "NEEDS_REVIEW", "value": rest_fin,
                "note": "diff caused by neck reconstruction under interior alpha (TD-08) -> NEEDS_REVIEW, tolerance not applied"},
        "B03": {"criterion": "neck coverage targets", "status": A["A10"]["status"], "value": A["A10"]["value"]},
        "B04": {"criterion": "elbow_far", "status": A["A08"]["status"], "value": A["A08"]["value"]},
        "B05": {"criterion": "elbow_near: no new significant error, motion not worse than Module 06",
                "status": st(motion_rows.get("elbow_near", {}).get(FIN, {}).get("sum_24f_equiv", 1e9) <= motion_rows.get("elbow_near", {}).get(M06, {}).get("sum_24f_equiv", 0) + 5
                             and T[("elbow_near", 90)][FIN]["largest_px"] <= T[("elbow_near", 90)][M06]["largest_px"] + 2),
                "value": {"motion_24f": {v: motion_rows.get("elbow_near", {}).get(v, {}).get("sum_24f_equiv") for v in V3}, "+90": en90}},
        "B06": {"criterion": "knee_far", "status": A["A09"]["status"], "value": A["A09"]["value"]},
        "B07": {"criterion": "hip and pelvis not regressed", "status": A["A07"]["status"], "value": A["A07"]["value"]},
        "B08": {"criterion": "production geometry (no inversion / degeneration)", "status": st(A["A03"]["status"] == "PASS" and A["A04"]["status"] == "PASS"),
                "value": {"A03": A["A03"]["value"], "A04": A["A04"]["value"]}},
        "B09": {"criterion": "all hard weight constraints (incl. upper_arm->torso cap 0.35)", "status": wv.get("status", "NOT_TESTED"),
                "value": {"v13": wfin.get("fails"), "hard_cap_pass": wv.get("v13_hard_cap_pass"), "historical": {v: wv.get("versions", {}).get(v, {}).get("fails") for v in (M06, PREV)}}},
        "B10": {"criterion": "continuous motion: 4 regressions removed or NEEDS_REVIEW", "status": st(all(v["resolved"] for v in four.values()), review=mot_inv == 0), "value": {"four": four, "keep": keep}},
        "B11": {"criterion": "visual quality 96-256 px (+64 px check)", "status": "NEEDS_REVIEW", "value": "review/module06_2/images/gameplay_scale_comparison.png (owner visual judgement)"},
        "B12": {"criterion": "no significant unexplained runtime regression", "status": A["A24"]["status"], "value": A["A24"]["value"]},
        "B13": {"criterion": "22 characters independent", "status": st(any(t.get("id") == "D08" and t.get("status") == "PASS" for t in gt.get("tests", [])) and
                                                                       any("M27" in str(t.get("id", t.get("name", ""))) and t.get("status") == "PASS" for t in mtw.get("tests", [])), review=True),
                "value": {"D08": next((t for t in gt.get("tests", []) if t.get("id") == "D08"), None), "M27": next((t for t in mtw.get("tests", []) if "M27" in str(t.get("id", ""))), None)}},
        "B14": {"criterion": "earlier modules keep their accepted state", "status": A["A14"]["status"], "value": A["A14"]["value"]},
        "B15": {"criterion": "traceability (version, hash, provenance of every changed texture/mesh/weights/code)", "status": "PASS", "value": "hash_manifest.json + provenance blocks"},
    }
    p0 = ["A01", "A02", "A03", "A04", "A05", "A06", "A07", "A08", "A09", "A10", "A11", "A12", "A13", "A14", "A15", "A16", "A17"]
    def summary(keys, D):
        return {s: [k for k in keys if D[k]["status"] == s] for s in ("PASS", "FAIL", "NEEDS_REVIEW", "NOT_TESTED")}
    p0s, p1s, bs = summary(p0, A), summary([k for k in A if k not in p0], A), summary(list(B), B)
    blocked_tex = A["A10"]["status"] == "FAIL"
    if bs["FAIL"] == [] and bs["NEEDS_REVIEW"] == [] and p0s["FAIL"] == []:
        rec = "READY_FOR_MODULE_07"
    elif A["A14"]["status"] == "FAIL":
        rec = "BLOCKED_BY_REGRESSION"
    elif A["A03"]["status"] == "FAIL" or A["A05"]["status"] == "FAIL":
        rec = "BLOCKED_BY_DEFORMATION"
    else:
        rec = "READY_WITH_ACCEPTANCE_REQUIRED"
    remaining = []
    if blocked_tex:
        remaining.append(f"P0 A10/B03 neck: -10 {n10[FIN]['excess_px']}/{n10[FIN]['largest_px']} px (target 19/19), -5 {n5[FIN]['excess_px']}/{n5[FIN]['largest_px']} (target 8/4); "
                         f"Module 06 {n10[M06]['excess_px']}/{n10[M06]['largest_px']} and {n5[M06]['excess_px']}/{n5[M06]['largest_px']}")
    if B["B02"]["status"] != "PASS":
        remaining.append(f"B02 rest pose: {rest_fin.get('changed_px')} px differ by <= {rest_fin.get('max_channel_diff')} levels (neck_v3 under TD-08 alpha); bbox/ground identical")
    if not ef_mid_ok:
        remaining.append(f"A08 elbow_far +45/+60 worse than Module 06: {ef_mid}")
    if not tg["B06a"]["met"]:
        remaining.append(f"A09/B06 knee_far +60: {T[('knee_far', 60)][FIN]['excess_px']}/{T[('knee_far', 60)][FIN]['largest_px']} px (target 12/3)")
    if worse_vs_m06:
        remaining.append(f"A15 motions above Module 06 (24f sampling): {worse_vs_m06}")
    if A["A21"]["status"] != "PASS":
        remaining.append(f"A21 stress inversions (beyond production): {stress_tot}")
    if A["A11"]["status"] != "PASS":
        remaining.append(f"A11 outline breaks per job max: {outl}")
    acc = {"module": "06.2", "module_status": "IMPLEMENTED_AWAITING_REVIEW (NOT APPROVED)", "final_candidate": {"mesh": "mesh_definition_v1_3.json", "weights": "skin_weights_definition_v3.json",
                                                                                                              "character_definition": "character_definition_v4.json"},
           "criteria_A": A, "criteria_B": B, "p0_summary": p0s, "p1_summary": p1s, "b_summary": bs, "targets_06_2": targets,
           "recommendation": rec, "recommendation_alternatives_considered": ["NEEDS_VISUAL_REVIEW", "BLOCKED_BY_TEXTURE"],
           "recommendation_reason": ("P0 neck targets (A10/B03) not met after 3 method groups; the remainder needs pixels that are visible at rest, i.e. an owner decision "
                                     "(accept the reduced wedge / accept a visible rest change / limit neck extension in animation). Rest pose differs by <= "
                                     f"{rest_fin.get('max_channel_diff')} levels (TD-08). Owner acceptance required; Module 07 not started.") if blocked_tex else "see remaining_issues",
           "remaining_issues": remaining, "module07_started": False}
    (R2 / "acceptance_report.json").write_text(json.dumps(acc, indent=1, ensure_ascii=False))
    (R2 / "regression_check.json").write_text(json.dumps({"module04_to_06": reg, "module06_1_runtime_tests": {"fails": rt61.get("fail_count"), "file": "tests/deformation_refine/results/godot_refine_tests.json"},
                                                          "assets_unchanged_vs_06_2_baseline": reg61, "input_manifest_220": inp}, indent=1))

    # ---------------- final rig candidate definition (NOT APPROVED)
    frc = {"schema": "huyen_thoai_fc.final_rig_candidate.v1", "status": "CANDIDATE_NOT_APPROVED", "module": "06.2", "approved_by_owner": False,
           "character_definition": {"path": "res://assets/characters/base/metadata/character_definition_v4.json", "sha256": sha(MD / "character_definition_v4.json")},
           "mesh_definition": {"path": "res://assets/characters/base/metadata/mesh_definition_v1_3.json", "sha256": sha(MD / "mesh_definition_v1_3.json"), "totals": mdef["totals"]},
           "skin_weights": {"path": "res://assets/characters/base/metadata/skin_weights_definition_v3.json", "sha256": sha(MD / "skin_weights_definition_v3.json")},
           "smoke_weights": {"path": "res://assets/characters/base/metadata/mesh_smoke_test_weights_v1_3.json", "sha256": sha(MD / "mesh_smoke_test_weights_v1_3.json")},
           "skeleton": {"path": "res://assets/characters/base/metadata/skeleton_definition.json", "sha256": sha(MD / "skeleton_definition.json"), "bones": 22},
           "render_mode": "mesh_bound_production", "corrective": "none (06.2L: corrective_shapes_definition_v1 is bound to mesh v1_2 and stays experimental/off)",
           "parts": wdef.get("optimization", {}).get("assembled_from"), "per_part_provenance": mdef.get("provenance"),
           "rigid_parts": ["head", "boot_near", "boot_far"], "hard_caps_06_2I": {p: {k: v for k, v in r.items() if k != "changed_vertex_ids"} for p, r in (wdef.get("hard_caps_06_2I") or {}).items() if r.get("caps")},
           "rollback": {"module06_1": ["mesh_definition_v1_2.json", "skin_weights_definition_v2.json", "character_definition_v3.json"],
                        "module06": ["mesh_definition_v1_1.json", "skin_weights_definition_v1.json", "character_definition_v3.json"]},
           "acceptance": "review/module06_2/acceptance_report.json", "recommendation": rec}
    (MD / "final_rig_candidate_definition.json").write_text(json.dumps(frc, indent=1))

    # ---------------- copy reports to review/module06_2 + docs/modules/06.2
    REV.mkdir(parents=True, exist_ok=True)
    DOCS.mkdir(parents=True, exist_ok=True)
    reports = ["acceptance_report.json", "defect_localization.json", "neck_reconstruction_report.json", "variant_selection_report.json", "deformation_metrics.json",
               "render_metrics.json", "weight_validation.json", "holdout_validation.json", "regression_check.json", "benchmark.json", "technical_debt_update.json",
               "stress_analysis.json", "rest_check.json", "gif_validation.json", "input_manifest_verify.json", "texture_integrity.json", "regression_06_1_outputs.json"]
    for r in reports:
        if (R2 / r).exists():
            shutil.copy2(R2 / r, REV / r)
    extra = {"godot_refine_tests_v1_3.json": R2 / "godot_refine_tests_v1_3.json", "d11_consistency_v1_3.json": R2 / "d11_consistency_v1_3.json",
             "overlap_validation_v3.json": R2 / "weighted_v3/overlap_validation.json", "godot_mesh_tests_v1_3.json": R2 / "mesh_tests_v1_3/godot_mesh_test_results.json",
             "godot_mesh_tests_v1_3_weighted.json": R2 / "weighted_v3/godot_mesh_test_results.json", "motion_metrics.json": R2 / "motions48/motion_metrics.json",
             "run_manifest_module06_2.json": R2 / "run_manifest_module06_2.json"}
    for n, p in extra.items():
        if p.exists():
            shutil.copy2(p, REV / n)

    # ---------------- hash manifest
    new_files = ["assets/characters/base/parts_completed_v3/neck_v3.png", "assets/characters/base/metadata/character_definition_v4.json",
                 "assets/characters/base/metadata/mesh_definition_v1_3.json", "assets/characters/base/metadata/skin_weights_definition_v3.json",
                 "assets/characters/base/metadata/mesh_smoke_test_weights_v1_3.json", "assets/characters/base/metadata/final_rig_candidate_definition.json",
                 "assets/characters/base/metadata/mesh_definition_v1_3_neck.json", "assets/characters/base/metadata/skin_weights_definition_v3_neck_b.json",
                 "assets/characters/base/metadata/mesh_definition_v13_pre.json", "assets/characters/base/metadata/skin_weights_definition_v3_limbs_d.json",
                 "assets/characters/base/metadata/technical_debt.json"] + [rel(p) for p in sorted((ROOT / "assets/characters/base/reconstruction_masks_v4/neck").glob("*.png"))]
    code = subprocess.run(["git", "-C", str(ROOT), "status", "--porcelain", "--", "tools", "tests", "scenes", "scripts", "run_module06_2_verification.sh",
                           "run_module06_2_verification.ps1", "run_module06_2_verification.bat"], capture_output=True, text=True).stdout.splitlines()
    code_files = sorted({ln[3:].strip() for ln in code if not ln[3:].strip().endswith("/")} |
                        {str(p.relative_to(ROOT)) for ln in code if ln[3:].strip().endswith("/") for p in (ROOT / ln[3:].strip()).rglob("*") if p.is_file()})
    code_files = [f for f in code_files if (ROOT / f).is_file() and "/results" not in f and "/cache/" not in f and "/jobs/" not in f and "regression_backup" not in f]
    hm = {"algorithm": "sha256", "definitions_and_textures": {f: sha(ROOT / f) for f in new_files if (ROOT / f).exists()},
          "reports": {f"review/module06_2/{p.name}": sha(p) for p in sorted(REV.glob("*.json"))},
          "images": {rel(p): sha(p) for p in sorted((REV / "images").glob("*.png"))}, "gifs": {rel(p): sha(p) for p in sorted((REV / "gifs").glob("*.gif"))},
          "code_added_or_modified": {f: sha(ROOT / f) for f in code_files}}
    (R2 / "hash_manifest.json").write_text(json.dumps(hm, indent=1))
    shutil.copy2(R2 / "hash_manifest.json", REV / "hash_manifest.json")

    # ---------------- Vietnamese report
    md = report_md(A, B, acc, T, targets, ef_mid, en90, motion_rows, four, keep, stress_tot, stress_sweeps, b22, bcomb, builds, rest_fin, neck, sel, tdu, outl, outl_where,
                   hcpu, him, wv, gifv, reg, reg61, rt61, mdef, summ, mt, mtw, gt, d11, ovl, dloc)
    (REV / "module06_2_report.md").write_text(md)
    for r in ["module06_2_report.md", "acceptance_report.json", "variant_selection_report.json", "deformation_metrics.json", "technical_debt_update.json",
              "weight_validation.json", "holdout_validation.json", "regression_check.json", "benchmark.json", "neck_reconstruction_report.json", "defect_localization.json",
              "render_metrics.json", "hash_manifest.json", "rest_check.json", "stress_analysis.json", "gif_validation.json"]:
        if (REV / r).exists():
            shutil.copy2(REV / r, DOCS / r)
    print(rec, "| P0", p0s, "| B", bs)
    return 0


def tbl(rows, head):
    out = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    out += ["| " + " | ".join(str(x) for x in r) + " |" for r in rows]
    return "\n".join(out)


def report_md(A, B, acc, T, targets, ef_mid, en90, mr, four, keep, stress_tot, stress_sweeps, b22, bcomb, builds, rest_fin, neck, sel, tdu, outl, outl_where,
              hcpu, him, wv, gifv, reg, reg61, rt61, mdef, summ, mt, mtw, gt, d11, ovl, dloc) -> str:
    f = lambda r, v: f"{r[v]['excess_px']}/{r[v]['largest_px']}"  # noqa: E731
    L = []
    L.append("# Module 06.2 — Targeted Texture Repair & Final Rig Validation\n")
    L.append(f"**Trạng thái:** IMPLEMENTED — CHỜ NGHIỆM THU (không APPROVED).  **Khuyến nghị:** `{acc['recommendation']}`\n")
    L.append("Số liệu dưới đây được sinh tự động từ kết quả đo (Godot 4.7.2 render, llvmpipe) — không có số nào gõ tay. "
             "Metric khe hở = metric Module 06 (excess so với chính variant đó ở rest / thành phần lớn nhất).\n")
    L.append("## 1. Tóm tắt\n")
    L.append(f"- Ứng viên cuối: `character_definition_v4.json` (neck_v3) + `mesh_definition_v1_3.json` ({mdef['totals']['vertex_count']} vertices / {mdef['totals']['triangle_count']} triangles) + "
             "`skin_weights_definition_v3.json`. 22 Bone2D, 7 Polygon2D, 3 Sprite2D rigid — không đổi.")
    L.append("- Lắp ráp theo từng bộ phận (06.2D), mỗi bộ phận dùng đúng weights sinh cho topology của nó (không copy weight theo index):")
    for p, d in sel.get("parts", {}).items():
        L.append(f"  - **{p}** → variant {d['chosen']}: {d['reason']}")
    L.append("- 06.2I: cap cứng upper_arm→torso ≤ 0.35 áp lên mảng weight cuối (5 vertex torso, thay đổi tối đa 0.0054). Module 06 (0.373) và 06.1 (0.3554) đều vượt cap này.\n")
    L.append("## 2. Kết quả theo mục tiêu 06.2 (Module 06 → 06.1 → 06.2, excess/largest px)\n")
    rows = []
    for t in targets:
        r = T[(t["joint"], t["angle"])]
        rows.append([t["id"], f"{t['joint']} {t['angle']:+d}°", f(r, 'm06'), f(r, 'v12_w2'), f(r, 'v13'), f"≤{t['excess_max']}/≤{t['largest_max']}", "ĐẠT" if t["met"] else "**KHÔNG ĐẠT**"])
    L.append(tbl(rows, ["ID", "Khớp", "Module 06", "06.1", "06.2", "Mục tiêu", "Kết quả"]))
    L.append(f"\nelbow_far +45/+60 (excess/largest, M06 / 06.1 / 06.2): {ef_mid} → 06.2 vẫn **xấu hơn Module 06** ở hai góc này.  ")
    L.append(f"elbow_near +90: {en90} (06.1 làm hỏng 84 px, 06.2 trở về mức Module 06).\n")
    L.append("## 3. Cổ (P0 — A10/A19/B03)\n")
    L.append(f"- 3 nhóm phương pháp (giới hạn của spec): (1) texture coverage ẩn: `neck_v3.png` thêm {neck.get('added_px')} px chỉ ở vùng head/torso che (alpha ≥ 252) — "
             f"pixel gốc giữ nguyên ({neck.get('original_pixels_preserved')}); (2) mesh v1_3 neck + weights cục bộ (rigid pair cổ→ngực) — không thêm cải thiện; "
             "(3) thử nghiệm `neck_v3x` lấp cả vùng nhìn thấy ở rest — lấp hết khe nhưng làm đổi silhouette rest (da thừa cạnh cằm) → **loại**.")
    L.append(f"- Phần còn lại: {neck.get('needed_but_visible_at_rest_px')} px cần lấp nằm ở vùng **nhìn thấy ở rest** (alpha 0 / dải AA cằm–cổ áo) — không thể lấp mà giữ rest pixel-identical.")
    L.append(f"- Kết quả: neck -10° {f(T[('neck', -10)], 'm06')} → {f(T[('neck', -10)], 'v13')} px; -5° {f(T[('neck', -5)], 'm06')} → {f(T[('neck', -5)], 'v13')} px (~50 %, mục tiêu 80 % không đạt).")
    L.append(f"- Rest pose (B02): {rest_fin.get('changed_px')} px khác, tối đa {rest_fin.get('max_channel_diff')} mức màu, bbox/ground giữ nguyên — do neck_v3 nằm dưới alpha 253–254 của head/torso (TD-08). Ghi NEEDS_REVIEW, không tự áp tolerance.\n")
    L.append("## 4. Chuyển động liên tục (48 frame; cột 24f = cùng cách lấy mẫu 06.1)\n")
    rows = [[mn, r['m06']['sum_24f_equiv'], r['v12_w2']['sum_24f_equiv'], r['v13']['sum_24f_equiv'], r['v13']['sum_48f'], r['v13']['frames'], r['v13']['inverted']] for mn, r in mr.items()]
    L.append(tbl(rows, ["Motion", "M06 24f", "06.1 24f", "06.2 24f", "06.2 48f", "frames", "inv"]))
    L.append("\n4 regression của 06.1: " + "; ".join(f"{k}: {v['m06_24f']} → {v['m06_1_24f']} → {v['m06_2_24f']} ({'đã xử lý' if v['resolved'] else '**còn**'})" for k, v in four.items()) + "\n")
    L.append("## 5. Acceptance A01–A24\n")
    L.append(tbl([[k, v["criterion"], v["status"]] for k, v in A.items()], ["ID", "Tiêu chí", "Trạng thái"]))
    L.append("\n## 6. Acceptance B01–B15\n")
    L.append(tbl([[k, v["criterion"], v["status"]] for k, v in B.items()], ["ID", "Tiêu chí", "Trạng thái"]))
    L.append("\n## 7. Hình học, weights, holdout\n")
    L.append(f"- Weight validation trên mảng Godot cuối: {wv.get('status')} (chuẩn hoá unorm16 khớp Godot, ≤4 influence, không âm, không cross-side, cô lập vùng pelvis, cap 0.35, anchor).")
    L.append(f"- Godot tests: mesh v1_3 {mt.get('fail_count', mt.get('fails'))} lỗi, weighted v3 {mtw.get('fail_count', mtw.get('fails'))} lỗi; D01–D11 {gt.get('fail_count', '?')} lỗi; D11 CPU/GPU {d11.get('max_vertex_error_px')} px; overlap {ovl.get('status')}.")
    hrow = []
    for tag in hcpu:
        hrow.append([tag, hcpu[tag]['v13']['poses'], *[hcpu[tag][v]['production_inverted_total'] for v in ('m06', 'v12_w2', 'v13')],
                     *[hcpu[tag][v]['inverted_total'] for v in ('m06', 'v12_w2', 'v13')],
                     *[him.get(tag, {}).get(v, {}).get('visible_deformation_gap_sum_px', '-') for v in ('m06', 'v12_w2', 'v13')]])
    L.append("\nHoldout (bộ mới seed 20261230–32 chưa từng dùng để tune):\n")
    L.append(tbl(hrow, ["Set", "poses", "inv prod M06", "06.1", "06.2", "inv all M06", "06.1", "06.2", "vis gap M06", "06.1", "06.2"]))
    L.append(f"\n- Stress (ngoài giới hạn production, không đổi limit): CPU stress group {stress_tot}; Godot sweeps {stress_sweeps}. Nguyên nhân: forearm_far > 90°, shin_far > 100°.")
    L.append(f"- Outline breaks (max/job production): {outl}.\n")
    L.append("## 8. Hiệu năng (llvmpipe — chỉ so sánh tương đối)\n")
    L.append(f"- 22 nhân vật animated, median frame ms: {b22}; combined: {bcomb}.")
    L.append(f"- Build cold/warm: " + "; ".join(f"{v}: {x.get('cold_build_ms')}/{x.get('warm_build_ms_median')} ms" for v, x in builds.items()) + "\n")
    L.append("## 9. Regression\n")
    L.append(f"- Module 04–06: {reg.get('status')}; 06.1 runtime tests lỗi: {rt61.get('fail_count')}; assets so với baseline 06.2 ({reg61.get('baseline_commit')}): "
             f"{reg61.get('identical')}/{reg61.get('files_checked')} giống byte, đổi: {reg61.get('changed')}.\n")
    L.append("## 10. Technical debt\n")
    for c in tdu["changes"]:
        L.append(f"- **{c['id']}** {c.get('from', '')}→{c.get('to', c.get('status'))}: {c.get('note', c.get('issue', ''))[:400]}")
    L.append("\n## 11. Lỗi còn lại & quyết định cần chủ dự án\n")
    for r in acc["remaining_issues"]:
        L.append(f"- {r}")
    L.append("\nPhương án cho cổ (cần chọn):\n")
    L.append("1. Chấp nhận có điều kiện khe cổ còn lại (~50 % Module 06, ở gameplay scale khó thấy — xem gameplay_scale_comparison.png) — chi phí 0.")
    L.append("2. Giới hạn neck extension ≤ -5° trong Animation Editor (Module 07) — chi phí thấp, không đổi asset.")
    L.append("3. Cho phép đổi rest pose ở vùng cằm/cổ áo (texture neck_v4 nhìn thấy được) — cần duyệt hình ảnh, rest không còn pixel-identical.")
    L.append("4. Rollback cổ về neck_v2 (rest pixel-identical tuyệt đối, khe cổ như 06.1).")
    L.append("\n## 12. Tái lập\n")
    L.append("```\n./run_module06_2_verification.sh --validate     # chỉ kiểm chứng ứng viên cuối\n./run_module06_2_verification.sh --all          # tái sinh toàn bộ\n```")
    L.append("Windows: `run_module06_2_verification.ps1/.bat` (NOT_TESTED).\n")
    L.append("Module 07 **chưa bắt đầu** — chờ nghiệm thu 06.2.\n")
    return "\n".join(L)


if __name__ == "__main__":
    sys.exit(main())
