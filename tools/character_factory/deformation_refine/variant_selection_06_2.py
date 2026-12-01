#!/usr/bin/env python3
"""Module 06.2D - per-part variant selection report (data from the c62 / c62n Godot audits + 24-frame selection motions).
Variant labels per part:
  A = Module 06 part (mesh v1_1 + skin v1)          B = Module 06.1 part (mesh v1_2 + skin v2)
  N = 06.2 neck (mesh v1_3_neck on neck_v3 + skin v3_neck_b)    X = experimental neck_v3x (visible fill, rejected)
  D = 06.2 limb candidate (mesh v1_2 p2 + local re-optimisation, crease contact at 75 deg; skin v3_limbs_d)
  E = 06.2 limb candidate (mesh v1_2 p2 + local re-optimisation, banded contact 45/75 deg; skin v3_limbs_e)
Weights are never copied across topologies: every part keeps the weights generated for its own mesh (hybrid_rig.py asserts it).
  python3 variant_selection_06_2.py -> results_06_2/variant_selection_report.json"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
R1 = ROOT / "tests/deformation_refine/results"
R2 = ROOT / "tests/deformation_refine/results_06_2"

PARTS = {
    "neck": {"joints": ["neck"], "angles": ["-10", "-5", "+5", "+10"], "audit": "c62n",
             "variants": {"A": "m06", "B": "v12_w2", "N": "v13_h1b", "X": "v13_x"}, "chosen": "N",
             "reason": "N halves the neck wedge (-10: 98->48 px, -5: 41->21 px) with no new error; X fills it but visibly changes the rest pose (rejected); A/B keep the full wedge"},
    "arm_near": {"joints": ["elbow_near", "wrist_near", "shoulder_near"], "angles": ["+45", "+60", "+75", "+90"], "audit": "c62",
                 "variants": {"A": "m06", "B": "v12_w2"}, "chosen": "A",
                 "reason": "B (06.1) regressed elbow_near motion (82 -> 151 px) and +90 (largest 84); A restores Module 06 behaviour (motion 82 px, +90 largest 19)"},
    "arm_far": {"joints": ["elbow_far", "wrist_far", "shoulder_far"], "angles": ["+45", "+60", "+75", "+90"], "audit": "c62",
                "variants": {"A": "m06", "B": "v12_w2", "D": "v13_d", "E": "v13_e"}, "chosen": "D",
                "reason": "D is the only variant meeting +75 (<=12 / <=7) while keeping +90; +45/+60 are worse than Module 06 (NEEDS_REVIEW), motion elbow_far 690 -> 268 px"},
    "leg_far": {"joints": ["knee_far", "ankle_far", "hip_far"], "angles": ["+45", "+60", "+75", "+90"], "audit": "c62",
                "variants": {"A": "m06", "B": "v12_w2", "D": "v13_d", "E": "v13_e"}, "chosen": "B",
                "reason": "D / E are much worse at +45..+60 (60: 85 / 79 px); B keeps +75 (14/9) but misses the +60 target (24/3 vs <=12/<=3)"},
    "leg_near": {"joints": ["knee_near", "hip_near"], "angles": ["+45", "+60", "+90"], "audit": "c62", "variants": {"A": "m06", "B": "v12_w2"}, "chosen": "B",
                 "reason": "06.2H: keep 06.1 (no regression to fix)"},
    "torso": {"joints": ["shoulder_near", "shoulder_far", "spine", "chest"], "angles": ["+15", "-15", "+30"], "audit": "c62", "variants": {"A": "m06", "B": "v12_w2"}, "chosen": "B",
              "reason": "keep 06.1; hard cap upper_arm->torso <= 0.35 enforced on the final arrays (5 vertices, max change 0.0054)"},
    "pelvis": {"joints": ["hip_near", "hip_far", "waist"], "angles": ["+15", "-15", "+30"], "audit": "c62", "variants": {"A": "m06", "B": "v12_w2"}, "chosen": "B",
               "reason": "06.2H: keep 06.1 hip"},
}


def main() -> int:
    jm = {a: json.loads((R1 / f"{a}_audit/joint_metrics.json").read_text()) for a in ("c62", "c62n")}
    mot = json.loads((R2 / "selection/motion_metrics.json").read_text())
    hyb = json.loads((ROOT / "tools/character_factory/deformation_refine/hybrids/final_v1_3.json").read_text())
    out = {"generated_by": "variant_selection_06_2.py", "metric": "Module 06 gap metric (excess vs the same variant at rest / largest excess component), Godot renders",
           "labels": __doc__.split("Variant labels per part:")[1].split("Weights are never")[0].strip(),
           "rule": "no weight copy across topologies; per-part mesh + its own weights (hash asserted in hybrid_rig.py)",
           "final_assembly": hyb, "parts": {}, "motions_24f_selection": {}}
    for pid, d in PARTS.items():
        tab = {}
        for lab, var in d["variants"].items():
            for j in d["joints"]:
                m = jm[d["audit"]].get(f"{j}|{var}")
                if not m:
                    continue
                for ang in d["angles"]:
                    if ang in m:
                        r = m[ang]
                        tab.setdefault(lab, {})[f"{j}@{ang}"] = [r["m06_excess_px"], r["m06_largest_excess_px"], r["cpu"]["inverted"], r.get("outline_breaks_vs_rest", 0)]
        out["parts"][pid] = {"candidates": {k: v for k, v in d["variants"].items()}, "chosen": d["chosen"], "reason": d["reason"],
                             "table_[excess,largest,inverted,outline_breaks]": tab, "source": f"tests/deformation_refine/results/{d['audit']}_audit/joint_metrics.json"}
    for mn, m in mot["motions"].items():
        out["motions_24f_selection"][mn] = {v: m[v]["production_visible_gap_sum_px"] for v in mot["variants"] if v in m}
    out["motions_24f_selection_totals"] = {v: sum(x[v] for x in out["motions_24f_selection"].values() if v in x) for v in mot["variants"]}
    out["final_variant_equivalent"] = "v13_dA (identical weights before the 06.2I hard-cap pass; final = v13)"
    (R2 / "variant_selection_report.json").write_text(json.dumps(out, indent=1))
    print(out["motions_24f_selection_totals"])
    for p, d in out["parts"].items():
        print(p, d["chosen"], {k: v for k, v in list(d["table_[excess,largest,inverted,outline_breaks]"].items())})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
