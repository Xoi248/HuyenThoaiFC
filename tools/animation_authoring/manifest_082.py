#!/usr/bin/env python3
"""Module 08.2 review_manifest.json + hash_manifest.json (no commit-hash self-reference: the handover commit is recorded in GIT_INFO.json of the
zip and on the PR). python3 manifest_082.py --tested <sha>"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "review/module08_2"
M8 = "3428c822a42a67105adfb07fa1ec6bfba4693c32"   # Module 08.1 head = parent of module/08.2


def git(*a):
    return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True).stdout.strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tested", required=True)
    a = ap.parse_args()
    ns = [ln.split("\t") for ln in git("diff", "--name-status", M8, a.tested).splitlines()]
    src = [{"status": x[0], "path": x[-1]} for x in ns if x[-1].endswith((".py", ".gd", ".sh", ".ps1", ".bat"))]
    reports = sorted(str(p.relative_to(ROOT)) for p in OUT.glob("*.json")) + ["review/module08_2/module08_2_report.md"]
    images = sorted(str(p.relative_to(ROOT)) for p in (OUT / "images").glob("*.png"))
    gifs = sorted(str(p.relative_to(ROOT)) for p in (OUT / "gifs").rglob("*.gif"))
    reg = json.loads((ROOT / "assets/animations/registry/football_animation_registry_v3.json").read_text())
    clips = [{"animation_id": e["animation_id"], "source_clip": e["source_clip"], "runtime_resource": e["runtime_resource"], "version": e["version"],
              "golden_scope": e.get("golden_scope", False), "frozen_at": e.get("frozen_at"), "validation_status": e.get("validation_status")} for e in reg["animations"] + reg.get("supporting", [])]
    deps = ["assets/animations/registry/football_animation_registry_v3.json", "assets/animations/registry/animation_transition_profiles_v3.json",
            "assets/animations/football_v3/motion_specifications_v3.json", "tests/animation/baseline/regression_comparison_policy_v1.json", "assets/animations/rig/foot_contact_definition.json",
            "assets/animations/rig/ball_contact_definition.json", "tests/animation/baseline/accepted_rig_manifest.json",             "tests/deformation_refine/results_06_2/deformation_metrics.json"]
    doc = {"module": "08.2 - Golden Motion Quality Gate (Golden Six)", "objective": "Golden Six only (idle, walk, run, sprint, short_pass, normal_shot): per-clip profiles, "
           "contact continuity Golden subset, loop refinement (sprint F27), 15 Golden transitions, validator v3 with ground truth, independent ball target, TD-34 policy; "
           "24 main clips + gk_recover frozen; Base Rig unchanged",
           "baseline_commit": M8, "candidate_commit": a.tested, "tested_commit": a.tested, "handover_commit": "recorded in GIT_INFO.json (zip) and the PR (no self-reference)",
           "required_reading": ["review/module08_2/module08_2_report.md", "review/module08_2/acceptance_report.json", "docs/animation/GOLDEN_GATE_08_2.md",
                                "PROJECT_CONTEXT.md", "PROJECT_STATUS.json"],
           "source_changes": src, "dependency_files": deps, "animation_clip_changes": clips,
           "contact_system_changes": ["tools/animation_authoring/contact_v2.py", "tools/animation_authoring/motion.py", "tools/animation_authoring/golden_v3.py",
                                      "tools/animation_authoring/ball_targets.py", "tools/animation_authoring/golden_metrics.py"],
           "transition_changes": ["assets/animations/registry/animation_transition_profiles_v3.json", "scripts/animation/runtime/football_anim_library.gd"],
           "validation_changes": ["tools/animation_authoring/visual_validator_v3.py", "tools/animation_authoring/golden_082.py", "tools/animation_authoring/football_gate.py",
                                  "tools/animation_authoring/isolated_regression_082.py", "tests/animation/run_golden_tests_082.gd", "tests/animation/football_python_tests_082.py"],
           "acceptance_criteria": "review/module08_2/acceptance_report.json", "reports": reports, "visual_evidence": {"images": images, "gifs": gifs,
           "note": "PNG / GIF are git-ignored and shipped in module08_2_review_light.zip; lossless evidence in tests/animation/results/visual_v3/lossless (zip)"},
           "technical_debt": ["assets/characters/base/metadata/technical_debt.json", "review/module08_2/technical_debt_update.json"],
           "reproduction": ["./run_module08_2_verification.sh --all"],
           "known_issues": "see module08_2_report.md and acceptance_report.json (A09 FAIL, A10 / A13 NEEDS_REVIEW; no threshold relaxed)"}
    allp = deps + reports + images + gifs + [c["source_clip"] for c in clips] + [c["runtime_resource"] for c in clips] + doc["required_reading"] + \
        [s["path"] for s in src if s["status"] != "D"] + doc["contact_system_changes"] + doc["transition_changes"] + doc["validation_changes"]
    doc["all_paths"] = sorted(set(allp))
    missing = [p for p in doc["all_paths"] if not (ROOT / p).exists()]
    doc["missing_paths"] = missing
    (OUT / "review_manifest.json").write_text(json.dumps(doc, indent=1) + "\n")
    hm = {p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in doc["all_paths"] if (ROOT / p).is_file() and p != "review/module08_2/hash_manifest.json"}
    (OUT / "hash_manifest.json").write_text(json.dumps({"algorithm": "sha256", "files": hm}, indent=1) + "\n")
    print(len(doc["all_paths"]), "paths, missing", missing)


if __name__ == "__main__":
    main()
