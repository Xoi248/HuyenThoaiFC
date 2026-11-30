#!/usr/bin/env python3
"""Module 06.1K - regression of every earlier module WITHOUT touching the accepted Module 06 production data.
  regression_06_1.py backup    byte-exact copy of the Module 06 outputs the old runner regenerates (weights v1, report,
                               TD log, tests/auto_weights/results) -> tests/deformation_refine/regression_backup/
  (then run_module06_verification.sh: Module 06 W00-W29, which itself runs the Module 04 / 05 / 05.1 runners with TD pinning)
  regression_06_1.py verify    compares the re-run with the accepted Module 06 run, archives the re-run logs/results to
                               tests/deformation_refine/results/regression/ and restores every backed-up file byte-exact
Pass criteria: Module 06 summary identical to the accepted one (24 PASS / 5 NEEDS_REVIEW / 1 STRESS_WARNING / 0 FAIL / 0 NOT_TESTED),
W22 (rest pixel-identical) + W29 (04/05/05.1 regression, C07 ACCEPTED_WITH_TOLERANCE) PASS, regenerated production weights v1
numerically identical to the accepted file (every dense weight, bit-for-bit; only the 'generated' timestamp may differ),
accepted files byte-identical after restore."""
from __future__ import annotations

import hashlib
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
MD = ROOT / "assets/characters/base/metadata"
BK = ROOT / "tests/deformation_refine/regression_backup"
OUT = ROOT / "tests/deformation_refine/results/regression"
FILES = ["skin_weights_definition_v1.json", "skin_weights_initial_v1.json", "weights_python_validation.json", "module06_validation_report.json",
         "technical_debt.json", "skeleton_validation_report.json", "mesh_validation_report.json", "module05_1_validation_report.json"]
DIRS = ["tests/auto_weights/results", "tests/auto_mesh/results", "tests/character_assembly/results", "review/module06"]
ACCEPTED_SUMMARY = {"PASS": 24, "FAIL": 0, "NEEDS_REVIEW": 5, "NOT_TESTED": 0, "STRESS_WARNING": 1}


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def backup() -> int:
    if BK.exists():
        shutil.rmtree(BK)
    (BK / "metadata").mkdir(parents=True)
    man = {}
    for f in FILES:
        if (MD / f).exists():
            shutil.copy2(MD / f, BK / "metadata" / f)
            man["metadata/" + f] = sha(MD / f)
    for d in DIRS:
        if (ROOT / d).exists():
            shutil.copytree(ROOT / d, BK / d)
            man[d + "/"] = sum(1 for _ in (ROOT / d).rglob("*"))
    (BK / "manifest.json").write_text(json.dumps(man, indent=1))
    print("backup", len(man), "entries")
    return 0


def dense(p: Path) -> dict:
    d = json.loads(p.read_text())
    return {pid: {b: v for b, v in m["dense_weights"].items()} for pid, m in d["meshes"].items()}


def verify() -> int:
    rep = json.loads((MD / "module06_validation_report.json").read_text())
    acc = json.loads((BK / "metadata/module06_validation_report.json").read_text())
    summ = {k: len(v) for k, v in rep["summary"].items()}
    same_ids = rep["summary"] == acc["summary"]
    w_same = dense(MD / "skin_weights_definition_v1.json") == dense(BK / "metadata/skin_weights_definition_v1.json")
    w22 = rep["tests"]["W22"]["status"]
    w29 = rep["tests"]["W29"]["status"]
    reg = json.loads((ROOT / "tests/auto_weights/results/regression_check.json").read_text()) if (ROOT / "tests/auto_weights/results/regression_check.json").exists() else {}
    es = rep.get("execution_steps", [])
    es = es.get("steps", []) if isinstance(es, dict) else es
    steps = {s["name"]: s["exit_code"] for s in es}
    # archive the re-run
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    for f in ("module06_validation_report.json", "skeleton_validation_report.json", "mesh_validation_report.json", "module05_1_validation_report.json"):
        shutil.copy2(MD / f, OUT / f"rerun_{f}")
    src = ROOT / "tests/auto_weights/results"
    for f in src.glob("*"):
        if f.is_file() and (f.suffix in (".json", ".log", ".txt")):
            shutil.copy2(f, OUT / f.name)
    # restore byte-exact
    man = json.loads((BK / "manifest.json").read_text())
    for k in man:
        if k.startswith("metadata/"):
            shutil.copy2(BK / k, MD / k.split("/", 1)[1])
    for d in DIRS:
        if (BK / d).exists():
            if (ROOT / d).exists():
                shutil.rmtree(ROOT / d)
            shutil.copytree(BK / d, ROOT / d)
    restored = all(sha(MD / k.split("/", 1)[1]) == v for k, v in man.items() if k.startswith("metadata/"))
    ok = same_ids and summ == {k: ACCEPTED_SUMMARY.get(k, 0) for k in summ} and w_same and w22 == "PASS" and w29 == "PASS" and restored \
        and reg.get("status") == "PASS"
    out = {"status": "PASS" if ok else "FAIL", "module06_summary_rerun": rep["summary"], "module06_summary_accepted": acc["summary"], "summary_identical": same_ids,
           "W22_rest_pixel_identical": w22, "W29_module04_05_05_1": w29, "module04_05_05_1_regression_check": reg,
           "production_weights_v1_regenerated_identical": w_same, "accepted_files_restored_byte_exact": restored,
           "C07": "ACCEPTED_WITH_TOLERANCE (05.1 runner still reports NEEDS_REVIEW by design)", "runner_steps": steps,
           "note": "the Module 06 runner regenerates weights v1 with a new timestamp and wipes its results folder; both are restored byte-exact afterwards so the accepted Module 06 production data is never replaced"}
    (OUT / "regression_06_1.json").write_text(json.dumps(out, indent=1))
    print(out["status"], "summary identical", same_ids, "weights identical", w_same, "W22", w22, "W29", w29, "restored", restored)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit({"backup": backup, "verify": verify}[sys.argv[1]]())
