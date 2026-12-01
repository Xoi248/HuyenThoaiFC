#!/usr/bin/env python3
"""Module 07 - accepted rig (Module 06.2, ACCEPTED_WITH_CONDITIONS) hash manifest.
  python3 rig_integrity.py snapshot   -> tests/animation/baseline/accepted_rig_manifest.json (only when it does not exist yet)
  python3 rig_integrity.py verify     -> tests/animation/results/rig_integrity.json, exit 1 on any change
Module 07 must never change any of these files (skeleton, bone IDs, rest transforms, pivots, textures, mesh, weights,
ground anchor, proportions, runtime renderer, depth sorter)."""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MD = "assets/characters/base/metadata/"
MAN = ROOT / "tests/animation/baseline/accepted_rig_manifest.json"
OUT = ROOT / "tests/animation/results/rig_integrity.json"


def groups() -> dict:
    cd = json.loads((ROOT / MD / "character_definition_v4.json").read_text())
    tex = sorted({p["texture_path"].replace("res://", "") for p in cd["parts"]})
    return {
        "base_image": [cd["source_image_path"].replace("res://", "")],
        "production_textures": tex,
        "character_definition": [MD + "character_definition_v4.json"],
        "skeleton_definition_landmarks_joint_limits_origin": [MD + "skeleton_definition.json"],
        "mesh_definitions": [MD + "mesh_definition_v1_3.json", MD + "mesh_smoke_test_weights_v1_3.json"],
        "skin_weight_definitions": [MD + "skin_weights_definition_v3.json"],
        "final_rig_candidate": [MD + "final_rig_candidate_definition.json"],
        "production_scene": ["scenes/characters/MeshBaseCharacterWeighted_v3.tscn"],
        "part_bone_registry_runtime_renderer": sorted(str(p.relative_to(ROOT)) for p in (ROOT / "scripts/characters").rglob("*.gd")),
        "configs": ["project.godot", "tools/character_factory/deformation_refine/hybrids/final_v1_3.json"],
    }


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> int:
    cmd = sys.argv[1] if len(sys.argv) > 1 else "verify"
    if cmd == "snapshot":
        if MAN.exists():
            print("manifest exists - not overwritten:", MAN)
            return 0
        g = groups()
        sk = json.loads((ROOT / MD / "skeleton_definition.json").read_text())
        man = {"schema": "huyen_thoai_fc.accepted_rig_manifest.v1", "accepted_module": "06.2", "acceptance": "ACCEPTED_WITH_CONDITIONS",
               "accepted_commit": "c8a0df29989ffe59db5273d3803b8b17f1453454", "user_acceptance": "review/module06_2/USER_ACCEPTANCE.md",
               "facts": {"bones": len(sk["bones"]), "bone_ids": [b["id"] for b in sk["bones"]], "character_origin": sk["character_origin"],
                         "mesh_totals": json.loads((ROOT / MD / "mesh_definition_v1_3.json").read_text())["totals"]},
               "groups": {k: {f: sha(ROOT / f) for f in v} for k, v in g.items()}}
        MAN.parent.mkdir(parents=True, exist_ok=True)
        MAN.write_text(json.dumps(man, indent=1) + "\n")
        print("snapshot:", sum(len(v) for v in man["groups"].values()), "files")
        return 0
    man = json.loads(MAN.read_text())
    changed, missing, n = [], [], 0
    for grp, files in man["groups"].items():
        for f, h in files.items():
            n += 1
            p = ROOT / f
            if not p.exists():
                missing.append(f)
            elif sha(p) != h:
                changed.append(f)
    res = {"files_checked": n, "changed": changed, "missing": missing, "status": "PASS" if not changed and not missing else "FAIL",
           "manifest": str(MAN.relative_to(ROOT)), "accepted_commit": man["accepted_commit"]}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(res, indent=1) + "\n")
    print(res["status"], f"{n} files", changed, missing)
    return 0 if res["status"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
