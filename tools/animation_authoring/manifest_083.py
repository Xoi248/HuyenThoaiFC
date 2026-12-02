#!/usr/bin/env python3
"""Module 08.3 review_manifest.json + hash_manifest.json (no commit-hash self-reference: the handover commit is recorded in GIT_INFO.json of the
zip and on the PR). python3 manifest_083.py --tested <sha>"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "review/module08_3"
M8 = "4db95fa52e1cf084baf37eecb5e9b90143b8e59f"   # Module 08.2 handover head = parent of module/08.3


def git(*a):
    return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True).stdout.strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tested", required=True)
    a = ap.parse_args()
    ns = [ln.split("\t") for ln in git("diff", "--name-status", M8, a.tested).splitlines()]
    src = [{"status": x[0], "path": x[-1]} for x in ns if x[-1].endswith((".py", ".gd", ".sh", ".ps1", ".bat"))]
    reports = sorted(str(p.relative_to(ROOT)) for p in OUT.glob("*.json")) + ["review/module08_3/module08_3_report.md", "review/module08_3/GOLDEN_VISUAL_ACCEPTANCE.md"]
    images = sorted(str(p.relative_to(ROOT)) for p in (OUT / "images").glob("*.png"))
    gifs = sorted(str(p.relative_to(ROOT)) for p in (OUT / "gifs").rglob("*.gif"))
    reg = json.loads((ROOT / "assets/animations/registry/football_animation_registry_v3.json").read_text())
    clips = [{"animation_id": e["animation_id"], "source_clip": e["source_clip"], "runtime_resource": e["runtime_resource"], "version": e["version"],
              "golden_scope": e.get("golden_scope", False), "frozen_at": e.get("frozen_at"), "validation_status": e.get("validation_status")} for e in reg["animations"] + reg.get("supporting", [])]
    deps = ["assets/animations/registry/football_animation_registry_v3.json", "assets/animations/registry/animation_transition_profiles_v3.json",
            "assets/animations/football_v3/motion_specifications_v3.json", "tests/animation/baseline/regression_comparison_policy_v1.json", "assets/animations/registry/transition_bridges_v1.json", "assets/animations/football_v3_3/locomotion/sprint.json", "assets/animations/rig/foot_contact_definition.json",
            "assets/animations/rig/ball_contact_definition.json", "tests/animation/baseline/accepted_rig_manifest.json",             "tests/deformation_refine/results_06_2/deformation_metrics.json"]
    doc = {"module": "08.3 - Transition Finalization & Visual Acceptance (Golden scope)", "objective": "15 Golden transitions (contact-aware bridge), sprint "
           "geometry (local refinement), visual validator line art, Golden visual acceptance dossier; 25 frozen clips + 5 Golden clips unchanged; Base Rig unchanged",
           "baseline_commit": M8, "candidate_commit": a.tested, "tested_commit": a.tested, "handover_commit": "recorded in GIT_INFO.json (zip) and the PR (no self-reference)",
           "accepted_rig_reference": "tests/animation/baseline/accepted_rig_manifest.json", "frozen_library_manifest": "review/module08_3/frozen_library_regression.json",
           "required_reading": ["review/module08_3/module08_3_report.md", "review/module08_3/acceptance_report.json", "review/module08_3/GOLDEN_VISUAL_ACCEPTANCE.md",
                                "docs/animation/TRANSITION_BRIDGE_08_3.md", "PROJECT_CONTEXT.md", "PROJECT_STATUS.json"],
           "source_changes": src, "dependency_files": deps, "animation_clip_changes": clips,
           "transition_definitions": ["assets/animations/registry/transition_bridges_v1.json", "review/module08_3/transition_bridge_definitions.json"],
           "sprint_changes": ["tools/animation_authoring/sprint_refine_083.py", "assets/animations/football_v3_3/locomotion/sprint.json", "review/module08_3/sprint_local_refinement.json"],
           "validator_changes": ["tools/animation_authoring/lineart_v1.py", "tools/animation_authoring/visual_validator_083.py"],
           "per_clip_visual_acceptance": "review/module08_3/golden_visual_acceptance.json",
           "contact_system_changes": ["scripts/animation/runtime/transition_bridge.gd", "scripts/animation/anim_player.gd", "scripts/animation/contacts/foot_contacts.gd"],
           "transition_changes": ["scripts/animation/runtime/football_anim_library.gd", "tools/animation_authoring/transition_bridge.py", "tools/animation_authoring/transition_sim.py"],
           "validation_changes": ["tests/animation/run_golden_tests_083.gd", "tests/animation/run_transition_runtime_083.gd", "tests/animation/frozen_playback_083.gd",
                                  "tests/animation/benchmark_083.gd", "tests/animation/football_python_tests_083.py", "tools/animation_authoring/isolated_regression_083.py"],
           "acceptance_criteria": "review/module08_3/acceptance_report.json", "reports": reports, "visual_evidence": {"images": images, "gifs": gifs,
           "note": "PNG / GIF are git-ignored and shipped in module08_3_review_light.zip; lossless evidence in tests/animation/results/m083/lossless (zip)"},
           "test_reports": ["tests/animation/results/m083/golden_tests_083.json", "tests/animation/results/m083/golden_transitions_v083.json", "tests/animation/results/m083/transition_runtime.json"],
           "regression_reports": ["review/module08_3/regression_report.json", "tests/animation/results/regression_isolation_083.json"],
           "performance_reports": ["review/module08_3/benchmark.json"],
           "technical_debt": ["assets/characters/base/metadata/technical_debt.json", "review/module08_3/technical_debt_update.json"],
           "reproduction": ["./run_module08_3_verification.sh --all", "./run_module08_3_verification.sh --transition run->normal_shot"],
           "known_issues": "see module08_3_report.md, acceptance_report.json and GOLDEN_VISUAL_ACCEPTANCE.md (no threshold relaxed)"}
    allp = deps + reports + images + gifs + [c["source_clip"] for c in clips] + [c["runtime_resource"] for c in clips] + doc["required_reading"] + \
        [s["path"] for s in src if s["status"] != "D"] + doc["contact_system_changes"] + doc["transition_changes"] + doc["validation_changes"]
    doc["all_paths"] = sorted(set(allp))
    missing = [p for p in doc["all_paths"] if not (ROOT / p).exists()]
    doc["missing_paths"] = missing
    (OUT / "review_manifest.json").write_text(json.dumps(doc, indent=1) + "\n")
    hm = {p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in doc["all_paths"] if (ROOT / p).is_file() and p != "review/module08_3/hash_manifest.json"}
    (OUT / "hash_manifest.json").write_text(json.dumps({"algorithm": "sha256", "files": hm}, indent=1) + "\n")
    print(len(doc["all_paths"]), "paths, missing", missing)


if __name__ == "__main__":
    main()
