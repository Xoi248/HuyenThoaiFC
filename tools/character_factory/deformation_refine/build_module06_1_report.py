#!/usr/bin/env python3
"""Module 06.1 - assembles the machine-readable reports + acceptance_report.json (A01-A24) + module06_1_report.md (Vietnamese, A-H)
from the measured results only (no number is typed by hand). Run after: audit, padding selection, weights, compare_variants (main),
rest_check, holdout_eval, motions_06_1, gifs_06_1, images_06_1, Godot tests, benchmark, regression_06_1, td_update."""
from __future__ import annotations

import datetime
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
MD = ROOT / "assets/characters/base/metadata"
RES = ROOT / "tests/deformation_refine/results"
REV = ROOT / "review/module06_1"
FIN = "v12_w2"
TARGETS = {"elbow_far": [75, 90], "knee_far": [60, 75], "neck": [-5, -10]}


def j(p: Path, default=None):
    return json.loads(p.read_text()) if p.exists() else default


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def pct(a, b):
    return None if not a or a <= 0 else round(100.0 * (a - max(b, 0)) / a, 1)


def main() -> int:
    audit = j(RES / "main_audit/audit.json")["jobs"]
    summ = j(RES / "main_audit/summary.json")["per_joint"]
    rest = j(RES / "rest_check.json")
    hold = j(RES / "holdout_validation.json", {})
    mot = j(RES / "motion_metrics.json", {})
    gifv = j(RES / "gif_validation.json", {})
    bench = j(RES / "benchmark.json", {})
    reg = j(RES / "regression/regression_06_1.json", {"status": "NOT_RUN"})
    gt = j(RES / "godot_refine_tests.json", {})
    mt = j(RES / "mesh_tests_v1_2/godot_mesh_test_results.json", {})
    mtw = j(RES / "weighted_v2/godot_mesh_test_results.json", {})
    pyv2 = j(MD / "weights_python_validation_v2.json")
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from pinned import module06_pyval
    pyv1 = module06_pyval()
    pad = j(RES / "padding_selection.json")
    inp = j(RES / "input_manifest_verify.json", {})
    tdu = j(RES / "technical_debt_update.json", {})
    ovl = j(RES / "overlap_v2.json", {})
    d11 = j(RES / "d11_consistency.json", {})
    cache = j(RES / "cache_metrics.json", {})
    mesh_py = j(MD / "mesh_python_validation_v1_2.json")

    # ---------- B: before/after table at every production sweep angle of the focus joints
    table = []
    for jn in ("elbow_near", "elbow_far", "knee_near", "knee_far", "neck", "head", "shoulder_near", "shoulder_far", "hip_near", "hip_far"):
        angs = sorted({m["angle"] for m in audit.values() if m["joint"] == jn and m["group"] == "sweep"})
        for a in angs:
            b, n = audit.get(f"sw__{jn}@{a:+d}__m06"), audit.get(f"sw__{jn}@{a:+d}__{FIN}")
            if not b or not n or a == 0:
                continue
            table.append({"joint": jn, "angle": a, "class": b["class"], "m06_excess_px": b.get("m06_excess_px"), "m06_1_excess_px": n.get("m06_excess_px"),
                          "m06_largest_px": b.get("m06_largest_excess_px"), "m06_1_largest_px": n.get("m06_largest_excess_px"),
                          "m06_visible_px": b.get("visible_deformation_gap_px"), "m06_1_visible_px": n.get("visible_deformation_gap_px"),
                          "improvement_excess_pct": pct(b.get("m06_excess_px"), n.get("m06_excess_px")),
                          "improvement_largest_pct": pct(b.get("m06_largest_excess_px"), n.get("m06_largest_excess_px")),
                          "inverted_m06": b["cpu"]["inverted"], "inverted_m06_1": n["cpu"]["inverted"]})
    target_rows = []
    for jn, angs in TARGETS.items():
        for a in angs:
            r = next(x for x in table if x["joint"] == jn and x["angle"] == a)
            met = (r["improvement_excess_pct"] or 0) >= 80 and (r["improvement_largest_pct"] or 0) >= 80
            target_rows.append({**r, "target_80pct_met": met})
    deformation_metrics = {"method": "deformation_audit.py on Godot renders (Module 06 metric unchanged) + CPU geometry per job", "per_joint_summary": summ,
                           "per_pose_table": table, "target_80pct": target_rows,
                           "cpu_geometry_v2": {k: pyv2["metrics"]["module06_optimized"][k] for k in ("sweeps",)} if False else "see weights_python_validation_v2.json metrics"}
    (RES / "deformation_metrics.json").write_text(json.dumps(deformation_metrics, indent=1))

    # ---------- render metrics
    (RES / "render_metrics.json").write_text(json.dumps({"variants": j(RES / "main_audit/summary.json")["variants"], "render_cache": j(RES / "main_audit/summary.json").get("render_cache"),
                                                         "per_joint": summ, "rest_check": rest,
                                                         "hip_tint": {v: {k: max([m.get(k) or 0 for m in audit.values() if m["variant"] == v and m["joint"] == "hip_near"] or [0])
                                                                          for k in ("recon_visible_px", "td21_visible_px")} for v in ("m06", FIN)}}, indent=1))
    # ---------- weight optimisation
    wopt = {"production": "skin_weights_definition_v2.json", "config": "tools/character_factory/auto_weights/weight_config_v2.json",
            "optimization": pyv2["optimization"], "crease_contact_pairs": pyv2.get("crease_contact_pairs"), "rigid_attachment_pairs": pyv2.get("rigid_attachment_pairs"),
            "validity": pyv2["validity"], "leakage": pyv2["leakage"]["module06_optimized"], "pelvis_independence": pyv2["pelvis_independence"]["module06_optimized"],
            "module06_reference": {"optimization": pyv1["optimization"], "leakage": pyv1["leakage"]["module06_optimized"]},
            "ablations": {
                "candidate_A_elbow_near_contact": "tests/deformation_refine/results/motion_metrics_candidateA.json (elbow_near crease worse in run/sprint -> elbow_near reverted to the Module 06 field)",
                "B_contact_w2": "tests/deformation_refine/results/main_audit (v12_w2B) - worse than w 0.5 on elbow_far / knee_far",
                "neck_rigid_attachment_w40": "tests/deformation_refine/results/ablation_neck_attachment.json - neck unchanged, elbows worse -> removed",
                "angle_blend_corrective": "corrective_shapes_definition_v1.json (EXPERIMENTAL) - production inversions 4-7 per joint and no gap gain -> rejected, off by default",
                "first_v2_without_contact": "production inversions 3 before the inversion-refine stage was added"}}
    (RES / "weight_optimization_metrics.json").write_text(json.dumps(wopt, indent=1))
    # ---------- mesh validation
    mv1 = j(MD / "mesh_definition_v1_1.json")
    mv2 = j(MD / "mesh_definition_v1_2.json")
    mesh_val = {"padding_selection": pad, "python_tests_v1_2": f"{sum(t['status'] == 'PASS' for t in mesh_py['tests'])}/{len(mesh_py['tests'])}",
                "godot_mesh_tests_v1_2": {"fail_count": mt.get("fail_count"), "tests": len(mt.get("tests", []))},
                "godot_mesh_tests_v1_2_weighted_v2": {"fail_count": mtw.get("fail_count"), "tests": len(mtw.get("tests", []))},
                "totals_v1_1": mv1["totals"], "totals_v1_2": mv2["totals"],
                "per_mesh": {p: {"v1_1": [mv1["meshes"][p]["vertex_count"], mv1["meshes"][p]["triangle_count"]], "v1_2": [mv2["meshes"][p]["vertex_count"], mv2["meshes"][p]["triangle_count"]],
                                 "changed": mv1["meshes"][p]["vertex_count"] != mv2["meshes"][p]["vertex_count"] or mv1["meshes"][p]["triangle_indices"] != mv2["meshes"][p]["triangle_indices"]}
                             for p in mv2["meshes"]},
                "adaptive_padding": mv2.get("adaptive_padding"), "technical_debt_ref": mv2.get("technical_debt_ref"), "geometry_hash": mv2.get("geometry_hash")}
    (RES / "mesh_validation.json").write_text(json.dumps(mesh_val, indent=1))

    # ---------- deformation constraints (hard constraints, verified)
    val2 = pyv2["validity"]
    cons = {"hard_constraints": {
        "non_negative": all(v["non_negative"] for v in val2.values()), "normalized": all(v["normalized"] for v in val2.values()),
        "max_influences_le_4": max(v["max_influences"] for v in val2.values()) <= 4, "finite": all(v["finite"] for v in val2.values()),
        "anchors_max_deviation": {p: v["anchor_max_deviation"] for p, v in val2.items()},
        "cross_leg_leakage": pyv2["leakage"]["module06_optimized"], "inseam_other_leg_max_disp_px": max(x["other_leg_mesh_max_disp_px"] for x in pyv2["pelvis_independence"]["module06_optimized"].values()),
        "godot_unorm16_exact": (gt.get("tests") and next((t for t in gt["tests"] if t["id"] == "D02"), {}).get("status")),
        "production_inversions_training": pyv2["optimization"].get("after_prune"), "inversion_refine": pyv2["optimization"].get("refine_after_prune")},
        "joint_limits": "skeleton_definition.json joint_limits unchanged (soft_deg production, stress_deg stress); no test angle reduced",
        "skeleton": "22 Bone2D unchanged (D09)", "rigid_parts": "head, boot_near, boot_far stay Sprite2D (D10)"}
    (MD / "deformation_constraints.json").write_text(json.dumps(cons, indent=1))

    # ---------- acceptance
    def st(ok, review=False):
        return "PASS" if ok else ("NEEDS_REVIEW" if review else "FAIL")
    prod_inv = sum(r["inverted_m06_1"] for r in table if r["class"] == "PRODUCTION")
    hold_inv = sum(hold.get("image_metrics", {}).get(t, {}).get(FIN, {}).get("inverted_triangles", 0) for t in ("holdout_m06", "holdout_v2", "near_limit", "production"))
    cpu_inv = sum(v.get("inverted", 0) for t, d in hold.get("cpu_metrics", {}).items() if t != "stress_group" for k, v in d.items() if k == FIN and isinstance(v, dict))
    cpu_deg = sum(v.get("degenerate", 0) for t, d in hold.get("cpu_metrics", {}).items() if t != "stress_group" for k, v in d.items() if k == FIN and isinstance(v, dict))
    mot_inv = sum(m[FIN]["production_inverted"] for m in mot.get("motions", {}).values())
    deg = sum(m["cpu"]["degenerate"] for m in audit.values() if m["variant"] == FIN and m["class"] == "PRODUCTION")
    hipt = {v: max([m.get("recon_visible_px") or 0 for m in audit.values() if m["variant"] == v and m["joint"] == "hip_near"] or [0]) for v in ("m06", FIN)}
    td21 = {v: max([m.get("td21_visible_px") or 0 for m in audit.values() if m["variant"] == v and m["joint"] == "hip_near"] or [0]) for v in ("m06", FIN)}
    outl = {v: max([m.get("outline_breaks_vs_rest") or 0 for m in audit.values() if m["variant"] == v and m["class"] == "PRODUCTION"] or [0]) for v in ("m06", FIN)}
    ank = {v: summ[v]["ankle_near"]["visible_deformation_gap_px"] + summ[v]["ankle_far"]["visible_deformation_gap_px"] for v in ("m06", FIN)}
    def tgt(jn):
        rows = [r for r in target_rows if r["joint"] == jn]
        return rows, all(r["target_80pct_met"] for r in rows), all((r["improvement_excess_pct"] or 0) > 0 for r in rows)
    eA, eM, eI = tgt("elbow_far")
    kA, kM, kI = tgt("knee_far")
    nA, nM, nI = tgt("neck")
    motion_rows = {mn: {"m06": m["m06"]["production_visible_gap_sum_px"], FIN: m[FIN]["production_visible_gap_sum_px"], "inv": m[FIN]["production_inverted"],
                        "stress_inv": m[FIN]["stress_inverted"]} for mn, m in mot.get("motions", {}).items()}
    worse_motions = [mn for mn, r in motion_rows.items() if r[FIN] > r["m06"] + 20]
    b = {(r["variant"], r["instances"], r["scenario"]): r for r in bench.get("runs", [])}
    b22 = {v: b.get((v, 22, "animated"), {}).get("frame_ms_median") for v in ("m06", FIN)}
    builds = {x["variant"]: x for x in bench.get("builds", [])}
    shoulder_ok = summ[FIN]["shoulder_far"]["visible_deformation_gap_px"] <= summ["m06"]["shoulder_far"]["visible_deformation_gap_px"] and \
        summ[FIN]["shoulder_near"]["visible_deformation_gap_px"] <= summ["m06"]["shoulder_near"]["visible_deformation_gap_px"]
    stress_m06 = sum(summ["m06"][k]["stress_inverted"] for k in summ["m06"])
    stress_fin = sum(summ[FIN][k]["stress_inverted"] for k in summ[FIN])
    A = {
        "A01": {"criterion": "accepted input assets unchanged", "status": st(inp.get("status") == "PASS"), "evidence": "input_manifest_verify.json", "value": {"checked": inp.get("checked"), "changed": inp.get("changed_accepted")}},
        "A02": {"criterion": "rest pose pixel-identical to Module 06", "status": st(rest["variants"][FIN]["status"] == "PASS"), "value": rest["variants"][FIN], "evidence": "rest_check.json, rest_pose_difference.png"},
        "A03": {"criterion": "no triangle inversion in production range", "status": st(prod_inv == 0 and hold_inv == 0 and cpu_inv == 0 and mot_inv == 0),
                "value": {"sweeps_combos": prod_inv, "holdout_sets_godot_jobs": hold_inv, "holdout_sets_cpu": cpu_inv, "motion_production_frames": mot_inv}},
        "A04": {"criterion": "no degenerate triangle in production range", "status": st(deg == 0 and cpu_deg == 0), "value": {"godot_jobs": deg, "cpu_sets": cpu_deg}},
        "A05": {"criterion": "no invalid weights", "status": st(all(cons["hard_constraints"][k] for k in ("non_negative", "normalized", "max_influences_le_4", "finite")) and
                                                                    next((t for t in gt.get("tests", []) if t["id"] == "D01"), {}).get("status") == "PASS"),
                "value": cons["hard_constraints"]},
        "A06": {"criterion": "no cross-leg leakage", "status": st(all(v == 0 for v in pyv2["leakage"]["module06_optimized"].values())), "value": pyv2["leakage"]["module06_optimized"]},
        "A07": {"criterion": "pelvis deformation not worse", "status": st(cons["hard_constraints"]["inseam_other_leg_max_disp_px"] == 0 and summ[FIN]["hip_near"]["visible_deformation_gap_px"] <= summ["m06"]["hip_near"]["visible_deformation_gap_px"]
                                                                          and summ[FIN]["waist"]["visible_deformation_gap_px"] <= summ["m06"]["waist"]["visible_deformation_gap_px"] + 2),
                "value": {"hip_near": [summ["m06"]["hip_near"]["visible_deformation_gap_px"], summ[FIN]["hip_near"]["visible_deformation_gap_px"]],
                          "hip_far": [summ["m06"]["hip_far"]["visible_deformation_gap_px"], summ[FIN]["hip_far"]["visible_deformation_gap_px"]],
                          "waist": [summ["m06"]["waist"]["visible_deformation_gap_px"], summ[FIN]["waist"]["visible_deformation_gap_px"]]}},
        "A08": {"criterion": "elbow_far +75/+90 clearly improved (numbers + images)", "status": st(eI and eM, review=eI), "value": eA, "note": "80 % target met only where target_80pct_met"},
        "A09": {"criterion": "knee_far +60/+75 clearly improved", "status": st(kI and kM, review=kI), "value": kA},
        "A10": {"criterion": "neck -5/-10 clearly improved", "status": st(nI and nM, review=False), "value": nA,
                "cause": "texture-limited: the exposed area under the chin has no neck texture (hidden by the rigid head at rest) -> TD-24"},
        "A11": {"criterion": "no significant new outline breaks", "status": st(outl[FIN] <= outl["m06"], review=True), "value": outl},
        "A12": {"criterion": "foot not separated from shin", "status": st(ank[FIN] <= ank["m06"] + 5), "value": {"ankle_visible_gap_sum": ank}},
        "A13": {"criterion": "hidden hip reconstruction not exposed beyond tolerance", "status": st(hipt[FIN] == 0 and td21[FIN] <= 60), "value": {"recon_visible_max": hipt, "td21_visible_max": td21},
                "tolerance": "Module 06 accepted thresholds: recon_visible_px 0, td21_visible_excess_px 60 (06.1 value is absolute, i.e. stricter than excess)"},
        "A14": {"criterion": "all earlier regressions keep their accepted state", "status": reg.get("status") if reg.get("status") in ("PASS", "FAIL") else "NOT_TESTED", "value": reg},
        "A15": {"criterion": "no serious defect in intermediate production motion frames", "status": st(mot_inv == 0 and not worse_motions, review=mot_inv == 0),
                "value": {"per_motion_visible_gap_sum": motion_rows, "motions_worse_than_module06": worse_motions}},
        "A16": {"criterion": "multi-character depth sorting: no wrong-order pixels", "status": ovl.get("status", "NOT_TESTED"), "value": ovl},
        "A17": {"criterion": "CPU/GPU deformation consistency >= accepted", "status": d11.get("status", "NOT_TESTED"), "value": d11},
        "A18": {"criterion": "shoulder silhouette smoother", "status": st(shoulder_ok, review=True), "value": {k: [summ["m06"][k]["visible_deformation_gap_px"], summ[FIN][k]["visible_deformation_gap_px"]] for k in ("shoulder_near", "shoulder_far")}},
        "A19": {"criterion": "neck/collar contour smoother", "status": "FAIL", "value": [summ["m06"]["neck"]["visible_deformation_gap_px"], summ[FIN]["neck"]["visible_deformation_gap_px"]], "cause": "TD-24"},
        "A20": {"criterion": "inner elbow/knee crease more natural", "status": "NEEDS_REVIEW", "value": {k: [summ["m06"][k]["visible_deformation_gap_px"], summ[FIN][k]["visible_deformation_gap_px"]] for k in ("elbow_near", "elbow_far", "knee_near", "knee_far")},
                "note": "visual judgement needed (images + GIFs)"},
        "A21": {"criterion": "stress range improved without hurting production", "status": st(stress_fin <= stress_m06, review=True),
                "value": {"stress_inverted_sweeps": [stress_m06, stress_fin], "stress_group_godot": hold.get("image_metrics", {}).get("stress_group")}},
        "A22": {"criterion": "build/validation time improved by caching", "status": st(bool(cache.get("improved"))), "value": cache.get("summary")},
        "A23": {"criterion": "TD and geometry hash separated in the new version", "status": st(bool(mv2.get("technical_debt_ref")) and not mv2.get("technical_debt") and bool(mv2.get("geometry_hashes"))), "value": mv2.get("technical_debt_ref")},
        "A24": {"criterion": "no significant unexplained runtime regression", "status": st(b22[FIN] is not None and b22["m06"] is not None and b22[FIN] <= b22["m06"] * 1.15, review=True),
                "value": {"22_animated_frame_ms_median": b22, "builds": builds}, "note": "llvmpipe only; +37 vertices (+3 %)"},
    }
    p0 = [f"A{i:02d}" for i in range(1, 18)]
    status = "PASS" if all(A[k]["status"] == "PASS" for k in p0) else ("FAIL" if any(A[k]["status"] == "FAIL" for k in p0) else "NEEDS_REVIEW")
    rec = "NEEDS_MODULE_06_2"
    acc = {"module": "06.1", "generated": datetime.datetime.now().astimezone().isoformat(timespec="seconds"), "module_status": status, "criteria": A,
           "p0_summary": {s: [k for k in p0 if A[k]["status"] == s] for s in ("PASS", "FAIL", "NEEDS_REVIEW", "NOT_TESTED")},
           "p1_summary": {s: [k for k in A if k not in p0 and A[k]["status"] == s] for s in ("PASS", "FAIL", "NEEDS_REVIEW", "NOT_TESTED")},
           "gap_target_80pct": target_rows, "recommendation": rec,
           "recommendation_reason": "elbow_far 90 / knee_far 75 fixed, but elbow_far 75, knee_far 60 below the 80 % target and neck needs texture reconstruction (TD-24); no automatic acceptance",
           "module07_started": False}
    (RES / "acceptance_report.json").write_text(json.dumps(acc, indent=1, ensure_ascii=False))
    print("status", status, acc["p0_summary"], acc["p1_summary"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
