#!/usr/bin/env python3
"""Module 06.2C - neck mesh regenerated from the reconstructed neck_v3 texture (character_definition_v4.json), with the SAME
generator, zones and padding as mesh v1.2 (mesh_v1_2.build_override, pad 3 px, 5 rows per neck joint). Every other part is copied
verbatim from the parent mesh (default mesh_definition_v1_2.json). Output: mesh_definition<suffix>.json (+ smoke weights, report).
  python3 mesh_v1_3.py --suffix _v1_3_neck [--parent mesh_definition_v1_2.json] [--pad 3]"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from mesh_v1_2 import AM, MD, ROOT, build_override  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--suffix", default="_v1_3_neck")
    ap.add_argument("--parent", default="mesh_definition_v1_2.json")
    ap.add_argument("--cdef", default="character_definition_v4.json")
    ap.add_argument("--pad", type=float, default=3)
    ap.add_argument("--parts", default="neck")
    a = ap.parse_args()
    prof = json.loads((HERE / "deformation_profile.json").read_text())["adaptive_padding"]
    parts = a.parts.split(",")
    ov, zones = build_override(a.pad, prof, a.cdef, parts)
    ov["generator_version"] = "06.2.0"
    cfgp = (ROOT / f"tools/character_factory/deformation_refine/overrides/mesh_override{a.suffix}.json")
    cfgp.parent.mkdir(parents=True, exist_ok=True)
    cfgp.write_text(json.dumps(ov, indent=1))
    cmd = [sys.executable, str(AM / "main.py"), "--base", "assets/characters/base", "--character-definition", a.cdef, "--only", *parts,
           "--parent-mesh", a.parent, "--config-override", str(cfgp), "--suffix", a.suffix, "--mesh-set-id", "base_body_v2_hybrid_mesh" + a.suffix, "--td-reference"]
    r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    print(r.stdout[-1200:], r.stderr[-1500:])
    if r.returncode:
        return r.returncode
    m = json.loads((MD / f"mesh_definition{a.suffix}.json").read_text())
    par = json.loads((MD / a.parent).read_text())
    m["adaptive_padding"] = dict(par.get("adaptive_padding", {}))
    m["adaptive_padding"].setdefault("zones", {})
    m["adaptive_padding"]["zones"].update(zones)
    m["module06_2"] = {"regenerated_parts": parts, "parent_mesh": a.parent, "character_definition": a.cdef, "pad_px": a.pad,
                       "override_config": str(cfgp.relative_to(ROOT))}
    (MD / f"mesh_definition{a.suffix}.json").write_text(json.dumps(m, indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
