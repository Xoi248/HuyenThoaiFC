#!/usr/bin/env python3
"""Module 08.1 review_manifest.json + hash_manifest.json (no commit-hash self-reference: the handover commit is recorded in GIT_INFO.json of the
zip and on the PR). python3 manifest_081.py --tested <sha>"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "review/module08_1"
M8 = "16170090080dfc14ccd7e7abd351b925c872184a"


def git(*a):
    return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True).stdout.strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tested", required=True)
    a = ap.parse_args()
    ns = [ln.split("\t") for ln in git("diff", "--name-status", M8, a.tested).splitlines()]
    src = [{"status": x[0], "path": x[-1]} for x in ns if x[-1].endswith((".py", ".gd", ".sh", ".ps1", ".bat"))]
    reports = sorted(str(p.relative_to(ROOT)) for p in OUT.glob("*.json")) + ["review/module08_1/module08_1_report.md"]
    images = sorted(str(p.relative_to(ROOT)) for p in (OUT / "images").glob("*.png"))
    gifs = sorted(str(p.relative_to(ROOT)) for p in (OUT / "gifs").rglob("*.gif"))
    reg = json.loads((ROOT / "assets/animations/registry/football_animation_registry_v2.json").read_text())
    clips = [{"animation_id": e["animation_id"], "source_clip": e["source_clip"], "runtime_resource": e["runtime_resource"], "version": e["version"],
              "carried_over_from": e.get("carried_over_from"), "supporting_for": e.get("supporting_for")} for e in reg["animations"] + reg.get("supporting", [])]
    deps = ["assets/animations/registry/football_animation_registry_v2.json", "assets/animations/registry/animation_transition_profiles_v2.json",
            "assets/animations/football_v2/motion_specifications_v2.json", "assets/animations/rig/foot_contact_definition.json",
            "assets/animations/rig/ball_contact_definition.json", "tests/animation/baseline/accepted_rig_manifest.json", "tests/animation/baseline/module08_1_start_snapshot.json",
            "tests/deformation_refine/results_06_2/deformation_metrics.json"]
    doc = {"module": "08.1 - Football Motion Refinement & Contact Continuity", "objective": "fix F11 / F12 / F27, transitions V2, full visual validator, golden six, "
           "library refinement, goalkeeper recovery, portable regression (TD-34), without changing the accepted rig",
           "baseline_commit": M8, "candidate_commit": a.tested, "tested_commit": a.tested, "handover_commit": "recorded in GIT_INFO.json (zip) and the PR (no self-reference)",
           "required_reading": ["review/module08_1/module08_1_report.md", "review/module08_1/acceptance_report.json", "docs/animation/CONTACT_CONTINUITY_V2.md",
                                "docs/animation/ANIMATION_VALIDATION_GUIDE.md", "PROJECT_CONTEXT.md", "PROJECT_STATUS.json"],
           "source_changes": src, "dependency_files": deps, "animation_clip_changes": clips,
           "contact_system_changes": ["tools/animation_authoring/contact_v2.py", "tools/animation_authoring/motion.py", "tools/animation_authoring/contacts.py"],
           "transition_changes": ["assets/animations/registry/animation_transition_profiles_v2.json", "scripts/animation/runtime/football_anim_library.gd"],
           "validation_changes": ["tools/animation_authoring/visual_validator_v2.py", "tools/animation_authoring/visual_exposure_roi.py", "tests/animation/frame_render.gd",
                                  "tools/animation_authoring/football_gate.py", "tests/animation/run_football_tests_081.gd", "tests/animation/football_python_tests_081.py"],
           "acceptance_criteria": "review/module08_1/acceptance_report.json", "reports": reports, "visual_evidence": {"images": images, "gifs": gifs},
           "technical_debt": ["assets/characters/base/metadata/technical_debt.json", "review/module08_1/technical_debt_update.json"],
           "reproduction": ["./run_module08_1_verification.sh --all", "GODOT_PATH=/path/Godot_v4.7.2 ./run_module08_1_verification.sh --library|--visual|--tests|--regression"],
           "known_issues": "see module08_1_report.md sections 1-8 and acceptance_report.json (no criterion relaxed)"}
    allp = deps + reports + images + gifs + [c["source_clip"] for c in clips] + [c["runtime_resource"] for c in clips] + doc["required_reading"] + \
        [s["path"] for s in src if s["status"] != "D"] + doc["contact_system_changes"] + doc["transition_changes"] + doc["validation_changes"]
    doc["all_paths"] = sorted(set(allp))
    missing = [p for p in doc["all_paths"] if not (ROOT / p).exists()]
    doc["missing_paths"] = missing
    (OUT / "review_manifest.json").write_text(json.dumps(doc, indent=1) + "\n")
    hm = {p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in doc["all_paths"] if (ROOT / p).is_file() and p != "review/module08_1/hash_manifest.json"}
    (OUT / "hash_manifest.json").write_text(json.dumps({"algorithm": "sha256", "files": hm}, indent=1) + "\n")
    print(len(doc["all_paths"]), "paths, missing", missing)


if __name__ == "__main__":
    main()
