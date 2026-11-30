#!/usr/bin/env python3
"""Module 06.2I - hard weight constraints checked on the FINAL Godot arrays (dense_weights as exported, decoded through the
simulated Polygon2D float32 normalisation + truncating uint16 path), for Module 06 / 06.1 / 06.2 final.
Checks: Godot-decoded k == intended per_vertex k (sum 65535) | <= 4 influences | non-negative | bones exist in skeleton |
bound bones subset of candidates | forbidden cross-side pairs (arm/leg near<->far) | pelvis region isolation |
local-bone caps (torso <- upper_arm_* <= 0.35) | anchors single-bone | rigid parts (head, boots) not skinned |
vertex counts match the mesh definition.
  python3 weight_validation_06_2.py  -> results_06_2/weight_validation.json"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "tools/character_factory/auto_weights"))
from weight_exporter import godot_u16  # noqa: E402

MD = ROOT / "assets/characters/base/metadata"
OUT = ROOT / "tests/deformation_refine/results_06_2/weight_validation.json"
Q = 65535
VERSIONS = {"m06": ("mesh_definition_v1_1.json", "skin_weights_definition_v1.json"),
            "v12_w2": ("mesh_definition_v1_2.json", "skin_weights_definition_v2.json"),
            "v13": ("mesh_definition_v1_3.json", "skin_weights_definition_v3.json")}
CFG = json.loads((ROOT / "tools/character_factory/auto_weights/weight_config_v2.json").read_text())


def check(mesh_file: str, w_file: str) -> dict:
    md = json.loads((MD / mesh_file).read_text())
    wd = json.loads((MD / w_file).read_text())
    skel = {b["id"] if isinstance(b, dict) else b for b in json.loads((MD / "skeleton_definition.json").read_text())["bones"]}
    forb = CFG["isolation"]["forbidden_pairs"]
    reg_iso = CFG["pelvis"]["region_isolation"]
    parts, fails = {}, []
    for pid, m in md["meshes"].items():
        if m.get("renderer_type") != "Polygon2D":
            if pid in wd["meshes"] and wd["meshes"][pid].get("per_vertex"):
                fails.append(f"{pid}: rigid part has skin weights")
            continue
        w = wd["meshes"][pid]
        r = {"vertices": m["vertex_count"], "fails": []}
        if len(w["per_vertex"]) != m["vertex_count"]:
            r["fails"].append("vertex count mismatch")
        bones = list(w["dense_weights"].keys())
        D = np.array([w["dense_weights"][b] for b in bones], float).T
        K = np.zeros_like(D, dtype=np.int64)
        for i, pv in enumerate(w["per_vertex"]):
            for b, x in pv:
                K[i, bones.index(b)] = int(round(x * Q))
        r["sum_k_ok"] = bool((K.sum(1) == Q).all())
        dec_bad = 0
        for i in range(len(D)):
            nz = np.nonzero(D[i] > 0)[0]
            if len(nz) <= 1:
                ok = len(nz) == 1 and K[i, nz[0]] == Q
            else:
                order = nz[np.argsort(-D[i, nz], kind="stable")]
                ok = (godot_u16(D[i, nz]) == K[i, order]).all()
            dec_bad += 0 if ok else 1
        r["godot_decode_mismatch_vertices"] = dec_bad
        r["max_influences"] = int((K > 0).sum(1).max())
        r["negative"] = int((D < 0).sum())
        r["unknown_bones"] = sorted(set(bones) - skel)
        used = [b for j, b in enumerate(bones) if K[:, j].any()]
        r["bound_not_in_candidates"] = sorted(set(used) - set(w.get("candidate_bone_ids") or used))
        r["forbidden_cross_side"] = {b: int((K[:, bones.index(b)] > 0).sum()) for b in used for (pp, suf) in forb if pid == pp and b.endswith(suf)}
        if pid == "pelvis":
            regs = m.get("region_labels") or []
            viol = {}
            for reg, bad in reg_iso.items():
                idx = [i for i, rl in enumerate(regs) if reg in (rl if isinstance(rl, list) else [rl])]
                for b in bad:
                    if b in bones and idx:
                        viol[f"{reg}->{b}"] = int((K[idx, bones.index(b)] > 0).sum())
            r["pelvis_region_isolation_violations"] = viol
        caps = {b: float(c["cap"]) for b, c in (w.get("local_bone_constraints") or {}).items() if c.get("cap") is not None and float(c["cap"]) < 1.0}
        r["caps"] = {b: {"cap": c, "max_weight": round(float(K[:, bones.index(b)].max() / Q), 6) if b in bones else 0.0,
                         "vertices_over": int((K[:, bones.index(b)] > np.floor(c * Q)).sum()) if b in bones else 0} for b, c in caps.items()}
        anc = w.get("anchor_vertex_ids") or []
        r["anchors"] = len(anc)
        r["anchors_multi_bone"] = int(sum(1 for i in anc if (K[i] > 0).sum() != 1))
        if not r["sum_k_ok"]: r["fails"].append("sum k != 65535")
        if dec_bad: r["fails"].append(f"Godot decode mismatch on {dec_bad} vertices")
        if r["max_influences"] > 4: r["fails"].append("> 4 influences")
        if r["negative"]: r["fails"].append("negative weights")
        if r["unknown_bones"]: r["fails"].append(f"unknown bones {r['unknown_bones']}")
        if any(r["forbidden_cross_side"].values()): r["fails"].append(f"forbidden cross-side {r['forbidden_cross_side']}")
        if any((r.get("pelvis_region_isolation_violations") or {}).values()): r["fails"].append("pelvis region isolation")
        if any(c["vertices_over"] for c in r["caps"].values()): r["fails"].append(f"cap exceeded {r['caps']}")
        if r["anchors_multi_bone"]: r["fails"].append("anchor with >1 influence")
        parts[pid] = r
        fails += [f"{pid}: {f}" for f in r["fails"]]
    return {"mesh": mesh_file, "weights": w_file, "status": "PASS" if not fails else "FAIL", "fails": fails, "parts": parts}


def main() -> int:
    out = {"generated_by": "weight_validation_06_2.py", "scope": "final Godot arrays (dense_weights decoded through the simulated Polygon2D float32 + uint16 path)",
           "hard_caps_source": "local_bone_constraints in each part (weight_config_v2 torso.local_bones: upper_arm_near/far cap 0.35)",
           "versions": {v: check(*f) for v, f in VERSIONS.items()}}
    w3 = json.loads((MD / VERSIONS["v13"][1]).read_text())
    out["v13_hard_cap_pass"] = {p: {k: v for k, v in r.items() if k != "changed_vertex_ids"} for p, r in (w3.get("hard_caps_06_2I") or {}).items() if r.get("caps")}
    out["status"] = out["versions"]["v13"]["status"]
    OUT.write_text(json.dumps(out, indent=1))
    for v, r in out["versions"].items():
        print(v, r["status"], r["fails"][:4])
    return 0 if out["status"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
