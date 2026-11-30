#!/usr/bin/env python3
"""Module 06.1I - Technical Debt update with history (idempotent: always starts from the Module 06 snapshot
tests/deformation_refine/results/technical_debt_module06_snapshot.json).
Rules: statuses OPEN / PARTIALLY_RESOLVED / MITIGATED_AT_REST / RESOLVED / ACCEPTED_KEEP / ACCEPTED_WITH_TOLERANCE; every change
keeps a history entry {module, from, to, reason, evidence}; nothing is closed automatically by a metric; TD-08 untouched;
TD-10 / TD-17 never closed on llvmpipe numbers; TD-06 = proposal / experimental only.
Writes assets/characters/base/metadata/technical_debt.json + tests/deformation_refine/results/technical_debt_update.json"""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
MD = ROOT / "assets/characters/base/metadata"
RES = ROOT / "tests/deformation_refine/results"
SNAP = ROOT / "tests/deformation_refine/baseline_module06/technical_debt_module06_snapshot.json"
ALLOWED = {"OPEN", "PARTIALLY_RESOLVED", "MITIGATED_AT_REST", "RESOLVED", "ACCEPTED_KEEP", "ACCEPTED_WITH_TOLERANCE"}


def j(p):
    p = RES / p
    return json.loads(p.read_text()) if p.exists() else {}


