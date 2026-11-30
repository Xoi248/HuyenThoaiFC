#!/usr/bin/env python3
"""Module 06 - W29 regression. Usage:
  regression_check.py snapshot   (before running the Module 04 / 05 / 05.1 runners)
  regression_check.py pin-td     (before EACH old runner) technical_debt.json := the TD snapshot embedded in the accepted
                                 skeleton/mesh definitions (Module 04/05 generators embed the TD log -> TD-23)
  regression_check.py restore-td (after the old runners) puts the current TD log back
  regression_check.py verify     (after) -> tests/auto_weights/results/regression_check.json
Every accepted data file must be byte-identical after the old runners regenerated it, and each runner's own report
must still pass (05.1: C07 stays the accepted ACCEPTED_WITH_TOLERANCE item, reported by that runner as NEEDS_REVIEW)."""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
B = ROOT / "assets/characters/base"
MD = B / "metadata"
RES = ROOT / "tests/auto_weights/results"
SNAP = RES / "regression_snapshot.json"
DATA = ["skeleton_definition.json", "anatomical_landmarks.json", "anatomical_profile.json", "part_bone_mapping.json", "joint_limits.json",
        "character_definition.json", "character_definition_v3.json", "mesh_definition.json", "mesh_definition_v1_1.json", "mesh_joint_regions.json",
        "mesh_joint_regions_v1_1.json", "mesh_smoke_test_weights.json", "mesh_smoke_test_weights_v1_1.json", "mesh_smoke_test_weights_v1_hip_compare.json",
        "leg_near_v3_provenance.json"]


def files():
    out = [MD / f for f in DATA]
    out += sorted((B / "parts_completed_v2").glob("*.png")) + sorted((B / "parts_completed_v3").glob("*.png"))
    out += [MD / "skin_weights_definition_v1.json"]
    return out


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    mode = sys.argv[1]
    RES.mkdir(parents=True, exist_ok=True)
    if mode == "snapshot":
        SNAP.write_text(json.dumps({str(p.relative_to(ROOT)): sha(p) for p in files() if p.exists()}, indent=1))
        (RES / "technical_debt_current.json").write_bytes((MD / "technical_debt.json").read_bytes())
        return 0
    if mode == "pin-td":
        emb = json.loads((MD / "skeleton_definition.json").read_text())["technical_debt"]
        for f in ("mesh_definition.json", "mesh_definition_v1_1.json"):
            assert json.loads((MD / f).read_text())["technical_debt"] == emb, f"embedded TD differs in {f}"
        (MD / "technical_debt.json").write_text(json.dumps(emb, indent=1, ensure_ascii=False))
        return 0
    if mode == "restore-td":
        (MD / "technical_debt.json").write_bytes((RES / "technical_debt_current.json").read_bytes())
        return 0
    snap = json.loads(SNAP.read_text())
    changed = {k: {"before": v, "after": sha(ROOT / k) if (ROOT / k).exists() else None} for k, v in snap.items() if not (ROOT / k).exists() or sha(ROOT / k) != v}
    man = json.loads((RES / "run_manifest_module06.json").read_text()) if (RES / "run_manifest_module06.json").exists() else {}
    steps = {s["name"]: s.get("exit_code") for s in man.get("steps_so_far", man.get("steps", []))}
    sk = json.loads((MD / "skeleton_validation_report.json").read_text())["summary"]
    m5 = json.loads((MD / "mesh_validation_report.json").read_text())["summary"]
    m51 = json.loads((MD / "module05_1_validation_report.json").read_text())
    r04 = sk.get("godot_fail") == 0 and sk.get("not_tested") == 0
    r05 = all(v.get("FAIL", 1) == 0 and v.get("NOT_TESTED", 1) == 0 for v in m5.values())
    r051 = not m51["module05_summary"]["fail"] and not m51["module05_summary"]["not_tested"] and not m51["c_summary"]["fail"] and not m51["c_summary"]["not_tested"] \
        and m51["c_summary"]["needs_review"] == ["C07"]
    runners = {k: steps.get(k) for k in ("regression_module04", "regression_module05", "regression_module05_1")}
    status = "PASS" if not changed and r04 and r05 and r051 and all(v == 0 for v in runners.values()) else "FAIL"
    out = {"status": status, "runner_exit_codes": runners, "module04": sk, "module05": m5,
           "module05_1": {"module05_tests": m51["module05_summary"], "c_tests": m51["c_summary"], "C07": "ACCEPTED_WITH_TOLERANCE by the user (runner keeps reporting NEEDS_REVIEW)"},
           "accepted_files_checked": len(snap), "accepted_files_changed": changed,
           "td_pinning": "technical_debt.json pinned to the TD snapshot embedded in the accepted definitions before each old runner, restored afterwards (TD-23)"}
    (RES / "regression_check.json").write_text(json.dumps(out, indent=1))
    print(status, "changed", list(changed))
    return 0 if status == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
