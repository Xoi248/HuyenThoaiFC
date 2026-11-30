#!/usr/bin/env python3
"""Module 06.1 - SHA256 manifest of every accepted input (snapshot) and verification that none changed (verify).
  input_manifest.py snapshot  -> tests/deformation_refine/results/input_manifest.json
  input_manifest.py verify    -> tests/deformation_refine/results/input_manifest_verify.json (A01)"""
from __future__ import annotations

import datetime
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
B = ROOT / "assets/characters/base"
OUT = ROOT / "tests/deformation_refine/results"
ACCEPTED = {
    "source_image": ["source/*.png"],
    "module01_raw_textures": ["parts_raw/*.png", "parts_full_canvas/*.png"],
    "module02_textures": ["parts_completed/*.png", "reconstruction_masks/**/*.png"],
    "module02_1_v2_textures": ["parts_completed_v2/*.png", "reconstruction_masks_v2/**/*.png"],
    "module05_1_v3_texture": ["parts_completed_v3/*.png", "reconstruction_masks_v3/**/*.png"],
    "joint_masks": ["metadata/joint_masks/**/*"],
    "definitions": ["metadata/skeleton_definition.json", "metadata/anatomical_landmarks.json", "metadata/anatomical_profile.json", "metadata/joint_limits.json",
                    "metadata/part_bone_mapping.json", "metadata/character_definition.json", "metadata/character_definition_v3.json", "metadata/layer_order.json"],
    "module05_mesh": ["metadata/mesh_definition.json", "metadata/mesh_joint_regions.json", "metadata/mesh_smoke_test_weights.json"],
    "module05_1_mesh": ["metadata/mesh_definition_v1_1.json", "metadata/mesh_joint_regions_v1_1.json", "metadata/mesh_smoke_test_weights_v1_1.json",
                        "metadata/mesh_smoke_test_weights_v1_hip_compare.json", "metadata/leg_near_v3_provenance.json"],
    "module06_weights": ["metadata/skin_weights_definition_v1.json", "metadata/skin_weights_initial_v1.json"],
    "module06_reports": ["metadata/module06_validation_report.json", "metadata/weights_python_validation.json", "metadata/technical_debt.json"],
}
EXTRA = ["tests/auto_weights/results/render_metrics.json", "tests/auto_weights/results/regression_check.json", "tests/auto_weights/results/benchmark.json",
         "tests/auto_weights/results/module06_gif_validation.json", "tests/auto_weights/baseline_module05_1/mesh_rest_render.png",
         "tests/auto_weights/results/render/rest_optimized_1254.png"]
MUTABLE = {"metadata/technical_debt.json", "metadata/module06_validation_report.json"}   # may be updated by 06.1 reporting (history kept)


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def collect() -> dict:
    out = {}
    for grp, pats in ACCEPTED.items():
        for pat in pats:
            for p in sorted(B.glob(pat)):
                if p.is_file() and not p.name.endswith(".import"):
                    out[str(p.relative_to(ROOT))] = {"group": grp, "sha256": sha(p), "bytes": p.stat().st_size}
    for e in EXTRA:
        p = ROOT / e
        if p.is_file():
            out[e] = {"group": "module06_evidence", "sha256": sha(p), "bytes": p.stat().st_size}
    return out


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    mode = sys.argv[1] if len(sys.argv) > 1 else "snapshot"
    mp = ROOT / "tests/deformation_refine/baseline_module06/input_manifest.json"   # pinned in Git
    if mode == "snapshot":
        if mp.exists() and "--force" not in sys.argv:
            print("manifest exists (kept: it is the 06.1 start snapshot); use --force to retake")
            return 0
        files = collect()
        mp.write_text(json.dumps({"taken": datetime.datetime.now().astimezone().isoformat(timespec="seconds"), "file_count": len(files), "files": files}, indent=1))
        print("snapshot", len(files))
        return 0
    snap = json.loads(mp.read_text())["files"]
    now = collect()
    # fresh clone: test results / large reports are not in Git -> use the pinned Module 06 baseline copies (same content)
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from pinned import evidence, module06_pyval_bytes
    for k in snap:
        if k in now:
            continue
        if k.endswith("metadata/weights_python_validation.json"):
            b = module06_pyval_bytes()
            now[k] = {"group": snap[k]["group"], "sha256": hashlib.sha256(b).hexdigest(), "bytes": len(b), "resolved": "pinned gz"}
        elif k.startswith("tests/auto_weights/results/") and evidence(k).exists():
            q = evidence(k)
            now[k] = {"group": snap[k]["group"], "sha256": sha(q), "bytes": q.stat().st_size, "resolved": str(q.relative_to(ROOT))}
    changed = {k: v["group"] for k, v in snap.items() if k in now and now[k]["sha256"] != v["sha256"]}
    missing = [k for k in snap if k not in now]
    allowed = {k: g for k, g in changed.items() if any(k.endswith(m) for m in MUTABLE)}
    bad = {k: g for k, g in changed.items() if k not in allowed}
    res = {"status": "PASS" if not bad and not missing else "FAIL", "checked": len(snap), "changed_accepted": bad, "missing": missing,
           "changed_mutable_reports": allowed, "note": "technical_debt.json / module06 report may change only by appended 06.1 history (versioned snapshot kept)"}
    (OUT / "input_manifest_verify.json").write_text(json.dumps(res, indent=1))
    print(res["status"], "changed", list(bad), "missing", missing)
    return 0 if res["status"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
