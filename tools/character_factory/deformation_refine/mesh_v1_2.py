#!/usr/bin/env python3
"""Module 06.1B - crease-aware mesh V1.2 (versioned; v1 / v1_1 untouched).
Regenerates ONLY arm_near, arm_far, leg_near, leg_far, neck with the Module 05 generator plus:
  * adaptive padding: base 4 px (Module 05) everywhere, inner_pad px on the INNER crease side of elbows / knees
    (side toward which the child bone swings in flexion = anatomical_motion_sign x perp(child direction)),
    smooth ramp along the bone axis and across the joint centre line; the outer side keeps 4 px (outline support).
    Neck: inner_pad on the whole (small) neck mesh, both sides tilt.
  * joint cross-section refinement: 7 rows at elbows / knees (was 5), 5 rows at both neck joints (was 3).
torso + pelvis copied verbatim from mesh_definition_v1_1.json; leg_near keeps the Module 05.1 hip rows.
TD-23: --td-reference (no technical_debt embedded, geometry hashes).
  mesh_v1_2.py --pad 1 --suffix _v1_2_p1   (candidate)    |   mesh_v1_2.py --pad 2 --suffix _v1_2   (final)"""
from __future__ import annotations

import argparse
import copy
import json
import subprocess
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
AM = ROOT / "tools/character_factory/auto_mesh"
MD = ROOT / "assets/characters/base/metadata"
REGEN = ["arm_near", "arm_far", "leg_near", "leg_far", "neck"]
CREASES = {  # part -> (joint id in mesh_config, landmark, parent landmark, child landmark, flex bone)
    "arm_near": ("elbow_near", "elbow_near", "shoulder_near", "wrist_near", "forearm_near"),
    "arm_far": ("elbow_far", "elbow_far", "shoulder_far", "wrist_far", "forearm_far"),
    "leg_near": ("knee_near", "knee_near", "hip_near", "ankle_near", "shin_near"),
    "leg_far": ("knee_far", "knee_far", "hip_far", "ankle_far", "shin_far"),
}
ROWS7 = [-0.9, -0.6, -0.3, 0.0, 0.3, 0.6, 0.9]
ROWS5 = [-0.5, -0.25, 0.0, 0.25, 0.5]


def build_override(pad: float, prof: dict, cdef_name: str = "character_definition_v3.json", parts: list | None = None) -> dict:
    base_cfg = json.loads((AM / "mesh_config.json").read_text())
    v11 = json.loads((AM / "mesh_config_v1_1.json").read_text())
    cdef = {p["id"]: p for p in json.loads((MD / cdef_name).read_text())["parts"]}
    lms = json.loads((MD / "anatomical_landmarks.json").read_text())["landmarks"]
    lim = json.loads((MD / "skeleton_definition.json").read_text())["joint_limits"]["bones"]
    mdef = json.loads((MD / "mesh_definition_v1_1.json").read_text())
    ov = {"generator_version": "06.1.0", "parts": {}}
    doc = {}
    for pid in (parts or REGEN):
        pc = copy.deepcopy(base_cfg["parts"][pid])
        if pid in v11["parts"]:
            pc.update(copy.deepcopy(v11["parts"][pid]))
        off = np.array(cdef[pid]["source_offset"], float)
        zones = []
        if pid in CREASES:
            jid, lm, plm, clm, fb = CREASES[pid]
            J = np.array(lms[lm]["source"], float) - off
            P = np.array(lms[plm]["source"], float) - off
            C = np.array(lms[clm]["source"], float) - off
            dp, dc = (J - P) / np.linalg.norm(J - P), (C - J) / np.linalg.norm(C - J)
            ax = (dp + dc) / np.linalg.norm(dp + dc)
            sign = int(lim[fb]["anatomical_motion_sign"])
            inner = sign * np.array([-dc[1], dc[0]])
            W = [r["joint_width_px"] for r in mdef["meshes"][pid]["joint_regions"] if r["joint_id"] == jid][0]
            zones.append({"joint": jid, "centre": J.round(3).tolist(), "axis": ax.round(6).tolist(), "inner": inner.round(6).tolist(), "pad": pad,
                          "half_length": round(prof["half_length_k"] * W, 2), "ramp": round(prof["ramp_k"] * W, 2), "lateral_soft": round(prof["lateral_soft_k"] * W, 2),
                          "joint_width_px": W, "flex_sign": sign})
            for j in pc["joints"]:
                if j["id"] == jid:
                    j["rows"] = ROWS7
        if pid == "neck":
            J = np.array(lms["neck_base"]["source"], float) - off
            Hd = np.array(lms["head_pivot"]["source"], float) - off
            ax = (Hd - J) / np.linalg.norm(Hd - J)
            zones.append({"joint": "neck_all", "centre": ((J + Hd) / 2).round(3).tolist(), "axis": ax.round(6).tolist(), "inner": None, "pad": pad,
                          "half_length": 400.0, "ramp": 1.0, "lateral_soft": 1.0, "note": "whole neck mesh (head tilts both ways)"})
            for j in pc["joints"]:
                j["rows"] = ROWS5
        pc["pad"] = {"base": base_cfg["parts"][pid]["pad"], "zones": zones}
        ov["parts"][pid] = pc
        doc[pid] = zones
    return ov, doc


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pad", type=float, required=True)
    ap.add_argument("--suffix", required=True)
    ap.add_argument("--profile", type=Path, default=ROOT / "tools/character_factory/deformation_refine/deformation_profile.json")
    a = ap.parse_args()
    prof = json.loads(a.profile.read_text())["adaptive_padding"]
    ov, zones = build_override(a.pad, prof)
    # named by the padding value (not the output suffix) so the promoted final mesh is byte-identical to its candidate
    cfgp = ROOT / f"tests/deformation_refine/results/mesh_override_v1_2_p{a.pad:g}.json"
    cfgp.parent.mkdir(parents=True, exist_ok=True)
    cfgp.write_text(json.dumps(ov, indent=1))
    cmd = [sys.executable, str(AM / "main.py"), "--base", "assets/characters/base", "--character-definition", "character_definition_v3.json",
           "--only", *REGEN, "--parent-mesh", "mesh_definition_v1_1.json", "--config-override", str(cfgp), "--suffix", a.suffix,
           "--mesh-set-id", "base_body_v2_hybrid_mesh_v1_2", "--td-reference"]
    r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    print(r.stdout[-1500:], r.stderr[-1500:])
    m = json.loads((MD / f"mesh_definition{a.suffix}.json").read_text())
    m["adaptive_padding"] = {"inner_pad_px": a.pad, "base_pad_px": 4, "zones": zones, "profile": prof, "override_config": str(cfgp.relative_to(ROOT))}
    (MD / f"mesh_definition{a.suffix}.json").write_text(json.dumps(m, indent=1, ensure_ascii=False))
    return r.returncode


if __name__ == "__main__":
    sys.exit(main())