def main() -> int:
    td = json.loads(SNAP.read_text())
    before = copy.deepcopy(td)
    by = {t["id"]: t for t in td}
    summ = j("main_audit/summary.json").get("per_joint", {})
    bench = j("benchmark.json")
    acc = j("acceptance_report.json")
    dm = j("deformation_metrics.json")

    def note(tid, text, status=None, reason="", evidence=""):
        t = by[tid]
        t.setdefault("history", [{"module": "<=06", "status": t["status"], "note": "status before Module 06.1 (history starts here)"}])
        if status and status != t["status"]:
            assert status in ALLOWED
            t["history"].append({"module": "06.1", "from": t["status"], "to": status, "reason": reason, "evidence": evidence})
            t["status"] = status
        t["module06_1_notes"] = text

    def g(v, jn, k):
        return summ.get(v, {}).get(jn, {}).get(k)

    note("TD-22", f"mesh v1_2 (inner crease padding 3 px chosen by Godot renders among 1/2/3 px; 1 px cut alpha pixels -> rejected) + skin weights v2 "
                  f"(crease contact term). Production sum of positive excess (Module 06 metric): elbow_far {g('m06','elbow_far','m06_excess_px')} -> {g('v12_w2','elbow_far','m06_excess_px')} px, "
                  f"knee_far {g('m06','knee_far','m06_excess_px')} -> {g('v12_w2','knee_far','m06_excess_px')} px. Pockets at elbow_far 90 deg and knee_far 75 deg closed (>= 90 %); "
                  "target poses: " + "; ".join(f"{r['joint']} {r['angle']:+d}: excess {r['improvement_excess_pct']} % / largest {r['improvement_largest_pct']} %" for r in dm.get("target_80pct", []) if r["joint"] != "neck") + ". No transparent-triangle inversion used.",
         "PARTIALLY_RESOLVED", "pockets at the worst production angles closed with mesh v1_2 + weights v2, intermediate angles still open",
         "review/module06_1/images/elbow_far_comparison.png, knee_far_comparison.png; tests/deformation_refine/results/deformation_metrics.json")
    note("TD-23", "new versioned definitions (mesh_definition_v1_2.json, skin_weights_definition_v2.json, corrective_shapes_definition_v1.json) store only "
                  "technical_debt_ref + geometry_hashes (TD changes never change them). Accepted v1/v1_1 definitions must stay byte-identical, so the old generators "
                  "still embed the TD; regression keeps pinning technical_debt.json (pin-td / restore-td).",
         "PARTIALLY_RESOLVED", "fixed for every new 06.1 definition; old accepted definitions unchanged on purpose", "metadata/mesh_definition_v1_2.json technical_debt_ref")
    note("TD-06", "06.1: not modified (texture integrity rule). Proposal only: restrict the Module 01 fringe transfer to <= 2 px around the front core line and re-run 01 -> 02 -> 02.1 "
                  "as a NEW texture version (v4) after approval. Visibility at gameplay scale documented in images/gameplay_scale_comparison.png and texture_integrity_comparison.png.")
    note("TD-08", "06.1: untouched by rule (no alpha quantisation). Distinction kept in the 06.1 audit: AA / interior-alpha pixels are classified separately and never counted as deformation gaps.")
    note("TD-10", "06.1: Windows runners (run_module06_1_verification.ps1/.bat) written but NOT_TESTED (no Windows machine); llvmpipe results never close this item.")
    if bench:
        r = {(x["variant"], x["instances"], x["scenario"]): x for x in bench.get("runs", [])}
        a, b = r.get(("m06", 22, "animated")), r.get(("v12_w2", 22, "animated"))
        txt = f"06.1 llvmpipe, 22 animated: Module 06 {a['frame_ms_median']} ms vs 06.1 {b['frame_ms_median']} ms median frame" if a and b else "06.1 benchmark: see benchmark.json"
    else:
        txt = "06.1 benchmark: see benchmark.json"
    note("TD-17", txt + "; still llvmpipe only (software GL) -> stays OPEN until measured on a real Android/iOS device.")
    dm = j("deformation_metrics.json")
    worse = [r for r in dm.get("per_pose_table", []) if r["class"] == "PRODUCTION" and (r["m06_1_excess_px"] or 0) > (r["m06_excess_px"] or 0) + 10]
    mm = j("motion_metrics.json").get("motions", {})
    worse_motions = [f"{k} {v['m06']['production_visible_gap_sum_px']} -> {v['v12_w2']['production_visible_gap_sum_px']}" for k, v in mm.items()
                     if v["v12_w2"]["production_visible_gap_sum_px"] > v["m06"]["production_visible_gap_sum_px"] + 20]
    # new items
    new = [
        {"id": "TD-24", "area": "neck_chin_collar_wedge", "module_to_resolve": "texture reconstruction (needs approval)", "severity": "medium",
         "issue": "neck extension -5/-10 deg opens a wedge under the chin on the far side (Module 06 metric ~98-103 px at -10): 72 px are mesh triangles whose texture is transparent "
                  "+ ~30 px part gap; at rest this area is hidden by the rigid head (chin). The neck texture has no pixels there, so no mesh/weight change can fill it "
                  "(06.1 tested: crease padding, angle-blend corrective, neck->head / neck->chest rigid attachment w=40 -> unchanged).",
         "status": "OPEN", "proposal": "EXPERIMENTAL texture version only: extend the neck skin under the chin (new neck_v4 texture + its own mesh), keep v3 untouched; or limit neck extension to -5 deg in gameplay animation",
         "evidence": "tests/deformation_refine/results/ablation_neck_attachment.json; review/module06_1/images/neck_deformation_comparison.png",
         "history": [{"module": "06.1", "status": "OPEN", "note": "created"}]},
        {"id": "TD-25", "area": "production_poses_worse_than_module06", "module_to_resolve": "Module 06.2 (weights)", "severity": "medium",
         "issue": "after 06.1 some production poses are WORSE than Module 06 (Module 06 metric excess / visible px): " + "; ".join(
             f"{r['joint']} {r['angle']:+d}: {r['m06_excess_px']} -> {r['m06_1_excess_px']} (visible {r['m06_visible_px']} -> {r['m06_1_visible_px']})"
             for r in worse) + ". Motions with a higher production gap sum than Module 06: " + ", ".join(worse_motions) + ".",
         "status": "OPEN", "proposal": "per-joint contact pairs chosen on the measured slit + intermediate-angle training weight for elbow_far 45-60 and elbow_near 90; never accept automatically",
         "evidence": "tests/deformation_refine/results/deformation_metrics.json per_pose_table, motion_metrics.json; review/module06_1/images/elbow_near_comparison.png, elbow_far_comparison.png",
         "history": [{"module": "06.1", "status": "OPEN", "note": "created"}]},
        {"id": "TD-26", "area": "weight_optimizer_budget", "module_to_resolve": "Module 06.2", "severity": "low",
         "issue": "weights v2 optimisation stops at the 600-iteration limit (not converged); the crease contact pairs cannot all close (energy dominated by the contact term). "
                  "A stronger contact (w 2.0, ablation B) was worse, so the remaining elbow_far 75 / knee_far 60 gaps need a better contact pair set or more iterations, not more weight.",
         "status": "OPEN", "proposal": "contact pairs chosen on the measured slit (render-guided) + higher max_iter; keep the hard constraints",
         "evidence": "metadata/weights_python_validation_v2.json optimization; tests/deformation_refine/results/weight_optimization_metrics.json",
         "history": [{"module": "06.1", "status": "OPEN", "note": "created"}]},
    ]
    ids = {t["id"] for t in td}
    for n in new:
        if n["id"] not in ids:
            td.append(n)
    (MD / "technical_debt.json").write_text(json.dumps(td, indent=1, ensure_ascii=False))
    changes = []
    b0 = {t["id"]: t for t in before}
    for t in td:
        o = b0.get(t["id"])
        if o is None:
            changes.append({"id": t["id"], "change": "added", "status": t["status"]})
        elif o["status"] != t["status"] or "module06_1_notes" in t:
            changes.append({"id": t["id"], "from": o["status"], "to": t["status"], "note": t.get("module06_1_notes", "")[:300]})
    (RES / "technical_debt_update.json").write_text(json.dumps({"rules": __doc__, "changes": changes,
                                                                 "status_counts": {s: sum(t['status'] == s for t in td) for s in sorted(ALLOWED)}}, indent=1, ensure_ascii=False))
    print(json.dumps(changes, ensure_ascii=False)[:600])
    return 0


if __name__ == "__main__":
    sys.exit(main())
