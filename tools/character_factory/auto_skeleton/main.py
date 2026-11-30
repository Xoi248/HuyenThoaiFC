#!/usr/bin/env python3
"""Module 04 — Auto Skeleton Generator (data side).

  python3 tools/character_factory/auto_skeleton/main.py --base assets/characters/base

Reads the source image, the Module 01 ownership map and character_definition.json (read-only), detects anatomical
landmarks, and writes into <base>/metadata/:
  anatomical_landmarks.json, anatomical_profile.json, skeleton_definition.json, part_bone_mapping.json, joint_limits.json
and previews into <base>/debug/auto_skeleton/. Never writes textures, never changes character_definition.json.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import preview_generator as pg  # noqa: E402
import skeleton_definition_generator as sdg  # noqa: E402
import skeleton_validator as sv  # noqa: E402
from anatomical_analyzer import analyse  # noqa: E402
from landmark_detector import load_scene  # noqa: E402


def dump(p: Path, obj) -> None:
    p.write_text(json.dumps(obj, indent=2, ensure_ascii=False), encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", type=Path, default=Path("assets/characters/base"))
    ap.add_argument("--project", type=Path, default=Path("."))
    a = ap.parse_args()
    base, project = a.base.resolve(), a.project.resolve()
    cfg = json.loads((HERE / "anatomical_config.json").read_text())
    cdef_path = base / "metadata/character_definition.json"
    cdef = json.loads(cdef_path.read_text())
    before = sdg.sha256(cdef_path)
    sc = load_scene(base, cfg)
    lms, meas = analyse(sc, np.array(cdef["character_origin"]["source"], float))
    res_cdef = "res://" + cdef_path.relative_to(project).as_posix()
    out = sdg.build(lms, cdef, cdef_path, cfg, meas, res_cdef)
    skel = out["skeleton"]
    md = base / "metadata"
    debt_p = md / "technical_debt.json"
    skel["technical_debt"] = json.loads(debt_p.read_text()) if debt_p.is_file() else []
    py = sv.validate(skel, {"pelvis": sc.part("pelvis")})
    skel["python_validation"] = py
    dump(md / "anatomical_landmarks.json", {"schema_version": sdg.SCHEMA, "body_base_id": cdef["body_base_id"],
                                             "character_origin": cdef["character_origin"]["source"],
                                             "note": "anatomical joints (Module 04). Module 02.1 test pivots stay in character_definition.joint_hints and are only compared.",
                                             "landmarks": lms, "test_pivot_comparison": skel["test_pivot_comparison"]})
    dump(md / "anatomical_profile.json", out["profile"])
    dump(md / "skeleton_definition.json", skel)
    dump(md / "part_bone_mapping.json", out["mapping"])
    dump(md / "joint_limits.json", out["limits"])
    dbg = base / "debug/auto_skeleton"
    dbg.mkdir(parents=True, exist_ok=True)
    pg.landmarks_preview(base, lms, dbg / "anatomical_landmarks_preview.png")
    pg.anatomical_vs_test(base, skel["test_pivot_comparison"], dbg / "anatomical_vs_test_pivots.png")
    pg.hierarchy(skel, dbg / "bone_hierarchy_preview.png")
    pg.influence_regions(base, out["mapping"], dbg / "bone_influence_regions_preview.png")
    assert sdg.sha256(cdef_path) == before, "character_definition.json must not change"
    for r in py:
        print(f"[{r['status']}] {r['id']} {r['name']}" + ("" if r["status"] == "PASS" else f"  {r['details']}"))
    print(f"bones={skel['bone_count']} landmarks={len(lms)} -> {md}")
    return 0 if all(r["status"] == "PASS" for r in py) else 1


if __name__ == "__main__":
    sys.exit(main())
