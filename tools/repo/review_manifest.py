#!/usr/bin/env python3
"""§30 - review/<module>/review_manifest.json: what a reviewer (human or AI) must read, grouped, with SHA256 for every evidence file.
Source changes are taken from git (working tree vs the module baseline commit), so the list is complete by construction.
Large binaries (PNG / GIF / ZIP) live in the GitHub Release; their SHA256 is recorded here so a download can be verified.
  python3 tools/repo/review_manifest.py --module 06.2 --baseline b4fa70d [--zip dist/module06_2_review.zip] [--release-url URL]"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def git(*a) -> str:
    return subprocess.run(["git", "-C", str(ROOT), *a], check=True, capture_output=True, text=True).stdout


def entry(path: str, role: str) -> dict:
    p = ROOT / path
    return {"path": path, "role": role, "exists": p.exists(), "sha256": sha(p) if p.is_file() else None, "bytes": p.stat().st_size if p.is_file() else None}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--module", default="06.2")
    ap.add_argument("--baseline", default="b4fa70d")
    ap.add_argument("--zip", type=Path, default=None)
    ap.add_argument("--release-url", default=None)
    ap.add_argument("--pr-url", default=None)
    ap.add_argument("--impl-sha", default=None)
    a = ap.parse_args()
    mid = a.module.replace(".", "_")
    rev = f"review/module{mid}"
    st = git("diff", "--name-status", a.baseline).splitlines()
    untracked = [f for f in git("ls-files", "--others", "--exclude-standard").splitlines() if f]
    added = sorted({ln.split("\t")[-1] for ln in st if ln.startswith("A")} | set(untracked))
    modified = sorted(ln.split("\t")[-1] for ln in st if ln.startswith("M"))
    removed = sorted(ln.split("\t")[-1] for ln in st if ln.startswith("D"))
    def code(fs):
        return [f for f in fs if f.endswith((".py", ".gd", ".sh", ".ps1", ".bat", ".tscn"))]
    acc = json.loads((ROOT / rev / "acceptance_report.json").read_text())
    td = json.loads((ROOT / "assets/characters/base/metadata/technical_debt.json").read_text())
    imgs = sorted((ROOT / rev / "images").glob("*.png"))
    gifs = sorted((ROOT / rev / "gifs").glob("*.gif"))
    man = {
        "schema": "huyen_thoai_fc.review_manifest.v1", "module_id": a.module, "status": acc["module_status"], "recommendation": acc["recommendation"],
        "approved": False, "approval_rule": "only the owner can approve; this manifest never marks APPROVED",
        "repository": "https://github.com/Xoi248/HuyenThoaiFC", "branch": f"module/{a.module}", "baseline_commit": a.baseline,
        "implementation_commit": a.impl_sha, "pull_request": a.pr_url, "release_url": a.release_url,
        "reading_order": [f"{rev}/module06_2_report.md", f"{rev}/acceptance_report.json", f"{rev}/variant_selection_report.json",
                          f"{rev}/deformation_metrics.json", f"{rev}/neck_reconstruction_report.json", "release: images/ + gifs/ (module06_2_review.zip)"],
        "groups": {
            "REQUIRED_REVIEW": [entry(f"{rev}/{n}", r) for n, r in (("module06_2_report.md", "final report (Vietnamese)"), ("acceptance_report.json", "A01-A24 + B01-B15"),
                                                                   ("variant_selection_report.json", "per-part selection"), ("technical_debt_update.json", "TD changes with history"))],
            "SOURCE_CODE": {"added": [entry(f, "added") for f in code(added)], "modified": [entry(f, "modified") for f in code(modified)], "removed": code(removed)},
            "VALIDATION": [entry(f"{rev}/{n}", r) for n, r in (("weight_validation.json", "06.2I hard constraints on final Godot arrays"), ("holdout_validation.json", "fresh holdout + stress"),
                                                              ("deformation_metrics.json", "per-angle metrics, 3 versions"), ("render_metrics.json", "render summary"),
                                                              ("godot_refine_tests_v1_3.json", "D01-D11 on v1_3"), ("d11_consistency_v1_3.json", "CPU/GPU"),
                                                              ("godot_mesh_tests_v1_3.json", "M-tests"), ("godot_mesh_tests_v1_3_weighted.json", "M-tests weighted"),
                                                              ("overlap_validation_v3.json", "depth sorting"), ("rest_check.json", "rest pixels"), ("stress_analysis.json", "06.2M"),
                                                              ("motion_metrics.json", "48-frame motions"), ("defect_localization.json", "06.2A"), ("neck_reconstruction_report.json", "06.2B"))],
            "VISUAL_REVIEW": {"images": [{"path": str(p.relative_to(ROOT)), "sha256": sha(p), "bytes": p.stat().st_size, "location": "GitHub Release (zip) - not in Git"} for p in imgs],
                              "gifs": [{"path": str(p.relative_to(ROOT)), "sha256": sha(p), "bytes": p.stat().st_size, "location": "GitHub Release (zip) - not in Git"} for p in gifs],
                              "gif_validation": entry(f"{rev}/gif_validation.json", "frame counts / sha")},
            "PERFORMANCE": [entry(f"{rev}/benchmark.json", "llvmpipe benchmark, relative only")],
            "REGRESSION": [entry(f"{rev}/regression_check.json", "Module 04-06 + 06.1 runtime + assets unchanged"), entry(f"{rev}/regression_06_1_outputs.json", "assets byte-identical vs baseline"),
                           entry(f"{rev}/input_manifest_verify.json", "220 accepted inputs")],
            "OPTIONAL_DEBUG": [entry(f"{rev}/texture_integrity.json", "texture v3 -> v4 changes"), entry(f"{rev}/hash_manifest.json", "sha256 of every new definition/report/image/gif/code"),
                               entry(f"{rev}/run_manifest_module06_2.json", "runner steps + exit codes")],
        },
        "definitions": [entry(f"assets/characters/base/metadata/{n}", "06.2 versioned definition") for n in
                        ("character_definition_v4.json", "mesh_definition_v1_3.json", "skin_weights_definition_v3.json", "mesh_smoke_test_weights_v1_3.json", "final_rig_candidate_definition.json")]
                       + [entry("assets/characters/base/parts_completed_v3/neck_v3.png", "06.2B neck texture")],
        "configs": [entry(f, "config") for f in ("tools/character_factory/auto_weights/weight_config_v3.json", "tools/character_factory/auto_weights/weight_config_v3_limbs.json",
                                                 "tools/character_factory/deformation_refine/hybrids/final_v1_3.json", "tests/deformation_refine/jobs/extra_06_2.json")],
        "dependencies": {"godot": "4.7.2-stable (gl_compatibility / opengl3)", "python": ">=3.10 numpy pillow scipy", "modules": ["06.1 (baseline B)", "06 (baseline A)"]},
        "tests": ["tests/auto_mesh/run_mesh_tests.gd -- --mesh-set=v1_3 | v1_3_weighted", "tests/deformation_refine/run_refine_tests.gd -- --set=v1_3",
                  "tests/character_assembly/overlap_test.gd -- --mesh --mesh-set=v1_3_weighted", "tests/deformation_refine/benchmark_06_1.gd -- --module=06.2"],
        "runners": [entry(f"run_module06_2_verification.{x}", "runner" + (" (NOT_TESTED on Windows)" if x != "sh" else "")) for x in ("sh", "ps1", "bat")],
        "technical_debt": {"file": "assets/characters/base/metadata/technical_debt.json", "open": [t["id"] for t in td if t["status"] in ("OPEN", "PARTIALLY_RESOLVED")]},
        "known_issues": acc["remaining_issues"],
        "release_assets": ([{"name": a.zip.name, "sha256": sha(a.zip), "bytes": a.zip.stat().st_size}] if a.zip and a.zip.exists() else []),
        "reproduction": ["git clone https://github.com/Xoi248/HuyenThoaiFC.git && cd HuyenThoaiFC && git checkout module/06.2",
                         "./run_module06_2_verification.sh --validate   # final candidate only (Godot 4.7.2 required, GODOT_PATH=...)",
                         "./run_module06_2_verification.sh --all        # full regeneration",
                         "sha256sum -c against review/module06_2/hash_manifest.json for downloaded release assets"],
    }
    missing = [e["path"] for g in man["groups"].values() for e in (g if isinstance(g, list) else (g.get("added", []) + g.get("modified", []) if "added" in g else [])) if isinstance(e, dict) and not e["exists"]]
    man["missing_paths"] = missing
    (ROOT / rev / "review_manifest.json").write_text(json.dumps(man, indent=1, ensure_ascii=False) + "\n")
    print("review_manifest.json:", len(imgs), "images,", len(gifs), "gifs; missing", missing)
    return 0 if not missing else 1


if __name__ == "__main__":
    sys.exit(main())
